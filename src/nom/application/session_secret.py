"""会话签名密钥解析（C-SEC-11、Q-01）。

优先使用配置的 ``probe_token``；未配置时在 ``data_dir`` 持久化随机密钥
（``.session-secret``，权限 0600），避免使用可预测的默认常量。多进程/重启
场景下从同一文件读取，保证会话可延续；无 ``data_dir`` 时退化为进程内随机密钥。
"""

from __future__ import annotations

import contextlib
import logging
import secrets
from pathlib import Path

from nom.application.config import Settings

__all__ = ["SESSION_SECRET_FILENAME", "resolve_session_secret"]

SESSION_SECRET_FILENAME = ".session-secret"

_LOGGER = logging.getLogger("nom.application.session_secret")
_cache: dict[str, str] = {}
_process_secret: str | None = None


def resolve_session_secret(settings: Settings) -> str:
    """返回会话签名种子字符串。"""
    if settings.app.probe_token:
        return settings.app.probe_token

    data_dir = settings.platform.data_dir
    if data_dir is None:
        return _process_secret_value()

    cache_key = str(Path(data_dir))
    cached = _cache.get(cache_key)
    if cached is not None:
        return cached

    path = Path(data_dir) / SESSION_SECRET_FILENAME
    try:
        if path.is_file():
            value = path.read_text(encoding="utf-8").strip()
            if len(value) >= 64:
                _cache[cache_key] = value
                return value
        value = secrets.token_bytes(32).hex()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding="utf-8")
        # Windows 上 chmod 受限，忽略；NTFS 默认 ACL 已限制为当前用户。
        with contextlib.suppress(OSError):
            path.chmod(0o600)
        _cache[cache_key] = value
        return value
    except OSError as exc:
        _LOGGER.warning("无法持久化会话密钥（%s），退化为进程内随机密钥", exc)
        return _process_secret_value()


def _process_secret_value() -> str:
    """返回进程级随机密钥（仅在无法持久化时使用）。"""
    global _process_secret
    if _process_secret is None:
        _process_secret = secrets.token_bytes(32).hex()
    return _process_secret
