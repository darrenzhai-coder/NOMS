"""只读自检执行器（C-OBS-07、ADR-0017/0018）。

从 ``bootstrap.py`` 下沉的装配与探测汇总逻辑：``--check`` 与 ``/api/health``
共用同一实现。本模块只执行只读探测，不写文件、不迁移、不启动后台任务。
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from nom.adapters.clock_system import SystemClock
from nom.adapters.ntp_client import SntpTimeProbe
from nom.adapters.probes import (
    check_case_sensitivity,
    check_db,
    check_disk_space,
    check_glibc,
    check_locale,
    check_network_fs,
    check_port,
    check_writable,
    directory_usage_bytes,
)
from nom.application.capacity_alert import evaluate_capacity
from nom.application.config import Settings
from nom.application.self_check import CheckItem, CheckReport, summarize
from nom.application.time_sync import TimeSyncService
from nom.db.schema import expected_head, is_known_revision
from nom.domain.time_source import TimeCheckOutcome
from nom.ports.platform import Platform
from nom.ports.time_probe import TimeProbe

__all__ = ["build_clock", "collect_checks"]

_LOGGER = logging.getLogger("nom.self_check_runner")


def _default_platform() -> Platform:
    """延迟导入装配根，避免模块级循环依赖。"""
    from nom.bootstrap import create_platform

    return create_platform()


def _resource_dir() -> Path:
    """返回静态资源根目录（开发态为仓库根；打包态为 PyInstaller 解包目录）。"""
    frozen_root = getattr(sys, "_MEIPASS", None)
    if frozen_root:
        return Path(frozen_root)
    return Path(__file__).resolve().parents[2]


def _expected_head() -> str | None:
    """读取迁移脚本 head；脚本缺失时返回 ``None`` 而不是让自检崩溃。"""
    try:
        return expected_head()
    except Exception:  # noqa: BLE001 - 打包缺失脚本不应阻断启动
        _LOGGER.debug("无法读取迁移脚本 head", exc_info=True)
        return None


def collect_checks(
    settings: Settings,
    *,
    platform: Platform | None = None,
    include_port: bool = False,
    strict_assets: bool = False,
    strict_models: bool = False,
    time_probe: TimeProbe | None = None,
    time_check: TimeCheckOutcome | None = None,
) -> CheckReport:
    """执行只读自检；``--check`` 与 ``/api/health`` 共用（C-OBS-07）。"""
    platform = platform or _default_platform()
    data_dir = settings.platform.data_dir or platform.data_dir()

    # 配置项必须反映当前生效值，设置页保存后自检可观察到新值（G17）。
    items: list[CheckItem] = [
        CheckItem(
            "config",
            True,
            (
                f"已加载 {settings.app.name} v{settings.app.version}｜"
                f"保留期 {settings.data.retention_days} 天｜"
                f"置信度高阈值 {settings.diagnosis.confidence_high}"
            ),
        ),
    ]
    for probe in (
        check_writable(data_dir),
        check_disk_space(data_dir),
        check_network_fs(platform, data_dir),
        check_db(
            settings.data.db_path,
            expected=_expected_head(),
            is_known=is_known_revision,
        ),
        check_locale(platform),
        check_glibc(platform),
        check_case_sensitivity(platform, data_dir),
    ):
        items.append(CheckItem(name=probe.name, ok=probe.ok, detail=probe.detail))

    if time_check is None:
        time_check = (
            TimeSyncService(time_probe or SntpTimeProbe()).evaluate(settings.time_source).outcome
        )
    items.append(CheckItem("time_source", time_check.ok, time_check.detail))

    capacity = evaluate_capacity(directory_usage_bytes(data_dir), settings.storage.max_bytes)
    items.append(CheckItem("capacity", True, capacity.detail))

    items.append(_assets_item(strict_assets))
    items.append(_models_item(strict_models))
    items.append(_llm_item(settings))
    if include_port:
        probe = check_port(settings.app.listen_host, settings.app.listen_port)
        items.append(CheckItem(name=probe.name, ok=probe.ok, detail=probe.detail))
    return summarize(items)


def build_clock(
    settings: Settings,
    probe: TimeProbe | None = None,
) -> tuple[SystemClock, TimeCheckOutcome]:
    """按时间源配置构造时钟；返回时钟与自检结论（ADR-0017）。"""
    outcome = TimeSyncService(probe or SntpTimeProbe()).evaluate(settings.time_source).outcome
    return SystemClock(time_source=outcome.source.value), outcome


def _assets_item(strict: bool) -> CheckItem:
    """静态资源检查；M3 交付前作为信息项。"""
    root = _resource_dir()
    index_ok = (root / "templates" / "index.html").is_file()
    static_dir = root / "static"
    static_ok = static_dir.is_dir() and any(static_dir.rglob("*"))
    if index_ok and static_ok:
        return CheckItem("assets", True, f"静态资源目录存在：{root}")
    detail = "静态产物尚未构建（M3 交付），当前不阻塞启动"
    return CheckItem("assets", ok=not strict, detail=detail)


def _models_item(strict: bool) -> CheckItem:
    """模型可加载性检查；M2 交付前作为信息项。"""
    models_dir = _resource_dir() / "models"
    if models_dir.is_dir():
        return CheckItem("models", True, f"模型目录存在：{models_dir}")
    detail = "模型注册表尚未接入（M2 交付），当前无模型可加载"
    return CheckItem("models", ok=not strict, detail=detail)


def _llm_item(settings: Settings) -> CheckItem:
    """LLM 表述层状态（F-KB-02、ADR-0021）：缺密钥只提示，不阻塞启动。"""
    cfg = settings.llm
    if not cfg.enabled:
        return CheckItem("llm", True, "LLM 未启用（离线模板模式）")
    api_key = os.environ.get(cfg.api_key_env) or cfg.api_key
    if not api_key:
        return CheckItem(
            "llm",
            True,
            f"未配置密钥（{cfg.api_key_env} 或 local.yaml），已降级为模板",
        )
    return CheckItem(
        "llm",
        True,
        f"已启用：{cfg.endpoint}｜model={cfg.model}｜mode={cfg.decision_mode}",
    )
