"""Tests for health score calculation and risk classification."""
import pytest
from predictive_maintenance.triage.health_score_calculator import (
    calculate_health_score,
    classify_risk,
    estimate_time_to_failure,
)


class TestCalculateHealthScore:
    def test_perfect_health(self):
        score = calculate_health_score(anomaly_rate=0.0)
        assert score == 100.0

    def test_high_anomaly_rate(self):
        score = calculate_health_score(anomaly_rate=0.5)
        assert score < 70  # 100 - min(40, 0.5*200) = 60

    def test_emergency_events_reduce_score(self):
        base = calculate_health_score(anomaly_rate=0.0)
        with_emergency = calculate_health_score(anomaly_rate=0.0, emergency_count=3)
        assert with_emergency < base

    def test_vibration_trend_reduces_score(self):
        base = calculate_health_score(anomaly_rate=0.0)
        trending = calculate_health_score(anomaly_rate=0.0, vibration_trend=1.5)
        assert trending < base

    def test_score_clamped_to_0_100(self):
        score = calculate_health_score(
            anomaly_rate=1.0, emergency_count=10, corrective_count=10,
            vibration_trend=3.0, temperature_trend=3.0,
        )
        assert score == 0.0

    def test_all_factors_combined(self):
        score = calculate_health_score(
            anomaly_rate=0.1, emergency_count=2, corrective_count=3,
            vibration_trend=1.2, temperature_trend=1.1,
        )
        assert 0 <= score <= 100


class TestClassifyRisk:
    def test_critical(self):
        assert classify_risk(30) == "critical"

    def test_high(self):
        assert classify_risk(50) == "high"

    def test_medium(self):
        assert classify_risk(70) == "medium"

    def test_low(self):
        assert classify_risk(90) == "low"

    def test_boundary_values(self):
        assert classify_risk(40) == "high"
        assert classify_risk(60) == "medium"
        assert classify_risk(80) == "low"


class TestEstimateTimeToFailure:
    def test_no_degradation(self):
        assert estimate_time_to_failure(80, degradation_rate=0) is None

    def test_already_critical(self):
        assert estimate_time_to_failure(15, degradation_rate=1.0) == 0.0

    def test_normal_degradation(self):
        ttf = estimate_time_to_failure(80, degradation_rate=2.0)
        assert ttf == 30.0  # (80-20)/2

    def test_slow_degradation(self):
        ttf = estimate_time_to_failure(100, degradation_rate=0.5)
        assert ttf == 160.0  # (100-20)/0.5
