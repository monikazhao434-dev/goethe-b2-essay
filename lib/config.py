"""运行时配置：全部走环境变量（.env 可选），单一入口。"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _env(key: str, default: str = "") -> str:
    return (os.getenv(key) or default).strip()


def _env_bool(key: str, default: bool = False) -> bool:
    value = _env(key)
    if not value:
        return default
    return value.lower() in ("1", "true", "yes", "on")


def _env_int(key: str, default: int) -> int:
    try:
        return int(_env(key) or default)
    except ValueError:
        return default


def _env_float(key: str, default: float) -> float:
    try:
        return float(_env(key) or default)
    except ValueError:
        return default


def _env_url(key: str, default: str) -> str:
    """读取数据库连接串，去掉可能误带的引号与首尾空白。"""
    value = _env(key).strip().strip('"').strip("'").strip()
    return value or default


# 数据库：默认本地 SQLite，生产用 PostgreSQL（DATABASE_URL）
DATABASE_URL = _env_url("DATABASE_URL", f"sqlite:///{(ROOT / 'data' / 'app.db').as_posix()}")

# 会话：HttpOnly Cookie + 短期 JWT
JWT_SECRET = _env("JWT_SECRET", "dev-secret-change-me")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_DAYS = max(1, _env_int("JWT_EXPIRE_DAYS", 7))
SESSION_COOKIE = _env("SESSION_COOKIE", "gb2_session")
COOKIE_SECURE = _env_bool("COOKIE_SECURE", False)

# 管理员：邮箱逗号分隔
ADMIN_EMAILS = {email.lower() for email in _env("ADMIN_EMAILS").split(",") if email.strip()}

# 邮件 SMTP（Resend / SendGrid / 阿里云邮件推送等）
SMTP_HOST = _env("SMTP_HOST")
SMTP_PORT = _env_int("SMTP_PORT", 465)
SMTP_USER = _env("SMTP_USER")
SMTP_PASSWORD = _env("SMTP_PASSWORD")
SMTP_FROM = _env("SMTP_FROM")
SMTP_USE_TLS = _env_bool("SMTP_USE_TLS", True)

# 仅限本地开发：
# CODE_DEV_MODE=1：未配置 SMTP 时，验证码写日志并随 send-code 接口返回
# MOCK_EVALUATION=1：不调 LLM，返回模拟评分结果（自测用）
CODE_DEV_MODE = _env_bool("CODE_DEV_MODE", False)
MOCK_EVALUATION = _env_bool("MOCK_EVALUATION", False)
MOCK_DELAY_SECONDS = _env_float("MOCK_DELAY_SECONDS", 0.0)

# 免费额度（首期每用户终身 2 次）
FREE_QUOTA_TOTAL = max(1, _env_int("FREE_QUOTA_TOTAL", 2))

# 验证码策略（auth.md FR-AUTH-1/2）
CODE_TTL_SECONDS = 300
CODE_RESEND_SECONDS = 60
CODE_DAILY_LIMIT = 10
CODE_MAX_ATTEMPTS = 5

# 成本估算（DeepSeek 每 1M token 价格，未配置则不估）
DEEPSEEK_PRICE_INPUT_PER_1M = _env_float("DEEPSEEK_PRICE_INPUT_PER_1M", 0.0)
DEEPSEEK_PRICE_OUTPUT_PER_1M = _env_float("DEEPSEEK_PRICE_OUTPUT_PER_1M", 0.0)

# 列表分页
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100
