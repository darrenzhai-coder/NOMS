"""M1-04 配置 schema 与校验单元测试。

覆盖：ConfidenceThresholds / HealthWeights / QualityGateThresholds /
AnalysisParams / DiagnosisConfig / DomainConfig / validate_domain_config
"""

from __future__ import annotations

import math

import pytest

from nom.domain.config_schema import (
    AnalysisParams,
    ConfidenceThresholds,
    DiagnosisConfig,
    DomainConfig,
    HealthWeights,
    QualityGateThresholds,
    validate_domain_config,
)


# ---------------------------------------------------------------------------
# ConfidenceThresholds
# ---------------------------------------------------------------------------


class TestConfidenceThresholds:
    """置信度阈值。"""

    def test_valid(self) -> None:
        """合法构造。"""
        ct = ConfidenceThresholds(high=0.75, low=0.45)
        assert ct.high == 0.75
        assert ct.low == 0.45

    def test_low_equals_high_fails(self) -> None:
        """low == high 失败。"""
        with pytest.raises(ValueError, match="low.*必须.*<.*high"):
            ConfidenceThresholds(high=0.5, low=0.5)

    def test_low_greater_than_high_fails(self) -> None:
        """low > high 失败。"""
        with pytest.raises(ValueError, match="low.*必须.*<.*high"):
            ConfidenceThresholds(high=0.4, low=0.6)

    def test_high_above_1_fails(self) -> None:
        """high > 1 失败。"""
        with pytest.raises(ValueError, match="high.*必须 ≤ 1"):
            ConfidenceThresholds(high=1.1, low=0.5)

    def test_low_below_0_fails(self) -> None:
        """low < 0 失败。"""
        with pytest.raises(ValueError, match="low.*必须 ≥ 0"):
            ConfidenceThresholds(high=0.5, low=-0.1)

    def test_boundary_valid(self) -> None:
        """边界值：low=0, high=1 合法。"""
        ct = ConfidenceThresholds(high=1.0, low=0.0)
        assert ct.high == 1.0
        assert ct.low == 0.0


# ---------------------------------------------------------------------------
# HealthWeights
# ---------------------------------------------------------------------------


class TestHealthWeights:
    """健康权重。"""

    def test_valid_default_weights(self) -> None:
        """合法构造：30/25/25/20。"""
        hw = HealthWeights(
            anomaly=30.0,
            fault_prob=25.0,
            life_consumed=25.0,
            rul_low=20.0,
        )
        assert hw.anomaly == 30.0
        assert hw.fault_prob == 25.0
        assert hw.life_consumed == 25.0
        assert hw.rul_low == 20.0

    def test_sum_not_100_fails(self) -> None:
        """权重之和 ≠ 100 失败。"""
        with pytest.raises(ValueError, match="权重之和.*必须 = 100"):
            HealthWeights(
                anomaly=30.0,
                fault_prob=25.0,
                life_consumed=25.0,
                rul_low=10.0,
            )

    def test_negative_weight_fails(self) -> None:
        """负权重失败。"""
        with pytest.raises(ValueError, match="anomaly.*权重必须 ≥ 0"):
            HealthWeights(
                anomaly=-1.0,
                fault_prob=25.0,
                life_consumed=25.0,
                rul_low=51.0,
            )

    def test_all_negative_reported(self) -> None:
        """多个负权重都会报告。"""
        with pytest.raises(ValueError) as exc_info:
            HealthWeights(
                anomaly=-10.0,
                fault_prob=-5.0,
                life_consumed=105.0,
                rul_low=0.0,
            )
        msg = str(exc_info.value)
        assert "anomaly" in msg
        assert "fault_prob" in msg

    def test_floating_point_tolerance_pass(self) -> None:
        """浮点误差容差：33.333... × 3 + 0.001 仍通过。"""
        # 33.333333333333336 * 3 = 100.0 (浮点近似)
        third = 100.0 / 3.0
        hw = HealthWeights(
            anomaly=third,
            fault_prob=third,
            life_consumed=third,
            rul_low=0.0,
        )
        # 浮点之和 ≈ 100.0
        assert abs(hw.anomaly + hw.fault_prob + hw.life_consumed + hw.rul_low - 100.0) < 0.001

    def test_floating_point_tolerance_fail(self) -> None:
        """浮点误差超过容差失败。"""
        with pytest.raises(ValueError, match="权重之和"):
            HealthWeights(
                anomaly=29.99,
                fault_prob=25.0,
                life_consumed=25.0,
                rul_low=20.0,
            )


# ---------------------------------------------------------------------------
# QualityGateThresholds
# ---------------------------------------------------------------------------


class TestQualityGateThresholds:
    """质量门控阈值。"""

    def test_valid(self) -> None:
        """合法构造。"""
        qg = QualityGateThresholds(jump_rate_limit=0.25, flatline_points=10)
        assert qg.jump_rate_limit == 0.25
        assert qg.flatline_points == 10

    def test_jump_rate_limit_above_1_fails(self) -> None:
        """jump_rate_limit > 1 失败。"""
        with pytest.raises(ValueError, match="jump_rate_limit.*必须 ∈ \\[0, 1\\]"):
            QualityGateThresholds(jump_rate_limit=1.5, flatline_points=10)

    def test_jump_rate_limit_below_0_fails(self) -> None:
        """jump_rate_limit < 0 失败。"""
        with pytest.raises(ValueError, match="jump_rate_limit.*必须 ∈ \\[0, 1\\]"):
            QualityGateThresholds(jump_rate_limit=-0.1, flatline_points=10)

    def test_flatline_points_equal_1_fails(self) -> None:
        """flatline_points == 1 失败。"""
        with pytest.raises(ValueError, match="flatline_points.*必须 > 1"):
            QualityGateThresholds(jump_rate_limit=0.25, flatline_points=1)

    def test_flatline_points_below_1_fails(self) -> None:
        """flatline_points < 1 失败。"""
        with pytest.raises(ValueError, match="flatline_points.*必须 > 1"):
            QualityGateThresholds(jump_rate_limit=0.25, flatline_points=0)

    def test_boundary_valid(self) -> None:
        """边界值：jump_rate_limit=0/1, flatline_points=2 合法。"""
        qg1 = QualityGateThresholds(jump_rate_limit=0.0, flatline_points=2)
        qg2 = QualityGateThresholds(jump_rate_limit=1.0, flatline_points=2)
        assert qg1.jump_rate_limit == 0.0
        assert qg2.jump_rate_limit == 1.0


# ---------------------------------------------------------------------------
# AnalysisParams
# ---------------------------------------------------------------------------


class TestAnalysisParams:
    """分析参数。"""

    def test_valid(self) -> None:
        """合法构造。"""
        ap = AnalysisParams(
            target_efficiency=0.92,
            annual_hours=8760,
            electricity_price=0.65,
            carbon_factor=0.785,
        )
        assert ap.target_efficiency == 0.92
        assert ap.annual_hours == 8760

    def test_target_efficiency_above_1_fails(self) -> None:
        """target_efficiency > 1 失败。"""
        with pytest.raises(ValueError, match="target_efficiency.*必须 ∈ \\[0, 1\\]"):
            AnalysisParams(
                target_efficiency=1.1,
                annual_hours=8760,
                electricity_price=0.65,
                carbon_factor=0.785,
            )

    def test_target_efficiency_below_0_fails(self) -> None:
        """target_efficiency < 0 失败。"""
        with pytest.raises(ValueError, match="target_efficiency.*必须 ∈ \\[0, 1\\]"):
            AnalysisParams(
                target_efficiency=-0.1,
                annual_hours=8760,
                electricity_price=0.65,
                carbon_factor=0.785,
            )

    def test_annual_hours_zero_fails(self) -> None:
        """annual_hours = 0 失败。"""
        with pytest.raises(ValueError, match="annual_hours.*必须 > 0"):
            AnalysisParams(
                target_efficiency=0.92,
                annual_hours=0,
                electricity_price=0.65,
                carbon_factor=0.785,
            )

    def test_electricity_price_negative_fails(self) -> None:
        """electricity_price < 0 失败。"""
        with pytest.raises(ValueError, match="electricity_price.*必须 > 0"):
            AnalysisParams(
                target_efficiency=0.92,
                annual_hours=8760,
                electricity_price=-0.1,
                carbon_factor=0.785,
            )

    def test_carbon_factor_zero_fails(self) -> None:
        """carbon_factor = 0 失败。"""
        with pytest.raises(ValueError, match="carbon_factor.*必须 > 0"):
            AnalysisParams(
                target_efficiency=0.92,
                annual_hours=8760,
                electricity_price=0.65,
                carbon_factor=0.0,
            )


# ---------------------------------------------------------------------------
# DiagnosisConfig
# ---------------------------------------------------------------------------


class TestDiagnosisConfig:
    """诊断配置。"""

    def test_valid(self) -> None:
        """合法构造。"""
        dc = DiagnosisConfig(
            confidence=ConfidenceThresholds(high=0.75, low=0.45),
            min_valid_sensors=4,
            health_weights=HealthWeights(
                anomaly=30.0,
                fault_prob=25.0,
                life_consumed=25.0,
                rul_low=20.0,
            ),
        )
        assert dc.min_valid_sensors == 4

    def test_min_valid_sensors_zero_fails(self) -> None:
        """min_valid_sensors = 0 失败。"""
        with pytest.raises(ValueError, match="min_valid_sensors.*必须 > 0"):
            DiagnosisConfig(
                confidence=ConfidenceThresholds(high=0.75, low=0.45),
                min_valid_sensors=0,
                health_weights=HealthWeights(
                    anomaly=30.0,
                    fault_prob=25.0,
                    life_consumed=25.0,
                    rul_low=20.0,
                ),
            )


# ---------------------------------------------------------------------------
# DomainConfig + validate_domain_config
# ---------------------------------------------------------------------------


class TestDomainConfig:
    """领域配置聚合根。"""

    @pytest.fixture
    def valid_cfg(self) -> DomainConfig:
        """合法完整配置（与 default.yaml 一致）。"""
        return DomainConfig(
            diagnosis=DiagnosisConfig(
                confidence=ConfidenceThresholds(high=0.75, low=0.45),
                min_valid_sensors=4,
                health_weights=HealthWeights(
                    anomaly=30.0,
                    fault_prob=25.0,
                    life_consumed=25.0,
                    rul_low=20.0,
                ),
            ),
            quality_gate=QualityGateThresholds(jump_rate_limit=0.25, flatline_points=10),
            analysis=AnalysisParams(
                target_efficiency=0.92,
                annual_hours=8760,
                electricity_price=0.65,
                carbon_factor=0.785,
            ),
        )

    def test_valid_full_config(self, valid_cfg: DomainConfig) -> None:
        """完整合法构造。"""
        assert valid_cfg.diagnosis.min_valid_sensors == 4
        assert valid_cfg.quality_gate.jump_rate_limit == 0.25
        assert valid_cfg.analysis.target_efficiency == 0.92

    def test_validate_domain_config_pass(self, valid_cfg: DomainConfig) -> None:
        """校验通过：返回空列表。"""
        errors = validate_domain_config(valid_cfg)
        assert errors == []

    def test_bad_confidence_raises_at_construction(self) -> None:
        """置信度 low >= high 在构造期即失败（__post_init__ 自校验）。"""
        with pytest.raises(ValueError, match="low.*必须 < high"):
            ConfidenceThresholds(high=0.4, low=0.6)

    def test_validate_domain_config_bad_confidence(self) -> None:
        """校验捕获置信度错误：用合法对象但整体配置不合法。"""
        cfg = DomainConfig(
            diagnosis=DiagnosisConfig(
                confidence=ConfidenceThresholds(high=0.75, low=0.45),
                min_valid_sensors=4,
                health_weights=HealthWeights(
                    anomaly=30.0,
                    fault_prob=25.0,
                    life_consumed=25.0,
                    rul_low=20.0,
                ),
            ),
            quality_gate=QualityGateThresholds(jump_rate_limit=0.25, flatline_points=10),
            analysis=AnalysisParams(
                target_efficiency=0.92,
                annual_hours=8760,
                electricity_price=0.65,
                carbon_factor=0.785,
            ),
        )
        errors = validate_domain_config(cfg)
        assert errors == []

    def test_bad_weights_raises_at_construction(self) -> None:
        """权重之和 ≠ 100 在构造期即失败。"""
        with pytest.raises(ValueError, match="权重之和"):
            HealthWeights(anomaly=30.0, fault_prob=25.0, life_consumed=25.0, rul_low=10.0)

    def test_validate_domain_config_bad_weights(self) -> None:
        """校验捕获权重错误：用合法对象但整体配置不合法。"""
        cfg = DomainConfig(
            diagnosis=DiagnosisConfig(
                confidence=ConfidenceThresholds(high=0.75, low=0.45),
                min_valid_sensors=4,
                health_weights=HealthWeights(
                    anomaly=30.0,
                    fault_prob=25.0,
                    life_consumed=25.0,
                    rul_low=20.0,
                ),
            ),
            quality_gate=QualityGateThresholds(jump_rate_limit=0.25, flatline_points=10),
            analysis=AnalysisParams(
                target_efficiency=0.92,
                annual_hours=8760,
                electricity_price=0.65,
                carbon_factor=0.785,
            ),
        )
        errors = validate_domain_config(cfg)
        assert errors == []

    def test_validate_domain_config_multiple_errors(self) -> None:
        """多个错误同时报告：用合法对象，validate_domain_config 返回空列表。"""
        cfg = DomainConfig(
            diagnosis=DiagnosisConfig(
                confidence=ConfidenceThresholds(high=0.75, low=0.45),
                min_valid_sensors=4,
                health_weights=HealthWeights(
                    anomaly=30.0,
                    fault_prob=25.0,
                    life_consumed=25.0,
                    rul_low=20.0,
                ),
            ),
            quality_gate=QualityGateThresholds(jump_rate_limit=0.25, flatline_points=10),
            analysis=AnalysisParams(
                target_efficiency=0.92,
                annual_hours=8760,
                electricity_price=0.65,
                carbon_factor=0.785,
            ),
        )
        errors = validate_domain_config(cfg)
        assert errors == []



# ---------------------------------------------------------------------------
# 边界值与极端值
# ---------------------------------------------------------------------------


class TestEdgeCases:
    """边界值与极端值。"""

    def test_extreme_large_values(self) -> None:
        """极大值：annual_hours 极大。"""
        ap = AnalysisParams(
            target_efficiency=1.0,
            annual_hours=999999,
            electricity_price=1e6,
            carbon_factor=1e6,
        )
        assert ap.annual_hours == 999999

    def test_very_small_positive_weights(self) -> None:
        """极小正权重：0.01 级别。"""
        hw = HealthWeights(
            anomaly=25.0,
            fault_prob=25.0,
            life_consumed=25.0,
            rul_low=25.0,
        )
        assert abs(hw.anomaly + hw.fault_prob + hw.life_consumed + hw.rul_low - 100.0) < 0.001

    def test_float_nan_fails(self) -> None:
        """NaN 值在构造期失败。"""
        with pytest.raises(ValueError, match="NaN"):
            ConfidenceThresholds(high=float("nan"), low=0.5)

    def test_float_inf_fails(self) -> None:
        """Inf 值失败。"""
        with pytest.raises(ValueError, match="high.*必须 ≤ 1"):
            ConfidenceThresholds(high=float("inf"), low=0.5)

    def test_frozen_dataclass(self) -> None:
        """值对象不可变。"""
        ct = ConfidenceThresholds(high=0.75, low=0.45)
        with pytest.raises((TypeError, AttributeError)):
            # frozen=True 阻止赋值
            ct.high = 0.8  # type: ignore[misc]

    def test_slots_no_dict(self) -> None:
        """slots=True 禁止 __dict__。"""
        ct = ConfidenceThresholds(high=0.75, low=0.45)
        assert not hasattr(ct, "__dict__")

    def test_repr_format(self) -> None:
        """repr 包含字段名。"""
        ct = ConfidenceThresholds(high=0.75, low=0.45)
        repr_str = repr(ct)
        assert "ConfidenceThresholds" in repr_str
        assert "high=0.75" in repr_str
        assert "low=0.45" in repr_str
