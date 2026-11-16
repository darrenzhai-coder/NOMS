"""规则 API 路由（F-SYS-01）。

提供规则查询、重载与校验接口。
承接 GB/T 46129—2025 6.1.3.3（规则配置管理）、7.3.7（规则版本追溯）。
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from nom.api.schemas.envelope import Envelope
from nom.application.errors import ErrorCode
from nom.application.rule_service import RuleService
from nom.domain.rule_registry import RuleEntry

__all__ = ["create_rules_router"]

_LOGGER = logging.getLogger("nom.api.routes.rules")


def create_rules_router(service: RuleService) -> APIRouter:
    """创建规则 API 路由。"""
    router = APIRouter(tags=["规则"])

    @router.get(
        "/api/rules",
        response_model=Envelope,
        summary="查询所有规则",
        description="查询所有规则条目，可按类型过滤。",
    )
    async def list_rules(
        type: str | None = Query(
            None,
            description="规则类型过滤（cleaning/diagnosis/warning），None 表示全部",
            examples=["cleaning", "diagnosis", "warning"],
        ),
    ) -> Envelope:
        """查询规则条目列表。"""
        try:
            rules = service.get_rules(type)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        payload = {
            "version": service.version,
            "loaded_at": service.loaded_at.isoformat(),
            "count": len(rules),
            "rules": [_serialize_rule_entry(r) for r in rules],
        }
        return Envelope.success(payload)

    @router.get(
        "/api/rules/{rule_type}",
        response_model=Envelope,
        summary="按类型查询规则",
        description="按规则类型查询所有规则条目。",
    )
    async def list_rules_by_type(
        rule_type: str,
    ) -> Envelope:
        """按类型查询规则条目列表。"""
        try:
            rules = service.get_rules(rule_type)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        payload = {
            "version": service.version,
            "loaded_at": service.loaded_at.isoformat(),
            "count": len(rules),
            "rules": [_serialize_rule_entry(r) for r in rules],
        }
        return Envelope.success(payload)

    @router.get(
        "/api/rules/{rule_type}/{rule_name}",
        response_model=Envelope,
        summary="查询单个规则",
        description="按名称与类型查询单个规则条目。",
    )
    async def get_rule(
        rule_type: str,
        rule_name: str,
    ) -> Envelope:
        """查询单个规则条目。"""
        try:
            entry = service.get_rule(rule_name, rule_type)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        if entry is None:
            return Envelope.failure(
                code=ErrorCode.NOT_FOUND,
                message=f"规则 '{rule_name}'（类型：{rule_type}）不存在",
            )

        return Envelope.success(_serialize_rule_entry(entry))

    @router.post(
        "/api/rules/reload",
        response_model=Envelope,
        summary="重新加载规则",
        description="清空现有规则注册表，重新扫描配置目录。",
    )
    async def reload_rules() -> Envelope:
        """重新加载所有规则。"""
        result = service.reload()
        return Envelope.success(result)

    return router


def _serialize_rule_entry(entry: RuleEntry) -> dict[str, Any]:
    """序列化规则条目为字典。"""
    return {
        "name": entry.name,
        "type": entry.type.value,
        "version": entry.version,
        "content_sha256": entry.content_sha256,
        "loaded_at": entry.loaded_at.isoformat(),
        "path": entry.path,
        "enabled": entry.enabled,
    }
