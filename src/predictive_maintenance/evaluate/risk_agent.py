"""Risk Agent: Detect thermal spikes and vibration anomalies, map to machines."""
from datetime import datetime


def detect_anomalies(sensor_data: list[dict], thresholds: dict | None = None) -> list[dict]:
    """Detect anomalous sensor readings based on thresholds and Z-scores.

    Args:
        sensor_data: List of sensor reading dicts with keys:
            asset_id, vibration, temperature, vibration_zscore, temperature_zscore,
            production_line, timestamp
        thresholds: Optional custom thresholds. Defaults to standard values.

    Returns:
        List of anomaly dicts with asset_id, anomaly_type, severity, details.
    """
    if thresholds is None:
        thresholds = {
            "vibration_zscore": 3.0,
            "temperature_zscore": 3.0,
            "vibration_abs": 8.0,  # mm/s
            "temperature_abs": 95.0,  # Celsius
        }

    anomalies = []
    for reading in sensor_data:
        issues = []

        # Z-score based detection
        vib_z = reading.get("vibration_zscore", 0)
        temp_z = reading.get("temperature_zscore", 0)

        if abs(vib_z) > thresholds["vibration_zscore"]:
            issues.append({
                "type": "vibration_spike",
                "value": reading.get("vibration"),
                "zscore": vib_z,
            })

        if abs(temp_z) > thresholds["temperature_zscore"]:
            issues.append({
                "type": "thermal_spike",
                "value": reading.get("temperature"),
                "zscore": temp_z,
            })

        # Absolute threshold detection
        if reading.get("vibration", 0) > thresholds["vibration_abs"]:
            if not any(i["type"] == "vibration_spike" for i in issues):
                issues.append({
                    "type": "vibration_excess",
                    "value": reading.get("vibration"),
                })

        if reading.get("temperature", 0) > thresholds["temperature_abs"]:
            if not any(i["type"] == "thermal_spike" for i in issues):
                issues.append({
                    "type": "overheating",
                    "value": reading.get("temperature"),
                })

        if issues:
            severity = "critical" if len(issues) > 1 else "high"
            anomalies.append({
                "asset_id": reading["asset_id"],
                "production_line": reading.get("production_line"),
                "timestamp": reading.get("timestamp"),
                "severity": severity,
                "issues": issues,
            })

    return anomalies


def build_risk_assessment_prompt(anomalies: list[dict], maintenance_context: str = "") -> str:
    """Build a prompt for the LLM to generate a risk assessment.

    Args:
        anomalies: List of detected anomalies.
        maintenance_context: Additional maintenance history context.

    Returns:
        Formatted prompt string for the reasoning agent.
    """
    anomaly_summary = []
    for a in anomalies:
        issues_str = ", ".join(
            f"{i['type']} (value={i.get('value', 'N/A')}, zscore={i.get('zscore', 'N/A')})"
            for i in a["issues"]
        )
        anomaly_summary.append(
            f"- {a['asset_id']} on {a['production_line']}: {issues_str} [{a['severity']}]"
        )

    prompt = f"""You are a factory maintenance expert. Analyze these sensor anomalies and provide a risk assessment with recommended actions.

## Detected Anomalies
{chr(10).join(anomaly_summary)}

## Maintenance Context
{maintenance_context or 'No additional maintenance context available.'}

## Required Output (JSON)
Provide a JSON response with:
1. "risk_summary": Brief overall risk assessment
2. "affected_lines": List of production lines at risk
3. "recommendations": List of prioritized actions with:
   - "asset_id": Which machine
   - "action": What to do (inspect, replace_part, schedule_maintenance, emergency_shutdown)
   - "urgency": hours until action needed
   - "estimated_cost": Rough cost estimate
   - "rationale": Why this action
"""
    return prompt
