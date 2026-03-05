"""Tests for risk agent anomaly detection and prompt generation."""
import pytest
from predictive_maintenance.evaluate.risk_agent import (
    detect_anomalies,
    build_risk_assessment_prompt,
)


class TestDetectAnomalies:
    def test_no_anomalies(self):
        data = [{"asset_id": "Motor-1", "vibration": 3.0, "temperature": 60.0,
                 "vibration_zscore": 0.5, "temperature_zscore": 0.3,
                 "production_line": "Line-A"}]
        result = detect_anomalies(data)
        assert len(result) == 0

    def test_vibration_zscore_anomaly(self):
        data = [{"asset_id": "Motor-4", "vibration": 12.0, "temperature": 60.0,
                 "vibration_zscore": 4.5, "temperature_zscore": 0.3,
                 "production_line": "Line-B"}]
        result = detect_anomalies(data)
        assert len(result) == 1
        assert result[0]["asset_id"] == "Motor-4"
        assert any(i["type"] == "vibration_spike" for i in result[0]["issues"])

    def test_thermal_spike_anomaly(self):
        data = [{"asset_id": "Pump-2", "vibration": 2.0, "temperature": 100.0,
                 "vibration_zscore": 0.5, "temperature_zscore": 4.0,
                 "production_line": "Line-B"}]
        result = detect_anomalies(data)
        assert len(result) == 1
        assert any(i["type"] == "thermal_spike" for i in result[0]["issues"])

    def test_multiple_anomalies_critical_severity(self):
        data = [{"asset_id": "Motor-4", "vibration": 15.0, "temperature": 110.0,
                 "vibration_zscore": 5.0, "temperature_zscore": 4.5,
                 "production_line": "Line-B"}]
        result = detect_anomalies(data)
        assert len(result) == 1
        assert result[0]["severity"] == "critical"
        assert len(result[0]["issues"]) >= 2

    def test_absolute_threshold_detection(self):
        data = [{"asset_id": "Motor-1", "vibration": 10.0, "temperature": 60.0,
                 "vibration_zscore": 1.5, "temperature_zscore": 0.3,
                 "production_line": "Line-A"}]
        result = detect_anomalies(data)
        assert len(result) == 1
        assert any(i["type"] == "vibration_excess" for i in result[0]["issues"])

    def test_empty_data(self):
        assert detect_anomalies([]) == []

    def test_custom_thresholds(self):
        data = [{"asset_id": "Motor-1", "vibration": 5.0, "temperature": 60.0,
                 "vibration_zscore": 2.0, "temperature_zscore": 0.3,
                 "production_line": "Line-A"}]
        # Lower threshold should detect
        result = detect_anomalies(data, thresholds={
            "vibration_zscore": 1.5, "temperature_zscore": 3.0,
            "vibration_abs": 4.0, "temperature_abs": 95.0,
        })
        assert len(result) == 1


class TestBuildRiskAssessmentPrompt:
    def test_prompt_includes_anomalies(self):
        anomalies = [{
            "asset_id": "Motor-4",
            "production_line": "Line-B",
            "severity": "critical",
            "issues": [{"type": "vibration_spike", "value": 15.0, "zscore": 5.0}],
        }]
        prompt = build_risk_assessment_prompt(anomalies)
        assert "Motor-4" in prompt
        assert "Line-B" in prompt
        assert "vibration_spike" in prompt

    def test_prompt_includes_maintenance_context(self):
        prompt = build_risk_assessment_prompt([], maintenance_context="Last repair 5 days ago")
        assert "Last repair 5 days ago" in prompt

    def test_prompt_has_json_output_request(self):
        prompt = build_risk_assessment_prompt([])
        assert "JSON" in prompt
