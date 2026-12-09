"""鸿蒙联调契约路由统一挂载（主文档 §6.3）。

集中在单个入口注册，避免 ``app.py`` 超出行数约束；不改变既有路由注册顺序：
本组路由路径与既有端点不重叠（``/diagnosis`` 精确 GET 与
``/diagnosis/{id}`` 可共存），不会造成路径遮蔽。
"""

from __future__ import annotations

from fastapi import FastAPI


from nom.api.routes.diagnosis_api import create_diagnosis_router
from nom.api.routes.equipment_ext import create_equipment_ext_router
from nom.api.routes.kb import create_kb_router
from nom.api.routes.system_info import create_system_info_router
from nom.application.kb_service import KbService
from nom.application.settings_service import SettingsService
from nom.ports.clock import Clock
from nom.ports.idgen import IdGen

__all__ = ["register_harmony_routes"]


def register_harmony_routes(
    app: FastAPI,
    *,
    clock: Clock | None,
    idgen: IdGen,
    settings_service: SettingsService | None = None,
    kb_service: KbService | None = None,
) -> None:
    """把设备/诊断/知识库/系统信息契约路由挂到 ``/api``。

    ``clock`` 未注入（最小只读测试应用）时不挂载，保持既有测试行为。
    知识库索引增量重建由服务首次检索触发（仅服务路径；``--check`` 不装配
    本路由，因此不会写盘，C-OBS-07）。
    """
    if clock is None:
        return
    settings = app.state.settings
    platform = app.state.platform
    app.include_router(
        create_equipment_ext_router(
            clock=clock,
            min_valid_sensors=settings.diagnosis.min_valid_sensors,
        ),
        prefix="/api",
    )
    app.include_router(create_diagnosis_router(clock=clock, idgen=idgen), prefix="/api")

    # 知识库：真实 FTS5 索引由 bootstrap 构造后注入；未注入时退化为演示条目（AC-KB-01）。
    kb_service = kb_service or getattr(app.state, "kb_service", None)
    app.include_router(create_kb_router(kb_service), prefix="/api")

    app.include_router(
        create_system_info_router(
            settings=settings,
            platform=platform,
            settings_service=settings_service,
        ),
        prefix="/api",
    )
