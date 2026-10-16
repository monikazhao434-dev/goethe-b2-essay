"""邮箱直登（登录即注册）/ 管理员密码登录 / JWT 会话 / 角色。"""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config
from .db import Quota, User, get_db, utcnow

_PBKDF2_ITERATIONS = 200_000


def mask_email(email: str) -> str:
    """邮箱脱敏：mo***@example.com。"""
    email = (email or "").strip()
    if "@" not in email:
        return email
    local, domain = email.split("@", 1)
    head = local[:2] if len(local) > 2 else local[:1]
    return f"{head}***@{domain}"


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), _PBKDF2_ITERATIONS
    )
    return f"{salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt, hashed = stored.split("$", 1)
    except (ValueError, AttributeError):
        return False
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), _PBKDF2_ITERATIONS
    )
    return secrets.compare_digest(digest.hex(), hashed)


def login_by_email(db: Session, email: str, password: str | None = None) -> User:
    """普通用户免密直登；ADMIN_EMAILS 里的邮箱必须密码登录。"""
    email = email.strip().lower()
    is_admin = email in config.ADMIN_EMAILS
    user = db.scalar(select(User).where(User.email == email))

    if is_admin:
        if not password:
            raise HTTPException(401, "管理员账号，请输入密码登录")
        if user is None:
            if not config.ADMIN_PASSWORD:
                raise HTTPException(401, "管理员初始密码未配置，请设置 ADMIN_PASSWORD")
            if not secrets.compare_digest(password, config.ADMIN_PASSWORD):
                raise HTTPException(401, "管理员密码错误")
            user = User(email=email, password_hash=hash_password(password), last_login_at=utcnow())
            db.add(user)
            db.flush()
            db.add(Quota(user_id=user.id, total_free=config.FREE_QUOTA_TOTAL, used_free=0))
            db.commit()
            db.refresh(user)
            return user
        if user.password_hash:
            if not verify_password(password, user.password_hash):
                raise HTTPException(401, "管理员密码错误")
        else:
            # 之前无密码的管理员账号：用 ADMIN_PASSWORD 初始化密码
            if not config.ADMIN_PASSWORD or not secrets.compare_digest(password, config.ADMIN_PASSWORD):
                raise HTTPException(401, "管理员密码错误")
            user.password_hash = hash_password(password)
        user.last_login_at = utcnow()
        db.commit()
        db.refresh(user)
        return user

    # 普通用户：免密直登，首次自动注册并发放额度
    if user is None:
        user = User(email=email, last_login_at=utcnow())
        db.add(user)
        db.flush()
        db.add(Quota(user_id=user.id, total_free=config.FREE_QUOTA_TOTAL, used_free=0))
    else:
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


def get_optional_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    """可选登录：已登录返回用户，未登录返回 None（用于公开的反馈接口）。"""
    token = request.cookies.get(config.SESSION_COOKIE)
    if not token:
        return None
    user_id = decode_token(token)
    if not user_id:
        return None
    return db.get(User, user_id)


def get_admin_user(user: User = Depends(get_current_user)) -> User:
    if user.email.lower() not in config.ADMIN_EMAILS:
        raise HTTPException(403, "无权访问后台")
    return user
