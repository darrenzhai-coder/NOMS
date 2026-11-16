"""需求追溯矩阵（RTM）领域层（F-SYS-12、GB/T 46129—2025 9.1.1）。

提供需求→功能→测试→证据的可追溯链路，禁止手工维护两份来源。
每个 F-xxx 至少映射到一条可自动化 AC-xxx 与一个测试节点（C-TEST-07）。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path

__all__ = [
    "RtmStatus",
    "TraceabilityEntry",
    "RtmReport",
    "EvidencePackage",
    "EvidenceItem",
]


# ---------------------------------------------------------------------------
# 枚举
# ---------------------------------------------------------------------------


class RtmStatus(StrEnum):
    """RTM 条目验证状态。"""

    PASS = "pass"
    FAIL = "fail"
    SKIP = "skip"
    PENDING = "pending"


# ---------------------------------------------------------------------------
# 值对象
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class EvidenceItem:
    """证据条目（不可变值对象）。

    证据包含执行命令、结果、平台/架构/glibc、时间戳与产物 sha256。
    skip 必须写明原因，且区分"沙箱限制"与"平台缺陷"。
    """

    command: str
    result: str
    platform: str
    architecture: str
    glibc_version: str | None
    timestamp: datetime
    artifact_sha256: str | None = None
    skip_reason: str | None = None
    is_sandbox_limit: bool = False

    def __post_init__(self) -> None:
        if not self.command:
            raise ValueError("command 不能为空")
        if not self.result:
            raise ValueError("result 不能为空")
        if self.result == "skip" and not self.skip_reason:
            raise ValueError("skip 状态必须提供 skip_reason")


@dataclass(frozen=True, slots=True)
class TraceabilityEntry:
    """追溯矩阵条目（不可变值对象）。

    每个 F-xxx 至少映射到一条 AC-xxx 与一个测试节点。
    禁止手工维护，必须由脚本从主文档功能总表、AC 汇总与 tests/ 生成。
    """

    requirement_id: str  # 条款号，如 "9.1.1"
    feature_id: str  # 功能编号，如 "F-SYS-12"
    test_case_id: str  # 测试用例 ID，如 "test_rtm_matrix_build"
    ac_id: str  # 验收标准编号，如 "AC-SYS-10"
    status: RtmStatus
    evidence_path: Path | None  # 证据文件路径
    verified_at: datetime
    test_file: Path | None = None  # 测试文件路径
    evidence: EvidenceItem | None = None

    def __post_init__(self) -> None:
        if not self.requirement_id:
            raise ValueError("requirement_id 不能为空")
        if not self.feature_id:
            raise ValueError("feature_id 不能为空")
        if not self.ac_id:
            raise ValueError("ac_id 不能为空")
        # PENDING 状态允许 test_case_id 为空（待关联）
        if not self.test_case_id and self.status != RtmStatus.PENDING:
            raise ValueError("test_case_id 不能为空（非 PENDING 状态）")


@dataclass(frozen=True, slots=True)
class RtmReport:
    """RTM 报告（不可变值对象）。"""

    generated_at: datetime
    entries: tuple[TraceabilityEntry, ...]
    total_features: int
    covered_features: int
    coverage_rate: float
    missing_ac: tuple[str, ...]  # 无 AC 的 F-xxx 列表
    missing_tests: tuple[str, ...]  # 无测试节点的 F-xxx 列表

    def __post_init__(self) -> None:
        if not 0.0 <= self.coverage_rate <= 1.0:
            raise ValueError("coverage_rate 必须在 [0, 1] 范围内")


@dataclass(frozen=True, slots=True)
class EvidencePackage:
    """验收证据包（不可变值对象）。"""

    generated_at: datetime
    feature_id: str
    ac_id: str
    entries: tuple[EvidenceItem, ...]
    summary_path: Path
    sha256: str

    def __post_init__(self) -> None:
        if not self.feature_id:
            raise ValueError("feature_id 不能为空")
        if not self.ac_id:
            raise ValueError("ac_id 不能为空")
        if not self.sha256:
            raise ValueError("sha256 不能为空")
