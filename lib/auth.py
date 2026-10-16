"""邮箱验证码登录 / JWT 会话 / 管理员角色（docs/PRD/auth.md + api.md）。"""
from __future__ import annotations

import hashlib
import logging
import secrets
import smtplib
import ssl
from datetime import datetime, timedelta, timezone
from email.mime.text import MIMEText
from email.utils import formataddr
from zoneinfo import ZoneInfo

import jwt
from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config
from .db import AuthCode, Quota, User, as_aware, get_db, utcnow

logger = logging.getLogger("auth")

LOCAL_TZ = ZoneInfo("Asia/Shanghai")


def mask_email(email: str) -> str:
    """邮箱脱敏：mo***@example.com。"""
    email = (email or "").strip()
    if "@" not in email:
        return email
    local, domain = email.split("@", 1)
    head = local[:2] if len(local) > 2 else local[:1]
    return f"{head}***@{domain}"


def hash_code(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def generate_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def _send_email_code(email: str, code: str) -> None:
    subject = "歌德 B2 作文评估 - 登录验证码"
    body = (
        f"您的验证码是：{code}（5 分钟内有效）。\n\n"
        "若非本人操作，请忽略本邮件。\n\n"
        "—— 歌德 B2 作文智能评估平台"
    )
    if not config.SMTP_HOST:
        if config.CODE_DEV_MODE:
            logger.info("SMTP 未配置（开发模式），验证码仅写日志：%s -> %s", email, code)
            return
        raise HTTPException(502, "邮件服务未配置，请联系管理员")
    try:
        msg = MIMEText(body, "plain", "utf-8")
        msg["Subject"] = subject
        msg["From"] = formataddr(("歌德 B2 作文评估", config.SMTP_FROM or "no-reply@example.com"))
        msg["To"] = email
        context = ssl.create_default_context()
        if config.SMTP_PORT == 465 or not config.SMTP_USE_TLS:
            with smtplib.SMTP_SSL(config.SMTP_HOST, config.SMTP_PORT, context=context) as server:
                if config.SMTP_USER:
                    server.login(config.SMTP_USER, config.SMTP_PASSWORD)
                server.sendmail(config.SMTP_FROM, [email], msg.as_string())
        else:
            with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT) as server:
                server.starttls(context=context)
                if config.SMTP_USER:
                    server.login(config.SMTP_USER, config.SMTP_PASSWORD)
                server.sendmail(config.SMTP_FROM, [email], msg.as_string())
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        logger.exception("验证码邮件发送失败")
        raise HTTPException(502, "验证码邮件发送失败，请稍后重试") from exc


def create_auth_code(db: Session, email: str) -> str:
    """发送验证码。返回给前端的提示文案（开发模式下拼接验证码）。"""
    email = email.strip().lower()
    now = utcnow()

    latest = db.scalar(
        select(AuthCode).where(AuthCode.email == email).order_by(AuthCode.created_at.desc()).limit(1)
    )
    if latest and (now - as_aware(latest.created_at)).total_seconds() < config.CODE_RESEND_SECONDS:
        waited = (now - as_aware(latest.created_at)).total_seconds()
        wait = int(config.CODE_RESEND_SECONDS - waited) + 1
        raise HTTPException(429, f"发送过于频繁，请 {wait} 秒后再试")

    # 每日上限按上海本地自然日计算
    local_now = now.astimezone(LOCAL_TZ)
    day_start = local_now.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    today_count = (
        db.query(AuthCode)
        .filter(AuthCode.email == email, AuthCode.created_at >= day_start)
        .count()
    )
    if today_count >= config.CODE_DAILY_LIMIT:
        raise HTTPException(429, "该邮箱今日发送次数已达上限，请明天再试")

    code = generate_code()
    row = AuthCode(
        email=email,
        code_hash=hash_code(code),
        expires_at=now + timedelta(seconds=config.CODE_TTL_SECONDS),
    )
    db.add(row)
    db.commit()
    _send_email_code(email, code)
    if config.CODE_DEV_MODE:
        return f"验证码已发送（开发模式，本次验证码：{code}）"
    return "验证码已发送，请查收邮件"


def verify_login(db: Session, email: str, code: str) -> User:
    """验证码校验通过后登录即注册：首次自动建号 + 发放额度。"""
    email = email.strip().lower()
    code = code.strip()
    row = db.scalar(
        select(AuthCode)
        .where(AuthCode.email == email, AuthCode.used.is_(False))
        .order_by(AuthCode.created_at.desc())
        .limit(1)
    )
    if row is None:
        raise HTTPException(400, "验证码错误或已失效，请重新发送")
    if as_aware(row.expires_at) < utcnow():
        raise HTTPException(400, "验证码已过期，请重新发送")
    if row.attempts >= config.CODE_MAX_ATTEMPTS:
        raise HTTPException(400, "尝试次数过多，请重新发送验证码")
    if row.code_hash != hash_code(code):
        row.attempts += 1
        db.commit()
        raise HTTPException(400, "验证码错误")

    row.used = True
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(email=email)
        db.add(user)
        db.flush()
        db.add(Quota(user_id=user.id, total_free=config.FREE_QUOTA_TOTAL, used_free=0))
    user.last_login_at = utcnow()
    db.commit()
    db.refresh(user)
    return user


def create_token(user_id: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "iat": now,
        "exp": now + timedelta(days=config.JWT_EXPIRE_DAYS),
    }
    return jwt.encode(payload, config.JWT_SECRET, algorithm=config.JWT_ALGORITHM)


def decode_token(token: str) -> str | None:
    try:
        payload = jwt.decode(token, config.JWT_SECRET, algorithms=[config.JWT_ALGORITHM])
    except jwt.PyJWTError:
        return None
    return payload.get("sub")


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        config.SESSION_COOKIE,
        token,
        max_age=config.JWT_EXPIRE_DAYS * 86400,
        httponly=True,
        samesite="lax",
        secure=config.COOKIE_SECURE,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(config.SESSION_COOKIE, path="/")


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(config.SESSION_COOKIE)
    if not token:
        raise HTTPException(401, "未登录，请先登录")
    user_id = decode_token(token)
    if not user_id:
        raise HTTPException(401, "登录已过期，请重新登录")
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(401, "账号不存在，请重新登录")
    return user


def get_admin_user(user: User = Depends(get_current_user)) -> User:
    if user.email.lower() not in config.ADMIN_EMAILS:
        raise HTTPException(403, "无权访问后台")
    return user
