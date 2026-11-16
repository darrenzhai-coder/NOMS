"""RTM API 路由（F-SYS-12、GB/T 46129—2025 9.1.1）。

只读返回 RTM 矩阵、覆盖率与证据包摘要。
不触发迁移、播种或后台任务。
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from nom.api.schemas.envelope import Envelope
from nom.application.errors import ErrorCode
from nom.application.rtm_service import RtmService

__all__ = [
    "create_rtm_router",
    "inject_rtm_service",
]

_LOGGER = logging.getLogger("nom.api.rtm")

# 运行时注入的 RTM 服务实例
_rtm_service: RtmService | None = None

router = APIRouter(tags=["RTM"])


def _get_rtm_service() -> RtmService:
    """获取已注入的 RTM 服务实例。"""
    if _rtm_service is None:
        raise HTTPException(status_code=503, detail="RTM 服务未装配")
    return _rtm_service


def create_rtm_router(rtm_service: RtmService | None = None) -> APIRouter:
    """创建 RTM 路由。

    Args:
        rtm_service: RTM 服务实例（由 bootstrap 注入）
    """
    if rtm_service is not None:
        inject_rtm_service(rtm_service)

    @router.get(
        "/api/rtm/matrix",
        response_model=Envelope,
        summary="获取 RTM 矩阵",
        description="返回完整的追溯矩阵，包含所有 F-xxx → AC-xxx → 测试用例的映射。",
    )
    async def rtm_matrix() -> Envelope:
        """获取 RTM 矩阵。"""
        try:
            svc = _get_rtm_service()
            report = svc.build_matrix()
            return Envelope.success(svc.to_dict(report))
        except FileNotFoundError as e:
            _LOGGER.warning("主文档不存在：%s", e)
            return Envelope.failure(ErrorCode.UNAVAILABLE, message="主文档不存在")
        except HTTPException:
            raise
        except Exception as exc:  # noqa: BLE001
            _LOGGER.exception("RTM 生成失败")
            return Envelope.failure(ErrorCode.INTERNAL, message=f"RTM 生成失败：{exc}")

    @router.get(
        "/api/rtm/coverage",
        response_model=Envelope,
        summary="获取 RTM 覆盖率",
        description="返回覆盖率统计与缺失项。",
    )
    async def rtm_coverage() -> Envelope:
        """获取 RTM 覆盖率。"""
        try:
            svc = _get_rtm_service()
            result = svc.verify_coverage()
            return Envelope.success(result)
        except FileNotFoundError as e:
            _LOGGER.warning("主文档不存在：%s", e)
            return Envelope.failure(ErrorCode.UNAVAILABLE, message="主文档不存在")
        except HTTPException:
            raise
        except Exception as exc:  # noqa: BLE001
            _LOGGER.exception("覆盖率验证失败")
            return Envelope.failure(ErrorCode.INTERNAL, message=f"覆盖率验证失败：{exc}")

    @router.post(
        "/api/rtm/evidence-package",
        response_model=Envelope,
        summary="生成验收证据包",
        description="按 AC 逐条给出：执行命令、最近一次结果、环境标识、时间戳与产物 sha256。",
    )
    async def generate_evidence_package(
        feature_id: str = Query(..., description="功能编号，如 F-SYS-12"),
    ) -> Envelope:
        """生成验收证据包。"""
        try:
            svc = _get_rtm_service()
            package = svc.generate_evidence_package(feature_id)
            return Envelope.success(
                {
                    "feature_id": package.feature_id,
                    "ac_id": package.ac_id,
                    "generated_at": package.generated_at.isoformat(),
                    "evidence_count": len(package.entries),
                    "summary_path": str(package.summary_path),
                    "sha256": package.sha256,
                }
            )
        except ValueError as e:
            return Envelope.failure(ErrorCode.NOT_FOUND, message=str(e))
        except FileNotFoundError as e:
            _LOGGER.warning("主文档不存在：%s", e)
            return Envelope.failure(ErrorCode.UNAVAILABLE, message="主文档不存在")
        except HTTPException:
            raise
        except Exception as exc:  # noqa: BLE001
            _LOGGER.exception("证据包生成失败")
            return Envelope.failure(ErrorCode.INTERNAL, message=f"证据包生成失败：{exc}")

    @router.post(
        "/api/rtm/evidence-package/all",
        response_model=Envelope,
        summary="生成所有验收证据包",
        description="生成所有功能的验收证据包。",
    )
    async def generate_all_evidence_packages() -> Envelope:
        """生成所有功能的验收证据包。"""
        try:
            svc = _get_rtm_service()
            packages = svc.generate_all_evidence_packages()
            return Envelope.success(
                {
                    "total": len(packages),
                    "packages": [
                        {
                            "feature_id": p.feature_id,
                            "ac_id": p.ac_id,
                            "generated_at": p.generated_at.isoformat(),
                            "evidence_count": len(p.entries),
                            "sha256": p.sha256,
                        }
                        for p in packages
                    ],
                }
            )
        except FileNotFoundError as e:
            _LOGGER.warning("主文档不存在：%s", e)
            return Envelope.failure(ErrorCode.UNAVAILABLE, message="主文档不存在")
        except HTTPException:
            raise
        except Exception as exc:  # noqa: BLE001
            _LOGGER.exception("证据包生成失败")
            return Envelope.failure(ErrorCode.INTERNAL, message=f"证据包生成失败：{exc}")

    return router


def inject_rtm_service(service: RtmService) -> None:
    """注入 RTM 服务实例（由 bootstrap 调用）。"""
    global _rtm_service
    _rtm_service = service
    _LOGGER.info("RTM 服务已装配：%s", type(service).__name__)


# 兼容旧代码的依赖注入函数
def _rtm_service(request: Any) -> RtmService:  # pragma: no cover - injected by bootstrap
    return request.app.state.rtm_service


@router.get("/matrix")
async def rtm_matrix(
    svc: RtmService = Depends(_rtm_service),
) -> dict[str, Any]:
    """获取 RTM 矩阵。

    返回完整的追溯矩阵，包含所有 F-xxx → AC-xxx → 测试用例的映射。
    """
    try:
        report = svc.build_matrix()
        return svc.to_dict(report)
    except FileNotFoundError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"RTM 生成失败: {e}") from e


@router.get("/coverage")
async def rtm_coverage(
    svc: RtmService = Depends(_rtm_service),
) -> dict[str, Any]:
    """获取 RTM 覆盖率。

    返回覆盖率统计与缺失项。
    """
    try:
        return svc.verify_coverage()
    except FileNotFoundError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"覆盖率验证失败: {e}") from e


@router.post("/evidence-package")
async def generate_evidence_package(
    feature_id: str = Query(..., description="功能编号，如 F-SYS-12"),
    svc: RtmService = Depends(_rtm_service),
) -> dict[str, Any]:
    """生成验收证据包。

    按 AC 逐条给出：执行命令、最近一次结果、环境标识、时间戳与产物 sha256。
    """
    try:
        package = svc.generate_evidence_package(feature_id)
        return {
            "feature_id": package.feature_id,
            "ac_id": package.ac_id,
            "generated_at": package.generated_at.isoformat(),
            "evidence_count": len(package.entries),
            "summary_path": str(package.summary_path),
            "sha256": package.sha256,
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except FileNotFoundError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"证据包生成失败: {e}") from e


@router.post("/evidence-package/all")
async def generate_all_evidence_packages(
    svc: RtmService = Depends(_rtm_service),
) -> dict[str, Any]:
    """生成所有功能的验收证据包。"""
    try:
        packages = svc.generate_all_evidence_packages()
        return {
            "total": len(packages),
            "packages": [
                {
                    "feature_id": p.feature_id,
                    "ac_id": p.ac_id,
                    "generated_at": p.generated_at.isoformat(),
                    "evidence_count": len(p.entries),
                    "sha256": p.sha256,
                }
                for p in packages
            ],
        }
    except FileNotFoundError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"证据包生成失败: {e}") from e
