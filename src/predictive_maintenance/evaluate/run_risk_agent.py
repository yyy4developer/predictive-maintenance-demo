# Databricks notebook source
"""Run the Risk Agent: detect sensor anomalies and generate AI-powered risk assessments."""
import json
import os
from openai import OpenAI


# COMMAND ----------
# Configuration
CATALOG = "serverless_sandbox_tjmjb6_yao_catalog"
SCHEMA = "predictive_maintenance"
SERVING_ENDPOINT = "databricks-meta-llama-3-3-70b-instruct"

host = spark.conf.get("spark.databricks.workspaceUrl", "")
token = dbutils.notebook.entry_point.getDbutils().notebook().getContext().apiToken().get()

client = OpenAI(api_key=token, base_url=f"https://{host}/serving-endpoints")

# COMMAND ----------
# Fetch recent sensor readings with Z-scores from silver layer
recent_sensors = spark.sql(f"""
    SELECT asset_id, production_line, vibration, temperature,
           vibration_zscore, temperature_zscore, reading_timestamp
    FROM {CATALOG}.{SCHEMA}.silver_sensor_readings
    WHERE reading_timestamp >= current_timestamp() - INTERVAL 24 HOURS
    ORDER BY reading_timestamp DESC
""").collect()

print(f"Fetched {len(recent_sensors)} recent sensor readings")

# COMMAND ----------
# Detect anomalies
THRESHOLDS = {
    "vibration_zscore": 3.0,
    "temperature_zscore": 3.0,
    "vibration_abs": 8.0,
    "temperature_abs": 95.0,
}

anomalies = []
for row in recent_sensors:
    issues = []
    vib_z = row.vibration_zscore or 0
    temp_z = row.temperature_zscore or 0

    if abs(vib_z) > THRESHOLDS["vibration_zscore"]:
        issues.append({"type": "vibration_spike", "value": row.vibration, "zscore": vib_z})
    if abs(temp_z) > THRESHOLDS["temperature_zscore"]:
        issues.append({"type": "thermal_spike", "value": row.temperature, "zscore": temp_z})
    if row.vibration and row.vibration > THRESHOLDS["vibration_abs"] and not issues:
        issues.append({"type": "vibration_excess", "value": row.vibration})
    if row.temperature and row.temperature > THRESHOLDS["temperature_abs"] and not issues:
        issues.append({"type": "overheating", "value": row.temperature})

    if issues:
        anomalies.append({
            "asset_id": row.asset_id,
            "production_line": row.production_line,
            "severity": "critical" if len(issues) > 1 else "high",
            "issues": issues,
        })

print(f"Detected {len(anomalies)} anomalies")

# COMMAND ----------
# Build and send risk assessment prompt
if anomalies:
    anomaly_lines = []
    for a in anomalies:
        issues_str = ", ".join(
            f"{i['type']} (value={i.get('value', 'N/A')}, zscore={i.get('zscore', 'N/A')})"
            for i in a["issues"]
        )
        anomaly_lines.append(f"- {a['asset_id']} on {a['production_line']}: {issues_str} [{a['severity']}]")

    prompt = f"""You are a factory maintenance expert. Analyze these sensor anomalies and provide a risk assessment.

## Detected Anomalies
{chr(10).join(anomaly_lines)}

Provide a JSON response with:
1. "risk_summary": Brief overall risk assessment
2. "affected_lines": List of production lines at risk
3. "recommendations": List of prioritized actions with asset_id, action, urgency (hours), estimated_cost, rationale
"""

    response = client.chat.completions.create(
        model=SERVING_ENDPOINT,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=1024,
        temperature=0.3,
    )
    assessment = response.choices[0].message.content
    print("Risk Assessment:")
    print(assessment)
else:
    print("No anomalies detected. All assets operating within normal parameters.")
