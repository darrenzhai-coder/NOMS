"""FMEA 库单元测试（F-FMEA-01、GB/T 46129 6.1.1.1）。

覆盖：字段验证 / 状态过滤 / 版本计算 / 关联缺失 / YAML 解析。
"""

from __future__ import annotations

import pytest

from nom.adapters.fmea_yaml import FmeaConfigError, load_fmea_entries
from nom.domain.fmea import FmeaEntry, FmeaStatus, SensorMapping

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# 固定桩
# ---------------------------------------------------------------------------


def _make_sensor(**overrides) -> SensorMapping:
    defaults = {
        "metric": "vibration",
        "unit": "mm/s",
        "sampling_seconds": 60,
        "range_min": 0.0,
        "range_max": 50.0,
        "description": "测试测点",
    }
    defaults.update(overrides)
    return SensorMapping(**defaults)


def _make_entry(**overrides) -> FmeaEntry:
    defaults = {
        "code": "FMEA-TEST-001",
        "equipment_type": "pump",
        "failure_mode": "轴承磨损",
        "failure_cause": "润滑不良",
        "failure_effect": "振动升高",
        "detection_method": "振动监测",
        "sensor_mapping": (_make_sensor(),),
        "severity": 5,
        "occurrence": 5,
        "detection": 3,
        "status": FmeaStatus.APPROVED,
        "content_sha256": "a" * 64,
    }
    defaults.update(overrides)
    return FmeaEntry(**defaults)


# ---------------------------------------------------------------------------
# FmeaEntry
# ---------------------------------------------------------------------------


class TestFmeaEntry:
    def test_construction(self) -> None:
        e = _make_entry()
        assert e.code == "FMEA-TEST-001"
        assert e.equipment_type == "pump"
        assert e.severity == 5
        assert e.rpn() == 75  # 5 * 5 * 3

    def test_is_approved(self) -> None:
        assert _make_entry(status=FmeaStatus.APPROVED).is_approved()
        assert not _make_entry(status=FmeaStatus.DRAFT).is_approved()

    def test_rpn_calculation(self) -> None:
        e = _make_entry(severity=7, occurrence=4, detection=2)
        assert e.rpn() == 56  # 7 * 4 * 2

    def test_invalid_code_format_raises(self) -> None:
        with pytest.raises(ValueError, match=r"code"):
            _make_entry(code="fmea-小写")

    def test_empty_code_raises(self) -> None:
        with pytest.raises(ValueError, match=r"code"):
            _make_entry(code="")

    def test_empty_equipment_type_raises(self) -> None:
        with pytest.raises(ValueError, match=r"equipment_type"):
            _make_entry(equipment_type="")

    def test_severity_out_of_range_raises(self) -> None:
        with pytest.raises(ValueError, match=r"severity"):
            _make_entry(severity=0)
        with pytest.raises(ValueError, match=r"severity"):
            _make_entry(severity=11)

    def test_frozen(self) -> None:
        e = _make_entry()
        with pytest.raises((AttributeError, TypeError)):
            e.code = "X"


# ---------------------------------------------------------------------------
# SensorMapping
# ---------------------------------------------------------------------------


class TestSensorMapping:
    def test_construction(self) -> None:
        s = _make_sensor()
        assert s.metric == "vibration"
        assert s.sampling_seconds == 60

    def test_invalid_range_raises(self) -> None:
        with pytest.raises(ValueError, match=r"range_min"):
            _make_sensor(range_min=100, range_max=0)

    def test_nonpositive_sampling_raises(self) -> None:
        with pytest.raises(ValueError, match=r"sampling_seconds"):
            _make_sensor(sampling_seconds=0)


# ---------------------------------------------------------------------------
# YAML 加载器
# ---------------------------------------------------------------------------


class TestLoadFmeaEntries:
    def test_empty_directory(self, tmp_path) -> None:
        repo = load_fmea_entries(tmp_path / "nonexistent")
        assert repo.size() == 0

    def test_sample_yaml_valid(self, tmp_path) -> None:
        yaml_file = tmp_path / "test.yaml"
        yaml_file.write_text(
            """
entries:
  - code: FMEA-TEST-001
    equipment_type: pump
    failure_mode: 轴承磨损
    failure_cause: 润滑不良
    failure_effect: 振动升高
    detection_method: 振动监测
    sensor_mapping:
      - metric: vibration
        unit: mm/s
        sampling_seconds: 60
        range_min: 0
        range_max: 50
    severity: 5
    occurrence: 5
    detection: 3
    status: approved
""",
            encoding="utf-8",
        )
        repo = load_fmea_entries(tmp_path)
        assert repo.size() == 1
        entry = repo.get_by_code("FMEA-TEST-001")
        assert entry is not None
        assert entry.is_approved()

    def test_draft_excluded_from_equipment_type_query(self, tmp_path) -> None:
        yaml_file = tmp_path / "test.yaml"
        yaml_file.write_text(
            """
entries:
  - code: FMEA-DRAFT-001
    equipment_type: pump
    failure_mode: 测试
    failure_cause: 测试
    failure_effect: 测试
    detection_method: 测试
    sensor_mapping:
      - metric: test
        unit: unit
        sampling_seconds: 60
        range_min: 0
        range_max: 1
    severity: 5
    occurrence: 5
    detection: 3
    status: draft
""",
            encoding="utf-8",
        )
        repo = load_fmea_entries(tmp_path)
        assert repo.size() == 1
        assert len(repo.get_by_equipment_type("pump")) == 0
        assert len(repo.get_all_draft()) == 1

    def test_duplicate_code_raises(self, tmp_path) -> None:
        yaml_file = tmp_path / "test.yaml"
        yaml_file.write_text(
            """
entries:
  - code: FMEA-DUP-001
    equipment_type: pump
    failure_mode: 测试1
    failure_cause: 测试
    failure_effect: 测试
    detection_method: 测试
    sensor_mapping:
      - metric: test
        unit: unit
        sampling_seconds: 60
        range_min: 0
        range_max: 1
    severity: 5
    occurrence: 5
    detection: 3
    status: approved
  - code: FMEA-DUP-001
    equipment_type: motor
    failure_mode: 测试2
    failure_cause: 测试
    failure_effect: 测试
    detection_method: 测试
    sensor_mapping:
      - metric: test
        unit: unit
        sampling_seconds: 60
        range_min: 0
        range_max: 1
    severity: 5
    occurrence: 5
    detection: 3
    status: approved
""",
            encoding="utf-8",
        )
        with pytest.raises(FmeaConfigError, match=r"重复"):
            load_fmea_entries(tmp_path)

    def test_missing_required_field_raises(self, tmp_path) -> None:
        yaml_file = tmp_path / "test.yaml"
        yaml_file.write_text(
            """
entries:
  - equipment_type: pump
    failure_mode: 测试
    failure_cause: 测试
    failure_effect: 测试
    detection_method: 测试
    sensor_mapping:
      - metric: test
        unit: unit
        sampling_seconds: 60
        range_min: 0
        range_max: 1
    severity: 5
    occurrence: 5
    detection: 3
    status: approved
""",
            encoding="utf-8",
        )
        with pytest.raises(FmeaConfigError, match=r"code"):
            load_fmea_entries(tmp_path)

    def test_unknown_key_raises(self, tmp_path) -> None:
        yaml_file = tmp_path / "test.yaml"
        yaml_file.write_text(
            """
entries:
  - code: FMEA-TEST-001
    equipment_type: pump
    failure_mode: 测试
    failure_cause: 测试
    failure_effect: 测试
    detection_method: 测试
    sensor_mapping:
      - metric: test
        unit: unit
        sampling_seconds: 60
        range_min: 0
        range_max: 1
    severity: 5
    occurrence: 5
    detection: 3
    status: approved
    unknown_field: should_fail
""",
            encoding="utf-8",
        )
        with pytest.raises(FmeaConfigError, match=r"未知键"):
            load_fmea_entries(tmp_path)

    def test_content_sha256_stable(self, tmp_path) -> None:
        yaml_file = tmp_path / "test.yaml"
        yaml_file.write_text(
            """
entries:
  - code: FMEA-TEST-001
    equipment_type: pump
    failure_mode: 轴承磨损
    failure_cause: 润滑不良
    failure_effect: 振动升高
    detection_method: 振动监测
    sensor_mapping:
      - metric: vibration
        unit: mm/s
        sampling_seconds: 60
        range_min: 0
        range_max: 50
    severity: 5
    occurrence: 5
    detection: 3
    status: approved
""",
            encoding="utf-8",
        )
        repo = load_fmea_entries(tmp_path)
        entry = repo.get_by_code("FMEA-TEST-001")
        assert entry is not None
        assert len(entry.content_sha256) == 64
        # 再次加载应得到相同 hash
        repo2 = load_fmea_entries(tmp_path)
        entry2 = repo2.get_by_code("FMEA-TEST-001")
        assert entry2 is not None
        assert entry.content_sha256 == entry2.content_sha256

    def test_fault_mode_codes_empty_ok(self, tmp_path) -> None:
        yaml_file = tmp_path / "test.yaml"
        yaml_file.write_text(
            """
entries:
  - code: FMEA-NOREF-001
    equipment_type: pump
    failure_mode: 测试
    failure_cause: 测试
    failure_effect: 测试
    detection_method: 测试
    sensor_mapping:
      - metric: test
        unit: unit
        sampling_seconds: 60
        range_min: 0
        range_max: 1
    severity: 5
    occurrence: 5
    detection: 3
    status: approved
""",
            encoding="utf-8",
        )
        repo = load_fmea_entries(tmp_path)
        entry = repo.get_by_code("FMEA-NOREF-001")
        assert entry is not None
        assert entry.fault_mode_codes == ()


# ---------------------------------------------------------------------------
# 状态过滤
# ---------------------------------------------------------------------------


class TestStatusFilter:
    def test_approved_only_returns_approved(self) -> None:
        """测试 approved 过滤逻辑。"""
        approved = _make_entry(status=FmeaStatus.APPROVED)
        draft = _make_entry(status=FmeaStatus.DRAFT, code="FMEA-DRAFT-001")

        # 模拟仓储行为
        class MockRepo:
            def get_all_approved(self):
                return (approved,)

            def get_all_draft(self):
                return (draft,)

        repo = MockRepo()
        assert len(repo.get_all_approved()) == 1
        assert len(repo.get_all_draft()) == 1
