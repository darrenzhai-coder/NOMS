"""RTM 单元测试（F-SYS-12、GB/T 46129—2025 9.1.1）。

覆盖矩阵构建/覆盖率计算/证据包生成/边界场景。
不启动服务、不联网；只验证 RTM 逻辑。
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest

from nom.application.rtm_service import RtmService
from nom.domain.rtm import (
    EvidenceItem,
    EvidencePackage,
    RtmReport,
    RtmStatus,
    TraceabilityEntry,
)
from nom.ports.clock import Clock

# ---------------------------------------------------------------------------
# 桩件
# ---------------------------------------------------------------------------


class StubClock(Clock):
    def __init__(self, now: datetime | None = None) -> None:
        self._now = now or datetime(2026, 11, 8, 12, 0, 0)

    def now(self) -> datetime:
        return self._now

    def now_utc(self) -> datetime:
        return self._now


# ---------------------------------------------------------------------------
# 辅助
# ---------------------------------------------------------------------------

SPEC_TEXT = """# NOM 文档 v1.8

### 3.1 功能总表

| 编号 | 功能 |
|---|---|
| F-SYS-12 | 验收证据包与 RTM |
| F-DATA-05 | 外部只读数据源 |
| F-FMEA-01 | FMEA 库 |

### 3.2 验收标准

| 编号 | 所属功能 | 验收标准 |
|---|---|---|
| AC-SYS-10 | F-SYS-12 | RTM 由脚本生成 |
| AC-DATA-07 | F-DATA-05 | 四类外部接入 |
| AC-FMEA-01 | F-FMEA-01 | FMEA 条目字段齐全 |

### 其他章节

F-NOPE-01 不在功能总表。
"""


def _write_spec(path: Path, content: str = SPEC_TEXT) -> None:
    path.write_text(content, encoding="utf-8")


def _write_test_file(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")


def _make_service(
    spec_path: Path,
    tests_dir: Path,
    reports_dir: Path,
    clock: StubClock | None = None,
) -> RtmService:
    return RtmService(
        clock=clock or StubClock(),
        spec_path=spec_path,
        tests_dir=tests_dir,
        reports_dir=reports_dir,
    )


# ---------------------------------------------------------------------------
# 值对象测试
# ---------------------------------------------------------------------------


class TestTraceabilityEntry:
    def test_valid(self) -> None:
        entry = TraceabilityEntry(
            requirement_id="9.1.1",
            feature_id="F-SYS-12",
            test_case_id="test_rtm_matrix_build",
            ac_id="AC-SYS-10",
            status=RtmStatus.PASS,
            evidence_path=Path("/tmp/evidence.json"),
            verified_at=datetime.utcnow(),
        )
        assert entry.requirement_id == "9.1.1"
        assert entry.feature_id == "F-SYS-12"
        assert entry.status == RtmStatus.PASS

    def test_empty_requirement_id_raises(self) -> None:
        with pytest.raises(ValueError, match="requirement_id"):
            TraceabilityEntry(
                requirement_id="",
                feature_id="F-SYS-12",
                test_case_id="test_x",
                ac_id="AC-SYS-10",
                status=RtmStatus.PASS,
                evidence_path=None,
                verified_at=datetime.utcnow(),
            )

    def test_empty_feature_id_raises(self) -> None:
        with pytest.raises(ValueError, match="feature_id"):
            TraceabilityEntry(
                requirement_id="9.1.1",
                feature_id="",
                test_case_id="test_x",
                ac_id="AC-SYS-10",
                status=RtmStatus.PASS,
                evidence_path=None,
                verified_at=datetime.utcnow(),
            )


class TestEvidenceItem:
    def test_valid(self) -> None:
        item = EvidenceItem(
            command="pytest tests/unit/test_rtm.py -v",
            result="pass",
            platform="linux",
            architecture="x86_64",
            glibc_version="2.31",
            timestamp=datetime.utcnow(),
        )
        assert item.result == "pass"
        assert item.platform == "linux"

    def test_skip_without_reason_raises(self) -> None:
        with pytest.raises(ValueError, match="skip_reason"):
            EvidenceItem(
                command="pytest test.py",
                result="skip",
                platform="linux",
                architecture="x86_64",
                glibc_version=None,
                timestamp=datetime.utcnow(),
            )

    def test_skip_with_reason_valid(self) -> None:
        item = EvidenceItem(
            command="pytest test.py",
            result="skip",
            platform="linux",
            architecture="x86_64",
            glibc_version=None,
            timestamp=datetime.utcnow(),
            skip_reason="沙箱禁止回环 socket",
            is_sandbox_limit=True,
        )
        assert item.skip_reason == "沙箱禁止回环 socket"
        assert item.is_sandbox_limit is True


class TestRtmReport:
    def test_valid(self) -> None:
        report = RtmReport(
            generated_at=datetime.utcnow(),
            entries=(),
            total_features=3,
            covered_features=2,
            coverage_rate=0.6667,
            missing_ac=("F-SYS-12",),
            missing_tests=(),
        )
        assert report.total_features == 3
        assert report.coverage_rate == 0.6667

    def test_invalid_coverage_raises(self) -> None:
        with pytest.raises(ValueError, match="coverage_rate"):
            RtmReport(
                generated_at=datetime.utcnow(),
                entries=(),
                total_features=1,
                covered_features=0,
                coverage_rate=1.5,
                missing_ac=(),
                missing_tests=(),
            )


# ---------------------------------------------------------------------------
# 服务测试
# ---------------------------------------------------------------------------


class TestRtmServiceBuildMatrix:
    def test_basic(self, tmp_path: Path) -> None:
        spec_path = tmp_path / "spec.md"
        tests_dir = tmp_path / "tests"
        reports_dir = tmp_path / "reports"
        _write_spec(spec_path)
        tests_dir.mkdir()
        reports_dir.mkdir()

        # 写入测试文件
        _write_test_file(
            tests_dir / "test_rtm.py",
            """
import pytest

def test_f_sys_12_matrix_build():
    pass

def test_f_sys_12_coverage():
    pass
""",
        )

        svc = _make_service(spec_path, tests_dir, reports_dir)
        report = svc.build_matrix()

        assert report.total_features == 3
        assert report.covered_features == 3
        assert report.coverage_rate == 1.0
        assert len(report.entries) >= 3

    def test_missing_spec_raises(self, tmp_path: Path) -> None:
        spec_path = tmp_path / "nonexistent.md"
        tests_dir = tmp_path / "tests"
        reports_dir = tmp_path / "reports"
        tests_dir.mkdir()
        reports_dir.mkdir()

        svc = _make_service(spec_path, tests_dir, reports_dir)
        with pytest.raises(FileNotFoundError):
            svc.build_matrix()

    def test_empty_tests_dir(self, tmp_path: Path) -> None:
        spec_path = tmp_path / "spec.md"
        tests_dir = tmp_path / "tests"
        reports_dir = tmp_path / "reports"
        _write_spec(spec_path)
        tests_dir.mkdir()
        reports_dir.mkdir()

        svc = _make_service(spec_path, tests_dir, reports_dir)
        report = svc.build_matrix()

        # 没有测试用例时，missing_tests 应包含所有 F
        assert report.total_features == 3
        assert len(report.missing_tests) == 3

    def test_parse_f_ids_from_spec(self, tmp_path: Path) -> None:
        spec_path = tmp_path / "spec.md"
        tests_dir = tmp_path / "tests"
        reports_dir = tmp_path / "reports"
        _write_spec(spec_path)
        tests_dir.mkdir()
        reports_dir.mkdir()

        svc = _make_service(spec_path, tests_dir, reports_dir)
        report = svc.build_matrix()

        # 应解析到 3 个 F 编号
        f_ids = {e.feature_id for e in report.entries}
        assert "F-SYS-12" in f_ids
        assert "F-DATA-05" in f_ids
        assert "F-FMEA-01" in f_ids


class TestRtmServiceVerifyCoverage:
    def test_basic(self, tmp_path: Path) -> None:
        spec_path = tmp_path / "spec.md"
        tests_dir = tmp_path / "tests"
        reports_dir = tmp_path / "reports"
        _write_spec(spec_path)
        tests_dir.mkdir()
        reports_dir.mkdir()

        _write_test_file(
            tests_dir / "test_rtm.py",
            """
def test_f_sys_12_matrix_build():
    pass
""",
        )

        svc = _make_service(spec_path, tests_dir, reports_dir)
        result = svc.verify_coverage()

        assert result["total_features"] == 3
        assert "coverage_rate" in result
        assert "generated_at" in result
        assert "is_complete" in result


class TestRtmServiceEvidencePackage:
    def test_basic(self, tmp_path: Path) -> None:
        spec_path = tmp_path / "spec.md"
        tests_dir = tmp_path / "tests"
        reports_dir = tmp_path / "reports"
        _write_spec(spec_path)
        tests_dir.mkdir()
        reports_dir.mkdir()

        clock = StubClock()
        svc = _make_service(spec_path, tests_dir, reports_dir, clock=clock)

        package = svc.generate_evidence_package("F-SYS-12")

        assert package.feature_id == "F-SYS-12"
        assert package.ac_id == "AC-SYS-10"
        assert package.generated_at == clock.now()
        assert package.summary_path.is_file()
        assert len(package.sha256) == 64

    def test_invalid_feature_id_raises(self, tmp_path: Path) -> None:
        spec_path = tmp_path / "spec.md"
        tests_dir = tmp_path / "tests"
        reports_dir = tmp_path / "reports"
        _write_spec(spec_path)
        tests_dir.mkdir()
        reports_dir.mkdir()

        svc = _make_service(spec_path, tests_dir, reports_dir)
        with pytest.raises(ValueError, match="未找到"):
            svc.generate_evidence_package("F-NOPE-01")

    def test_generate_all(self, tmp_path: Path) -> None:
        spec_path = tmp_path / "spec.md"
        tests_dir = tmp_path / "tests"
        reports_dir = tmp_path / "reports"
        _write_spec(spec_path)
        tests_dir.mkdir()
        reports_dir.mkdir()

        svc = _make_service(spec_path, tests_dir, reports_dir)
        packages = svc.generate_all_evidence_packages()

        assert len(packages) == 3
        assert all(isinstance(p, EvidencePackage) for p in packages)


class TestRtmServiceToDict:
    def test_serialize(self, tmp_path: Path) -> None:
        spec_path = tmp_path / "spec.md"
        tests_dir = tmp_path / "tests"
        reports_dir = tmp_path / "reports"
        _write_spec(spec_path)
        tests_dir.mkdir()
        reports_dir.mkdir()

        svc = _make_service(spec_path, tests_dir, reports_dir)
        report = svc.build_matrix()
        d = svc.to_dict(report)

        assert "entries" in d
        assert "total_features" in d
        assert d["total_features"] == 3


# ---------------------------------------------------------------------------
# 边界测试
# ---------------------------------------------------------------------------


class TestEdgeCases:
    def test_spec_without_function_table(self, tmp_path: Path) -> None:
        spec_path = tmp_path / "spec.md"
        tests_dir = tmp_path / "tests"
        reports_dir = tmp_path / "reports"
        spec_path.write_text("# 没有功能总表\n\n没有 F 编号。\n", encoding="utf-8")
        tests_dir.mkdir()
        reports_dir.mkdir()

        svc = _make_service(spec_path, tests_dir, reports_dir)
        report = svc.build_matrix()

        assert report.total_features == 0
        assert report.coverage_rate == 0.0

    def test_spec_without_ac_section(self, tmp_path: Path) -> None:
        spec_path = tmp_path / "spec.md"
        tests_dir = tmp_path / "tests"
        reports_dir = tmp_path / "reports"
        spec_path.write_text(
            """### 3.1 功能总表

| 编号 | 功能 |
|---|---|
| F-SYS-12 | RTM |

没有验收标准章节。
""",
            encoding="utf-8",
        )
        tests_dir.mkdir()
        reports_dir.mkdir()

        svc = _make_service(spec_path, tests_dir, reports_dir)
        report = svc.build_matrix()

        # 没有 AC 章节时，F-SYS-12 应在 missing_ac 中
        assert "F-SYS-12" in report.missing_ac

    def test_test_file_with_multiple_f_ids(self, tmp_path: Path) -> None:
        spec_path = tmp_path / "spec.md"
        tests_dir = tmp_path / "tests"
        reports_dir = tmp_path / "reports"
        _write_spec(spec_path)
        tests_dir.mkdir()
        reports_dir.mkdir()

        # 一个测试文件关联多个 F 编号
        _write_test_file(
            tests_dir / "test_multi.py",
            """
# F-SYS-12 F-DATA-05
def test_f_sys_12_and_data():
    pass
""",
        )

        svc = _make_service(spec_path, tests_dir, reports_dir)
        report = svc.build_matrix()

        # 测试用例应同时关联 F-SYS-12 和 F-DATA-05
        f_sys_12_entries = [e for e in report.entries if e.feature_id == "F-SYS-12"]
        f_data_05_entries = [e for e in report.entries if e.feature_id == "F-DATA-05"]
        assert len(f_sys_12_entries) > 0
        assert len(f_data_05_entries) > 0

    def test_nonexistent_tests_dir(self, tmp_path: Path) -> None:
        spec_path = tmp_path / "spec.md"
        tests_dir = tmp_path / "nonexistent"
        reports_dir = tmp_path / "reports"
        _write_spec(spec_path)
        reports_dir.mkdir()

        svc = _make_service(spec_path, tests_dir, reports_dir)
        report = svc.build_matrix()

        # tests/ 不存在时应正常返回
        assert report.total_features == 3

    def test_reports_dir_created(self, tmp_path: Path) -> None:
        spec_path = tmp_path / "spec.md"
        tests_dir = tmp_path / "tests"
        reports_dir = tmp_path / "reports"
        _write_spec(spec_path)
        tests_dir.mkdir()
        # reports_dir 不预先创建

        clock = StubClock()
        svc = _make_service(spec_path, tests_dir, reports_dir, clock=clock)

        package = svc.generate_evidence_package("F-SYS-12")

        # reports_dir 应自动创建
        assert reports_dir.is_dir()
        assert package.summary_path.is_file()


# ---------------------------------------------------------------------------
# 集成测试
# ---------------------------------------------------------------------------


class TestIntegration:
    def test_full_workflow(self, tmp_path: Path) -> None:
        """完整工作流：构建矩阵 → 验证覆盖率 → 生成证据包。"""
        spec_path = tmp_path / "spec.md"
        tests_dir = tmp_path / "tests"
        reports_dir = tmp_path / "reports"
        _write_spec(spec_path)
        tests_dir.mkdir()
        reports_dir.mkdir()

        _write_test_file(
            tests_dir / "test_rtm.py",
            '''
def test_f_sys_12_matrix_build():
    """F-SYS-12 矩阵构建测试。"""
    pass
''',
        )

        clock = StubClock()
        svc = _make_service(spec_path, tests_dir, reports_dir, clock=clock)

        # 1. 构建矩阵
        report = svc.build_matrix()
        assert report.total_features == 3

        # 2. 验证覆盖率
        coverage = svc.verify_coverage()
        assert coverage["total_features"] == 3

        # 3. 生成证据包
        package = svc.generate_evidence_package("F-SYS-12")
        assert package.feature_id == "F-SYS-12"
        assert package.sha256

        # 4. 验证证据包摘要内容
        summary = json.loads(package.summary_path.read_text(encoding="utf-8"))
        assert summary["feature_id"] == "F-SYS-12"
        assert summary["ac_id"] == "AC-SYS-10"
        assert "evidence_count" in summary
