"""清洗规则领域模型与配置加载测试（F-EQ-03）。"""

from __future__ import annotations

from pathlib import Path

import pytest

from nom.adapters.cleaning_rules_loader import (
    CleaningRulesConfigError,
    load_cleaning_rules,
)
from nom.domain.cleaning_rules import (
    CleaningRules,
    NormalizationMethod,
    NormalizationRule,
    OutlierDetectionMethod,
    OutlierDetectionRule,
    validate_cleaning_rules,
)

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# NormalizationRule
# ---------------------------------------------------------------------------


class TestNormalizationRule:
    def test_min_max_valid(self) -> None:
        rule = NormalizationRule(
            metric="vibration_rms",
            method=NormalizationMethod.MIN_MAX,
            range_min=0.0,
            range_max=10.0,
        )
        assert rule.metric == "vibration_rms"
        assert rule.method == NormalizationMethod.MIN_MAX

    def test_min_max_invalid_range(self) -> None:
        with pytest.raises(ValueError, match="range_min"):
            NormalizationRule(
                metric="vibration_rms",
                method=NormalizationMethod.MIN_MAX,
                range_min=10.0,
                range_max=0.0,
            )

    def test_zscore_valid(self) -> None:
        rule = NormalizationRule(
            metric="temperature",
            method=NormalizationMethod.ZSCORE,
            window_size=100,
        )
        assert rule.window_size == 100

    def test_zscore_invalid_window(self) -> None:
        with pytest.raises(ValueError, match="window_size"):
            NormalizationRule(
                metric="temperature",
                method=NormalizationMethod.ZSCORE,
                window_size=5,
            )

    def test_robust_valid(self) -> None:
        rule = NormalizationRule(
            metric="pressure",
            method=NormalizationMethod.ROBUST,
            window_size=100,
            iqr_multiplier=1.5,
        )
        assert rule.iqr_multiplier == 1.5

    def test_none_method(self) -> None:
        rule = NormalizationRule(
            metric="flow",
            method=NormalizationMethod.NONE,
        )
        assert rule.method == NormalizationMethod.NONE


# ---------------------------------------------------------------------------
# OutlierDetectionRule
# ---------------------------------------------------------------------------


class TestOutlierDetectionRule:
    def test_iqr_valid(self) -> None:
        rule = OutlierDetectionRule(
            metric="vibration_rms",
            method=OutlierDetectionMethod.IQR,
            multiplier=1.5,
        )
        assert rule.multiplier == 1.5

    def test_iqr_invalid_multiplier(self) -> None:
        with pytest.raises(ValueError, match="multiplier"):
            OutlierDetectionRule(
                metric="vibration_rms",
                method=OutlierDetectionMethod.IQR,
                multiplier=0.0,
            )

    def test_zscore_valid(self) -> None:
        rule = OutlierDetectionRule(
            metric="temperature",
            method=OutlierDetectionMethod.ZSCORE,
            threshold=3.0,
        )
        assert rule.threshold == 3.0

    def test_modified_zscore_valid(self) -> None:
        rule = OutlierDetectionRule(
            metric="pressure",
            method=OutlierDetectionMethod.MODIFIED_ZSCORE,
            threshold=3.5,
            window_size=100,
        )
        assert rule.window_size == 100

    def test_none_method(self) -> None:
        rule = OutlierDetectionRule(
            metric="noise",
            method=OutlierDetectionMethod.NONE,
        )
        assert rule.method == OutlierDetectionMethod.NONE


# ---------------------------------------------------------------------------
# CleaningRules
# ---------------------------------------------------------------------------


class TestCleaningRules:
    def _make_rules(self, **overrides) -> CleaningRules:
        defaults = {
            "version": "1.0.0",
            "normalization": (
                NormalizationRule(
                    metric="vibration_rms",
                    method=NormalizationMethod.MIN_MAX,
                    range_min=0.0,
                    range_max=10.0,
                ),
            ),
            "outlier_detection": (
                OutlierDetectionRule(
                    metric="vibration_rms",
                    method=OutlierDetectionMethod.IQR,
                    multiplier=1.5,
                ),
            ),
        }
        defaults.update(overrides)
        return CleaningRules(**defaults)

    def test_valid(self) -> None:
        rules = self._make_rules()
        assert rules.version == "1.0.0"
        assert len(rules.normalization) == 1
        assert len(rules.outlier_detection) == 1

    def test_normalization_for(self) -> None:
        rules = self._make_rules()
        rule = rules.normalization_for("vibration_rms")
        assert rule is not None
        assert rule.metric == "vibration_rms"

    def test_normalization_for_missing(self) -> None:
        rules = self._make_rules()
        assert rules.normalization_for("missing") is None

    def test_outlier_detection_for(self) -> None:
        rules = self._make_rules()
        rule = rules.outlier_detection_for("vibration_rms")
        assert rule is not None
        assert rule.metric == "vibration_rms"

    def test_duplicate_normalization_metric(self) -> None:
        with pytest.raises(ValueError, match="重复 metric"):
            self._make_rules(
                normalization=(
                    NormalizationRule(
                        metric="vibration_rms",
                        method=NormalizationMethod.MIN_MAX,
                        range_min=0.0,
                        range_max=10.0,
                    ),
                    NormalizationRule(
                        metric="vibration_rms",
                        method=NormalizationMethod.NONE,
                    ),
                ),
            )

    def test_duplicate_outlier_metric(self) -> None:
        with pytest.raises(ValueError, match="重复 metric"):
            self._make_rules(
                outlier_detection=(
                    OutlierDetectionRule(
                        metric="vibration_rms",
                        method=OutlierDetectionMethod.IQR,
                        multiplier=1.5,
                    ),
                    OutlierDetectionRule(
                        metric="vibration_rms",
                        method=OutlierDetectionMethod.NONE,
                    ),
                ),
            )

    def test_empty_version(self) -> None:
        with pytest.raises(ValueError, match="版本号"):
            self._make_rules(version="")


# ---------------------------------------------------------------------------
# validate_cleaning_rules
# ---------------------------------------------------------------------------


class TestValidateCleaningRules:
    def test_valid(self) -> None:
        rules = CleaningRules(
            version="1.0.0",
            normalization=(
                NormalizationRule(
                    metric="vibration_rms",
                    method=NormalizationMethod.MIN_MAX,
                    range_min=0.0,
                    range_max=10.0,
                ),
            ),
            outlier_detection=(
                OutlierDetectionRule(
                    metric="vibration_rms",
                    method=OutlierDetectionMethod.IQR,
                    multiplier=1.5,
                ),
            ),
        )
        assert validate_cleaning_rules(rules) == ()

    def test_invalid_min_max_range(self) -> None:
        with pytest.raises(ValueError, match="range_min"):
            CleaningRules(
                version="1.0.0",
                normalization=(
                    NormalizationRule(
                        metric="vibration_rms",
                        method=NormalizationMethod.MIN_MAX,
                        range_min=10.0,
                        range_max=0.0,
                    ),
                ),
                outlier_detection=(),
            )


# ---------------------------------------------------------------------------
# load_cleaning_rules
# ---------------------------------------------------------------------------


class TestLoadCleaningRules:
    def test_load_real_config(self) -> None:
        path = Path(__file__).resolve().parents[2] / "config" / "rules" / "cleaning.yaml"
        rules = load_cleaning_rules(path)
        assert rules.version == "1.0.0"
        assert len(rules.normalization) >= 1
        assert len(rules.outlier_detection) >= 1

    def test_load_missing_file(self, tmp_path: Path) -> None:
        with pytest.raises(CleaningRulesConfigError, match="不存在"):
            load_cleaning_rules(tmp_path / "missing.yaml")

    def test_load_unknown_key(self, tmp_path: Path) -> None:
        path = tmp_path / "bad.yaml"
        path.write_text(
            "cleaning:\n  version: '1.0.0'\n  unexpected: true\n",
            encoding="utf-8",
        )
        with pytest.raises(CleaningRulesConfigError, match="未知键"):
            load_cleaning_rules(path)

    def test_load_unknown_method(self, tmp_path: Path) -> None:
        path = tmp_path / "bad.yaml"
        path.write_text(
            "cleaning:\n"
            "  version: '1.0.0'\n"
            "  normalization:\n"
            "    - metric: x\n"
            "      method: invalid\n",
            encoding="utf-8",
        )
        with pytest.raises(CleaningRulesConfigError, match="非法"):
            load_cleaning_rules(path)
