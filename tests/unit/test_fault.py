"""故障分类法 v1 骨架的单元测试（C-DOM-02/09、TBD-06）。

覆盖：FaultMode 构造/匹配、FaultModeCatalog 查询、validate_catalog、
merge_placeholder_catalog、占位目录完整性。
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from nom.domain.fault import FaultMode, FaultModeCatalog, Severity
from nom.domain.fault_loader import validate_catalog
from nom.domain.fault_loader import merge_placeholder_catalog, validate_catalog

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# 固定桩
# ---------------------------------------------------------------------------

_NOW = datetime(2026, 11, 6, 12, 0, 0, tzinfo=timezone.utc)


def _make_mode(
    code: str = "PUMP_BEARING_WEAR",
    name_zh: str = "泵轴承磨损",
    **overrides,
) -> FaultMode:
    defaults = {
        "applicable_categories": frozenset({"pump"}),
        "symptoms": ("振动升高", "温度升高", "异响"),
        "causes": ("润滑不良", "异物进入"),
        "actions": ("检查润滑", "振动频谱分析", "必要时更换"),
        "severity": Severity.MAJOR,
        "kb_refs": ("kb://pump/001",),
        "fmea_ref": "FMEA-PUMP-007",
    }
    defaults.update(overrides)
    return FaultMode(code=code, name_zh=name_zh, **defaults)


def _make_catalog(*modes: FaultMode, version: str = "1.0.0") -> FaultModeCatalog:
    return FaultModeCatalog(version=version, generated_at=_NOW, modes=modes)


# ---------------------------------------------------------------------------
# FaultMode
# ---------------------------------------------------------------------------

class TestFaultMode:
    def test_construction(self) -> None:
        m = _make_mode()
        assert m.code == "PUMP_BEARING_WEAR"
        assert m.name_zh == "泵轴承磨损"
        assert m.severity == Severity.MAJOR
        assert "pump" in m.applicable_categories

    def test_matches_symptom_substring(self) -> None:
        m = _make_mode()
        assert m.matches_symptom("振动")
        assert m.matches_symptom("振")
        assert m.matches_symptom("异响")
        assert not m.matches_symptom("泄漏")

    def test_matches_symptom_case_insensitive(self) -> None:
        m = _make_mode(symptoms=("VibrationHigh",))
        assert m.matches_symptom("vibration")
        assert m.matches_symptom("VIBRATION")

    def test_matches_category(self) -> None:
        m = _make_mode(applicable_categories=frozenset({"pump", "motor"}))
        assert m.matches_category("pump")
        assert m.matches_category("motor")
        assert not m.matches_category("valve")

    def test_empty_code_raises(self) -> None:
        with pytest.raises(ValueError, match=r"code"):
            _make_mode(code="")

    def test_non_ascii_code_via_validate(self) -> None:
        cat = _make_catalog(_make_mode(code="中文"))
        problems = validate_catalog(cat)
        assert any("ASCII" in p or "code" in p for p in problems)

    def test_empty_name_zh_raises(self) -> None:
        with pytest.raises(ValueError, match=r"name_zh"):
            _make_mode(name_zh="")

    def test_empty_categories_via_validate(self) -> None:
        cat = _make_catalog(_make_mode(applicable_categories=frozenset()))
        problems = validate_catalog(cat)
        assert any("applicable_categories" in p for p in problems)

    def test_empty_symptoms_via_validate(self) -> None:
        cat = _make_catalog(_make_mode(symptoms=()))
        problems = validate_catalog(cat)
        assert any("symptoms" in p for p in problems)

    def test_empty_actions_via_validate(self) -> None:
        cat = _make_catalog(_make_mode(actions=()))
        problems = validate_catalog(cat)
        assert any("actions" in p for p in problems)

    def test_frozen(self) -> None:
        m = _make_mode()
        with pytest.raises((AttributeError, TypeError)):
            m.code = "X"


class TestSeverity:
    def test_values(self) -> None:
        assert set(Severity) == {
            Severity.CRITICAL,
            Severity.MAJOR,
            Severity.MINOR,
            Severity.INFO,
        }

    def test_str_enum(self) -> None:
        assert Severity.CRITICAL == "critical"


# ---------------------------------------------------------------------------
# FaultModeCatalog
# ---------------------------------------------------------------------------

class TestFaultModeCatalog:
    def test_get_exists(self) -> None:
        m = _make_mode()
        cat = _make_catalog(m)
        assert cat.get("PUMP_BEARING_WEAR") is m

    def test_get_missing(self) -> None:
        cat = _make_catalog(_make_mode())
        assert cat.get("NOT_EXIST") is None

    def test_filter_by_category(self) -> None:
        cat = _make_catalog(
            _make_mode(code="M1", applicable_categories=frozenset({"pump"})),
            _make_mode(code="M2", applicable_categories=frozenset({"valve"})),
            _make_mode(code="M3", applicable_categories=frozenset({"pump", "motor"})),
        )
        pumps = cat.filter_by_category("pump")
        assert len(pumps) == 2
        assert {m.code for m in pumps} == {"M1", "M3"}

    def test_all_codes(self) -> None:
        cat = _make_catalog(_make_mode(code="A"), _make_mode(code="B"))
        assert set(cat.all_codes()) == {"A", "B"}

    def test_size(self) -> None:
        cat = _make_catalog(_make_mode(code="A"), _make_mode(code="B"))
        assert cat.size() == 2

    def test_empty_catalog(self) -> None:
        cat = FaultModeCatalog.empty()
        assert cat.size() == 0
        assert cat.version == "0.0.0-placeholder"
        assert cat.get("ANY") is None

    def test_duplicate_code_detected_by_validate(self) -> None:
        cat = _make_catalog(_make_mode(code="X"), _make_mode(code="X"))
        problems = validate_catalog(cat)
        assert any("重复" in p or "duplicate" in p.lower() for p in problems)


# ---------------------------------------------------------------------------
# validate_catalog
# ---------------------------------------------------------------------------

class TestValidateCatalog:
    def test_valid_passes(self) -> None:
        cat = _make_catalog(_make_mode())
        assert validate_catalog(cat) == []

    def test_duplicate_code_fails(self) -> None:
        cat = _make_catalog(
            _make_mode(code="A"),
            _make_mode(code="A", name_zh="另一个"),
        )
        problems = validate_catalog(cat)
        assert any("重复" in p or "duplicate" in p.lower() for p in problems)

    def test_empty_symptoms_fails(self) -> None:
        m = _make_mode(symptoms=())
        cat = _make_catalog(m)
        problems = validate_catalog(cat)
        assert any("symptoms" in p for p in problems)

    def test_non_ascii_code_fails(self) -> None:
        m = _make_mode(code="中文")
        cat = _make_catalog(m)
        problems = validate_catalog(cat)
        assert any("ASCII" in p or "code" in p for p in problems)

    def test_placeholder_skips_business_check(self) -> None:
        m = _make_mode(
            code="_HOLD_001",
            symptoms=(),
            applicable_categories=frozenset(),
            actions=(),
        )
        cat = _make_catalog(m)
        assert validate_catalog(cat) == []


# ---------------------------------------------------------------------------
# merge_placeholder_catalog
# ---------------------------------------------------------------------------

class TestMergePlaceholderCatalog:
    def test_placeholder_appended(self) -> None:
        base = _make_catalog(_make_mode(code="REAL"))
        ph = _make_catalog(_make_mode(code="_HOLD_1"))
        merged = merge_placeholder_catalog(base, ph)
        codes = [m.code for m in merged.modes]
        assert codes.index("REAL") < codes.index("_HOLD_1")

    def test_duplicate_keeps_base(self) -> None:
        base = _make_catalog(_make_mode(code="X", name_zh="基础"))
        ph = _make_catalog(_make_mode(code="X", name_zh="占位"))
        merged = merge_placeholder_catalog(base, ph)
        assert merged.get("X").name_zh == "基础"
        assert merged.size() == 1

    def test_non_placeholder_from_placeholder_catalog_added(self) -> None:
        base = _make_catalog(_make_mode(code="REAL"))
        ph = _make_catalog(_make_mode(code="EXTRA"))
        merged = merge_placeholder_catalog(base, ph)
        assert merged.get("EXTRA") is not None


# ---------------------------------------------------------------------------
# 占位目录完整性（TBD-06 未签署前的骨架数据）
# ---------------------------------------------------------------------------

class TestPlaceholderCatalogIntegrity:
    """占位目录至少 3 个示例故障模式，覆盖 PUMP/VALVE/MOTOR。"""

    @pytest.fixture
    def placeholder_catalog(self) -> FaultModeCatalog:
        return _make_catalog(
            _make_mode(
                code="_HOLD_PUMP_001",
                name_zh="泵轴承磨损（占位）",
                applicable_categories=frozenset({"pump"}),
                symptoms=("振动升高", "温度升高"),
                causes=("润滑不良",),
                actions=("检查润滑",),
                severity=Severity.MAJOR,
            ),
            _make_mode(
                code="_HOLD_VALVE_001",
                name_zh="阀门内漏（占位）",
                applicable_categories=frozenset({"valve"}),
                symptoms=("下游温度异常", "流量异常"),
                causes=("密封面损伤",),
                actions=("检查密封",),
                severity=Severity.MAJOR,
            ),
            _make_mode(
                code="_HOLD_MOTOR_001",
                name_zh="电机绝缘老化（占位）",
                applicable_categories=frozenset({"motor"}),
                symptoms=("绝缘电阻下降", "温度升高"),
                causes=("长期过载", "受潮"),
                actions=("测量绝缘电阻",),
                severity=Severity.CRITICAL,
            ),
        )

    def test_at_least_3_modes(self, placeholder_catalog: FaultModeCatalog) -> None:
        assert placeholder_catalog.size() >= 3

    def test_all_codes_unique(self, placeholder_catalog: FaultModeCatalog) -> None:
        codes = placeholder_catalog.all_codes()
        assert len(codes) == len(set(codes))

    def test_covers_pump_valve_motor(
        self, placeholder_catalog: FaultModeCatalog
    ) -> None:
        cats: set[str] = set()
        for m in placeholder_catalog.modes:
            cats |= m.applicable_categories
        assert "pump" in cats
        assert "valve" in cats
        assert "motor" in cats

    def test_placeholder_prefix(self, placeholder_catalog: FaultModeCatalog) -> None:
        for m in placeholder_catalog.modes:
            assert m.code.startswith("_HOLD_")

    def test_placeholder_validates_clean(self, placeholder_catalog: FaultModeCatalog) -> None:
        assert validate_catalog(placeholder_catalog) == []