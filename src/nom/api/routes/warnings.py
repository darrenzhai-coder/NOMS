"""预警 API 路由工厂（F-WARN-02）。

查询/统计与状态转换端点分别位于 ``warnings_query`` / ``warnings_actions``，
本模块只负责创建 router 并注册，保持外部挂载方式不变。
"""

from __future__ import annotations

from fastapi import APIRouter

from nom.adapters.warning_repository_ext import WarningRepositoryExt
from nom.api.routes.warnings_actions import register_action_routes
from nom.api.routes.warnings_query import register_query_routes
from nom.application.audit_service import AuditService
from nom.application.warning_service import WarningService
from nom.ports.clock import Clock

__all__ = ["create_warnings_router"]


def create_warnings_router(
    *,
    warning_service: WarningService,
    repo_ext: WarningRepositoryExt,
    clock: Clock,
    audit: AuditService | None = None,
) -> APIRouter:
    """创建预警 API 路由。"""
    del clock  # 保留签名兼容；预警路由当前不直接使用时钟
    router = APIRouter(tags=["预警"])
    register_query_routes(router, warning_service=warning_service, repo_ext=repo_ext)
    register_action_routes(router, warning_service=warning_service, audit=audit)
    return router
