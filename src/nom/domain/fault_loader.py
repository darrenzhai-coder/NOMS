"""领域层：故障模式加载器 + 版本链 + 零代码扩展校验（C-DOM-09）。

本模块定义加载端口与校验/合并纯函数。**新增故障模式只能加数据，不能改本层代码**（C-DOM-09）。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Protocol, runtime_checkable

from nom.domain.fault import _ASCII_CODE_RE, FaultMode, FaultModeCatalog, Severity

__all__ = [
    "FaultModeRepository",
    "CatalogVersion",
    "FaultModeLoader",
    "validate_catalog",
    "merge_placeholder_catalog",
]

_PLACEHOLDER_PREFIX = "_HOLD_"


# ---------------------------------------------------------------------------
# 端口：领域层端口（由 application 层实现）
# ---------------------------------------------------------------------------


@runtime_checkable
class FaultModeRepository(Protocol):
    """故障模式目录仓储端口（由 application 层实现）。

    领域层是唯一消费方，端口定义在这里以保持依赖方向。
    """

    def load_catalog(self, version: str) -> FaultModeCatalog: ...

    def list_versions(self) -> tuple[str, ...]: ...


# ---------------------------------------------------------------------------
# 版本元数据
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class CatalogVersion:
    """目录版本元数据。"""

    version: str
    path: Path
    sha256: str
    generated_at: datetime


# ---------------------------------------------------------------------------
# 加载器
# ---------------------------------------------------------------------------


class FaultModeLoader:
    """故障模式目录加载器（依赖注入 FaultModeRepository）。"""

    __slots__ = ("_repo",)

    def __init__(self, repo: FaultModeRepository) -> None:
        self._repo = repo

    def load_latest(self) -> FaultModeCatalog:
        """加载最新版本目录。"""
        versions = self._repo.list_versions()
        if not versions:
            return FaultModeCatalog.empty()
        latest = versions[-1]
        return self._repo.load_catalog(latest)


# ---------------------------------------------------------------------------
# 校验（纯函数，不依赖任何端口）
# ---------------------------------------------------------------------------


def validate_catalog(catalog: FaultModeCatalog) -> list[str]:
    """校验目录完整性，返回问题列表（空 = 通过）。

    占位条目（code 以 ``_HOLD_`` 开头）只做格式校验，不做业务完整性校验。
    """
    problems: list[str] = []
    seen: set[str] = set()
    for m in catalog.modes:
        is_placeholder = m.code.startswith(_PLACEHOLDER_PREFIX)
        # 格式校验（所有条目）
        if m.code and not _ASCII_CODE_RE.match(m.code):
            problems.append(f"故障模式 {m.code!r}: code 必须为 ASCII 标识符")

        if not m.code:
            problems.append(f"故障模式 code 为空: {m.name_zh!r}")
        if not m.name_zh:
            problems.append(f"故障模式 {m.code!r}: name_zh 为空")
        if m.code in seen:
            problems.append(f"重复的故障模式 code: {m.code!r}")
        seen.add(m.code)
        if not isinstance(m.severity, Severity):
            problems.append(f"故障模式 {m.code!r}: severity 非法")
        # 占位条目跳过业务完整性校验
        if is_placeholder:
            continue
        if not m.applicable_categories:
            problems.append(f"故障模式 {m.code!r}: applicable_categories 至少 1 个")
        if not m.symptoms:
            problems.append(f"故障模式 {m.code!r}: symptoms 至少 1 条")
        if not m.actions:
            problems.append(f"故障模式 {m.code!r}: actions 至少 1 条")
    return problems


# ---------------------------------------------------------------------------
# 合并占位目录（TBD-06 未签署时用）
# ---------------------------------------------------------------------------


def merge_placeholder_catalog(
    base: FaultModeCatalog,
    placeholder: FaultModeCatalog,
) -> FaultModeCatalog:
    """合并占位目录到基础目录。

    - 占位条目 code 以 ``_HOLD_`` 开头。
    - 占位条目排在所有正常条目之后。
    - code 冲突时保留基础目录条目，丢弃占位条目。
    """
    real: list[FaultMode] = []
    holds: list[FaultMode] = []
    seen: set[str] = set()

    for m in base.modes:
        real.append(m)
        seen.add(m.code)

    for m in placeholder.modes:
        if m.code in seen:
            continue
        if m.code.startswith(_PLACEHOLDER_PREFIX):
            holds.append(m)
        else:
            real.append(m)
        seen.add(m.code)

    modes = tuple(real) + tuple(holds)
    return FaultModeCatalog(
        version=base.version,
        generated_at=base.generated_at,
        modes=modes,
    )
