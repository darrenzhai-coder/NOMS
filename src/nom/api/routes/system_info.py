"""系统平台信息与外部数据源契约端点（主文档 §6.3 管理接口）。

仅管理员可访问（``domain.authz`` 映射为 ``CONFIG_WRITE``）。
数据源响应不返回 ``auth_token``/白名单/扩展参数，端点中的 userinfo 亦被剥离。
"""

from __future__ import annotations

import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from fastapi import APIRouter

from nom.api.schemas.envelope import Envelope
from nom.application.config import Settings
from nom.application.settings_service import SettingsService
from nom.ports.platform import Platform

__all__ = ["create_system_info_router"]

_STORAGE_LABEL = "SQLite (WAL) + Parquet/DuckDB"
_MODEL_VERSION = "baseline-v0"


def _build_info_candidates() -> tuple[Path, ...]:
    """BUILD-INFO.txt 的候选路径（打包态优先）。"""
    candidates: list[Path] = []
    frozen_root = getattr(sys, "_MEIPASS", None)
    if frozen_root:
        candidates.append(Path(frozen_root) / "BUILD-INFO.txt")
    candidates.append(Path(__file__).resolve().parents[4] / "BUILD-INFO.txt")
    return tuple(candidates)


def _read_build_info() -> dict[str, str]:
    """读取打包信息；缺失或不可读时返回空字典（不编造构建时间）。"""
    for path in _build_info_candidates():
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        info: dict[str, str] = {}
        for line in text.splitlines():
            key, separator, value = line.partition("=")
            if separator and key.strip() and not key.startswith("#"):
                info[key.strip()] = value.strip()
        return info
    return {}


def _flatten_endpoint(value: str) -> str:
    """剥离端点中的 userinfo，避免回传凭据。"""
    if not value:
        return ""
    try:
        parts = urlsplit(value)
    except ValueError:
        return ""
    if parts.username is None and parts.password is None:
        return value
    host = parts.hostname or ""
    if parts.port is not None:
        host = f"{host}:{parts.port}"
    return urlunsplit((parts.scheme, host, parts.path, parts.query, parts.fragment))


def _glibc_text(value: tuple[int, int, int] | None) -> str:
    """格式化 glibc 版本；Windows 返回 ``N/A``。"""
    if value is None:
        return "N/A"
    return ".".join(str(part) for part in value)


def create_system_info_router(
    *,
    settings: Settings,
    platform: Platform,
    settings_service: SettingsService | None = None,
) -> APIRouter:
    """创建系统信息路由（路径不带 ``/api`` 前缀）。"""
    router = APIRouter(tags=["系统"])

    def _current() -> Settings:
        """取当前生效配置（便于数据源修改后即时反映）。"""
        return settings_service.current() if settings_service is not None else settings

    @router.get("/system/platform", response_model=Envelope, summary="平台信息")
    async def system_platform() -> Envelope:
        """返回版本、平台、目录与运行环境摘要（不含敏感路径细节以外的凭据）。"""
        current = _current()
        data_dir = current.platform.data_dir or platform.data_dir()
        config_dir = current.platform.config_dir or platform.config_dir()
        log_dir = current.platform.log_dir or platform.log_dir()
        build_info = _read_build_info()
        locale_utf8 = platform.locale_is_utf8()
        return Envelope.success(
            data={
                "version": current.app.version,
                "os": platform.os_tag(),
                "arch": platform.arch(),
                "storage": _STORAGE_LABEL,
                "glibc": _glibc_text(platform.glibc_version()),
                "buildTime": build_info.get("build_time", "-"),
                "dataDir": str(data_dir),
                "configDir": str(config_dir),
                "logDir": str(log_dir),
                "fsType": "case-sensitive"
                if platform.is_case_sensitive_fs(data_dir)
                else "case-insensitive",
                "networkFs": platform.is_network_fs(data_dir),
                "upx": build_info.get("upx", "false").lower() == "true",
                "modelVersion": _MODEL_VERSION,
                "locale": "utf-8" if locale_utf8 else "non-utf-8",
                "utf8": locale_utf8,
            },
            message="成功",
        )

    @router.get("/data-sources", response_model=Envelope, summary="外部数据源列表")
    async def data_sources() -> Envelope:
        """返回脱敏后的外部数据源配置（不含令牌与白名单）。"""
        current = _current()
        return Envelope.success(
            data=[
                {
                    "name": source.name,
                    "type": source.type,
                    "endpoint": _flatten_endpoint(source.endpoint),
                    "pollIntervalMs": source.poll_interval_ms,
                    "timeoutSeconds": source.timeout_seconds,
                    "qualityFallback": source.quality_fallback,
                }
                for source in current.external_sources.sources
            ],
            message="成功",
        )

    return router
