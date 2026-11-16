"""认证领域层：口令哈希、会话签名、锁定判断与口令强度校验。

纯逻辑，不依赖 fastapi/sqlalchemy/os/secrets；外部不确定性（随机字节、时间）
经参数注入，保证测试可重放（C-ARCH-04、C-SEC-10/11/12）。
"""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass
from datetime import datetime

from nom.ports.rng import Rng

__all__ = [
    "User",
    "SessionClaims",
    "PasswordPolicyError",
    "PBKDF2_ITERATIONS",
    "derive_session_secret",
    "generate_salt",
    "generate_session_token",
    "hash_password",
    "is_locked",
    "parse_session_cookie",
    "sign_session_cookie",
    "validate_password_strength",
    "verify_password",
]

# PBKDF2 迭代次数（C-SEC-10：离线单机，10 万次兼顾强度与可用性时延）。
PBKDF2_ITERATIONS = 100_000
_HASH_ALGO = "sha256"
_KEY_LENGTH = 32
_MIN_PASSWORD_LEN = 8
# 会话 Cookie 四段式：用户 id、过期时间戳、会话版本、HMAC 签名。
# 会话版本用于账号禁用/改密后立即失效既存会话（F-SYS-08、AC-SYS-06）。
_COOKIE_PARTS = 4

# 口令强度：至少 8 字符且含大小写字母 + 数字。
_REQUIRED_CHAR_CLASSES = (
    (str.islower, "小写字母"),
    (str.isupper, "大写字母"),
    (str.isdigit, "数字"),
)


@dataclass(frozen=True, slots=True)
class User:
    """用户值对象（领域层不感知持久化与凭证）。"""

    id: str
    username: str
    role: str
    is_first_login: bool
    failed_attempts: int
    locked_until: datetime | None

    @property
    def must_change_password(self) -> bool:
        """是否需要首登改密。"""
        return self.is_first_login


@dataclass(frozen=True, slots=True)
class SessionClaims:
    """会话声明（签名 Cookie 的明文部分）。"""

    user_id: str
    expires_at: int  # Unix 时间戳（秒）
    session_version: int = 0  # 账号会话版本号；改密/禁用后递增

    @property
    def payload(self) -> str:
        """待签名的明文（ASCII）。"""
        return f"{self.user_id}:{self.expires_at}:{self.session_version}"

    def is_expired(self, now: datetime) -> bool:
        """是否已过期。"""
        return int(now.timestamp()) >= self.expires_at


class PasswordPolicyError(ValueError):
    """口令强度不达标。"""


def hash_password(password: str, salt: bytes) -> str:
    """PBKDF2-HMAC-SHA256 哈希，返回十六进制摘要。

    迭代次数与盐值长度为模块常量，便于审计与性能基准。
    """
    return hashlib.pbkdf2_hmac(
        _HASH_ALGO,
        password.encode("utf-8"),
        salt,
        PBKDF2_ITERATIONS,
        _KEY_LENGTH,
    ).hex()


def verify_password(password: str, stored_hash: str, salt: bytes) -> bool:
    """常量时间校验口令，避免时序侧信道。"""
    candidate = hash_password(password, salt)
    return hmac.compare_digest(candidate, stored_hash)


def generate_salt(rng: Rng) -> bytes:
    """生成 32 字节盐值（随机性经 ``Rng`` 端口注入）。"""
    return rng.token_bytes(32)


def generate_session_token(rng: Rng) -> str:
    """生成 URL 安全会话令牌（随机性经 ``Rng`` 端口注入）。"""
    return rng.token_urlsafe(32)


def is_locked(locked_until: datetime | None, now: datetime) -> bool:
    """判断账户是否仍处于锁定窗口内。"""
    if locked_until is None:
        return False
    return now < locked_until


def validate_password_strength(password: str) -> None:
    """口令强度校验：≥8 字符且含大小写字母 + 数字。

    不达标抛 ``PasswordPolicyError``，错误消息面向用户。
    """
    if len(password) < _MIN_PASSWORD_LEN:
        raise PasswordPolicyError(f"口令至少 {_MIN_PASSWORD_LEN} 个字符")
    for check, label in _REQUIRED_CHAR_CLASSES:
        if not any(check(ch) for ch in password):
            raise PasswordPolicyError(f"口令必须包含{label}")


def derive_session_secret(seed: str) -> bytes:
    """从配置种子派生固定长度 HMAC 密钥（经 SHA-256 伸展，不直接用弱种子）。"""
    return hashlib.sha256(seed.encode("utf-8")).digest()


def sign_session_cookie(claims: SessionClaims, secret: bytes) -> str:
    """生成签名 Cookie 值：``{user_id}:{expires_at}:{session_version}:{hmac}``。"""
    payload = claims.payload.encode("ascii")
    signature = hmac.new(secret, payload, hashlib.sha256).hexdigest()
    return f"{claims.user_id}:{claims.expires_at}:{claims.session_version}:{signature}"


def parse_session_cookie(
    cookie: str,
    secret: bytes,
    now: datetime,
) -> SessionClaims | None:
    """解析并校验签名 Cookie。

    格式不符、签名不匹配或已过期时返回 ``None``；
    签名比较用常量时间，避免早期返回泄露信息。
    """
    parts = cookie.split(":", _COOKIE_PARTS - 1)
    if len(parts) != _COOKIE_PARTS:
        return None
    user_id, exp_text, version_text, signature = parts
    if not user_id or not exp_text or not version_text or not signature:
        return None
    try:
        expires_at = int(exp_text)
        session_version = int(version_text)
    except ValueError:
        return None
    if session_version < 0:
        return None
    expected = sign_session_cookie(
        SessionClaims(
            user_id=user_id,
            expires_at=expires_at,
            session_version=session_version,
        ),
        secret,
    )
    if not hmac.compare_digest(expected, cookie):
        return None
    candidate = SessionClaims(
        user_id=user_id,
        expires_at=expires_at,
        session_version=session_version,
    )
    if candidate.is_expired(now):
        return None
    return candidate
