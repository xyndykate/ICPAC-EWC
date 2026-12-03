import numpy as np
import pytest

from ml_risk import risk, verification
from ml_risk.postprocess import QuantileMapper
from pipelines.reference import STATIONS


def test_quantile_mapping_removes_multiplicative_bias():
    rng = np.random.default_rng(0)
    obs = rng.lognormal(5, 0.5, 2000)
    raw = obs * 1.3
    corrected = QuantileMapper.fit(raw, obs).apply(raw)
    assert abs(np.median(corrected) / np.median(obs) - 1) < 0.02


def test_quantile_mapping_scales_beyond_training_range():
    raw = np.linspace(100, 200, 500)
    mapper = QuantileMapper.fit(raw, raw / 2)
    assert mapper.apply(400.0) == pytest.approx(200.0)


def test_brier_and_skill():
    assert verification.brier_score([1, 0], [1, 0]) == 0
    assert verification.brier_skill_score([1, 0, 1, 0], [1, 0, 1, 0]) == 1


def test_contingency_pod_far_csi():
    m = verification.contingency([1, 1, 0, 0], [1, 0, 1, 0])
    assert (m["pod"], m["far"], m["csi"]) == (0.5, 0.5, 0.333)


def test_alert_rules_priority():
    assert risk.alert_level({"q2": 0.9, "q5": 0.1, "q20": 0.0}) == ("WATCH", 0.9)
    assert risk.alert_level({"q2": 1.0, "q5": 0.5, "q20": 0.0})[0] == "WARNING"
    assert risk.alert_level({"q2": 1.0, "q5": 1.0, "q20": 0.3})[0] == "EMERGENCY"
    assert risk.alert_level({"q2": 0.2, "q5": 0.0, "q20": 0.0}) == ("NONE", 0.2)


def test_impact_probability_increases_with_severity():
    st = STATIONS["ST-02"]
    low = risk.impact_probability(np.full(20, 10.0), st, 0.5)
    high = risk.impact_probability(np.full(20, 1000.0), st, 0.5)
    assert low < 0.05 < 0.5 < high


def test_release_gate_blocks_unskilled_model():
    with pytest.raises(verification.ReleaseGateError):
        verification.release_gate({"bss": -0.1, "rmse_raw": 10, "rmse_corrected": 5})
    with pytest.raises(verification.ReleaseGateError):
        verification.release_gate({"bss": 0.5, "rmse_raw": 5, "rmse_corrected": 10})
