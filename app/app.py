"""Maintenance Control Tower - Databricks App for asset health monitoring and AI-powered repair planning."""
import os
import json
import gradio as gr
import psycopg
from openai import OpenAI
from datetime import datetime


# =============================================================================
# CONFIGURATION
# =============================================================================
DATABRICKS_HOST = os.getenv("DATABRICKS_HOST", "")
DATABRICKS_TOKEN = os.getenv("DATABRICKS_TOKEN", "")
LAKEBASE_CONN = os.getenv("LAKEBASE_CONN", "")
CATALOG = os.getenv("CATALOG", "serverless_sandbox_tjmjb6_yao_catalog")
SCHEMA = os.getenv("SCHEMA", "predictive_maintenance")
SERVING_ENDPOINT = os.getenv("SERVING_ENDPOINT", "databricks-meta-llama-3-3-70b-instruct")

# Foundation Model API client
client = OpenAI(
    api_key=DATABRICKS_TOKEN,
    base_url=f"{DATABRICKS_HOST}/serving-endpoints",
)


# =============================================================================
# DATA ACCESS
# =============================================================================
def get_asset_health_from_sql():
    """Fetch asset health data from Unity Catalog via SQL warehouse."""
    import requests

    warehouse_id = os.getenv("WAREHOUSE_ID", "fbf839b7f79a5d11")
    url = f"{DATABRICKS_HOST}/api/2.0/sql/statements"
    headers = {"Authorization": f"Bearer {DATABRICKS_TOKEN}"}
    payload = {
        "warehouse_id": warehouse_id,
        "statement": f"""
            SELECT asset_id, asset_type, production_line,
                   round(health_score, 1) as health_score, risk_level,
                   total_readings, vibration_anomaly_count, temperature_anomaly_count,
                   round(avg_vibration, 2) as avg_vibration,
                   round(avg_temperature, 1) as avg_temperature,
                   round(anomaly_rate * 100, 2) as anomaly_rate_pct,
                   coalesce(emergency_count, 0) as emergency_count,
                   round(coalesce(total_maintenance_cost, 0), 0) as total_maintenance_cost
            FROM {CATALOG}.{SCHEMA}.gold_asset_health
            ORDER BY health_score ASC
        """,
        "wait_timeout": "30s",
    }
    resp = requests.post(url, json=payload, headers=headers)
    data = resp.json()

    if data.get("status", {}).get("state") != "SUCCEEDED":
        return [], []

    columns = [c["name"] for c in data["manifest"]["schema"]["columns"]]
    rows = data["result"]["data_array"]
    return columns, rows


def get_maintenance_history(asset_id: str):
    """Fetch maintenance history for a specific asset."""
    import requests

    warehouse_id = os.getenv("WAREHOUSE_ID", "fbf839b7f79a5d11")
    url = f"{DATABRICKS_HOST}/api/2.0/sql/statements"
    headers = {"Authorization": f"Bearer {DATABRICKS_TOKEN}"}
    payload = {
        "warehouse_id": warehouse_id,
        "statement": f"""
            SELECT maintenance_type, failure_mode, description,
                   start_time, round(duration_hours, 1) as duration_hours,
                   parts_replaced, round(total_cost, 0) as total_cost,
                   first_time_fix, severity
            FROM {CATALOG}.{SCHEMA}.silver_maintenance_logs
            WHERE asset_id = '{asset_id}'
            ORDER BY start_time DESC
            LIMIT 10
        """,
        "wait_timeout": "30s",
    }
    resp = requests.post(url, json=payload, headers=headers)
    data = resp.json()

    if data.get("status", {}).get("state") != "SUCCEEDED":
        return "No maintenance data available."

    columns = [c["name"] for c in data["manifest"]["schema"]["columns"]]
    rows = data["result"]["data_array"]

    result = f"**Recent Maintenance for {asset_id}** ({len(rows)} records)\n\n"
    for row in rows:
        record = dict(zip(columns, row))
        result += (
            f"- [{record['start_time']}] {record['maintenance_type'].upper()}: "
            f"{record['description']} | Cost: ${record['total_cost']} | "
            f"Duration: {record['duration_hours']}h | "
            f"First-time fix: {record['first_time_fix']}\n"
        )
    return result


# =============================================================================
# AI CHAT
# =============================================================================
SYSTEM_PROMPT = """You are a factory maintenance expert AI assistant for the Maintenance Control Tower.
You help plant managers and technicians understand asset health, diagnose issues, and plan repairs.

When analyzing assets, consider:
- Health scores (0-100, lower = worse)
- Risk levels: critical (<40), high (40-60), medium (60-80), low (>80)
- Vibration and temperature anomalies
- Maintenance history and failure modes
- Cost implications of repairs vs. downtime

Always provide actionable recommendations with estimated urgency and cost.
Format your responses clearly with headers and bullet points."""


def chat_with_agent(message, history, asset_context):
    """Chat with the maintenance reasoning agent."""
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    if asset_context:
        messages.append({
            "role": "system",
            "content": f"Current asset context:\n{asset_context}",
        })

    for h in history:
        messages.append({"role": h["role"], "content": h["content"]})

    messages.append({"role": "user", "content": message})

    try:
        response = client.chat.completions.create(
            model=SERVING_ENDPOINT,
            messages=messages,
            max_tokens=1024,
            temperature=0.7,
        )
        return response.choices[0].message.content
    except Exception as e:
        return f"Error communicating with AI: {str(e)}"


# =============================================================================
# UI
# =============================================================================
def build_dashboard():
    """Build the asset health dashboard HTML."""
    columns, rows = get_asset_health_from_sql()
    if not rows:
        return "<p>No data available. Please check connection settings.</p>"

    html = "<div style='font-family: sans-serif;'>"
    html += "<h3>Asset Health Dashboard</h3>"
    html += "<table style='width:100%; border-collapse:collapse; font-size:13px;'>"
    html += "<tr style='background:#f0f0f0;'>"
    for col in ["Asset", "Type", "Line", "Health", "Risk", "Anomalies", "Emergency", "Cost"]:
        html += f"<th style='padding:8px; text-align:left; border-bottom:2px solid #ddd;'>{col}</th>"
    html += "</tr>"

    for row in rows:
        record = dict(zip(columns, row))
        score = float(record["health_score"])
        risk = record["risk_level"]

        color = "#dc3545" if risk == "critical" else "#fd7e14" if risk == "high" else "#ffc107" if risk == "medium" else "#28a745"
        bg = f"rgba({','.join(str(int(c)) for c in [220,53,69] if risk=='critical')}, 0.1)" if risk == "critical" else ""

        html += f"<tr style='border-bottom:1px solid #eee;'>"
        html += f"<td style='padding:6px;'><b>{record['asset_id']}</b></td>"
        html += f"<td style='padding:6px;'>{record['asset_type']}</td>"
        html += f"<td style='padding:6px;'>{record['production_line']}</td>"
        html += f"<td style='padding:6px;'><span style='color:{color}; font-weight:bold;'>{score}</span></td>"
        html += f"<td style='padding:6px;'><span style='background:{color}; color:white; padding:2px 8px; border-radius:4px; font-size:11px;'>{risk.upper()}</span></td>"
        html += f"<td style='padding:6px;'>{record['vibration_anomaly_count']}V / {record['temperature_anomaly_count']}T</td>"
        html += f"<td style='padding:6px;'>{record['emergency_count']}</td>"
        html += f"<td style='padding:6px;'>${record['total_maintenance_cost']}</td>"
        html += "</tr>"

    html += "</table></div>"
    return html


def on_asset_select(asset_id):
    """Handle asset selection - fetch maintenance history."""
    if not asset_id:
        return ""
    return get_maintenance_history(asset_id)


def get_asset_list():
    """Get list of asset IDs for dropdown."""
    columns, rows = get_asset_health_from_sql()
    if not rows:
        return []
    return [dict(zip(columns, r))["asset_id"] for r in rows]


# =============================================================================
# GRADIO APP
# =============================================================================
with gr.Blocks(title="Maintenance Control Tower", theme=gr.themes.Soft()) as app:
    gr.Markdown("# Maintenance Control Tower")
    gr.Markdown("Real-time asset health monitoring and AI-powered repair planning")

    asset_context_state = gr.State("")

    with gr.Tabs():
        with gr.Tab("Dashboard"):
            dashboard_html = gr.HTML(value="<p>Loading dashboard...</p>")
            refresh_btn = gr.Button("Refresh Dashboard", variant="primary")
            refresh_btn.click(fn=build_dashboard, outputs=dashboard_html)

        with gr.Tab("Asset Detail"):
            with gr.Row():
                asset_dropdown = gr.Dropdown(
                    label="Select Asset",
                    choices=get_asset_list(),
                    interactive=True,
                )
                refresh_assets_btn = gr.Button("Refresh Assets")
            maintenance_info = gr.Markdown()
            asset_dropdown.change(
                fn=on_asset_select,
                inputs=asset_dropdown,
                outputs=maintenance_info,
            )
            refresh_assets_btn.click(
                fn=lambda: gr.update(choices=get_asset_list()),
                outputs=asset_dropdown,
            )

        with gr.Tab("AI Assistant"):
            gr.Markdown("Chat with the maintenance AI to get repair plans, risk assessments, and recommendations.")
            chatbot = gr.Chatbot(type="messages", height=400)
            msg = gr.Textbox(
                label="Ask about asset health, maintenance, or repair planning",
                placeholder="e.g., Generate a repair plan for Motor-4 based on its vibration trend",
            )

            def respond(message, history):
                # Get current asset context from dashboard
                columns, rows = get_asset_health_from_sql()
                context = ""
                if rows:
                    context = "Current Asset Health Summary:\n"
                    for row in rows:
                        record = dict(zip(columns, row))
                        context += (
                            f"- {record['asset_id']} ({record['asset_type']}, {record['production_line']}): "
                            f"Score={record['health_score']}, Risk={record['risk_level']}, "
                            f"Anomalies={record['vibration_anomaly_count']}V/{record['temperature_anomaly_count']}T\n"
                        )

                bot_response = chat_with_agent(message, history, context)
                history.append({"role": "user", "content": message})
                history.append({"role": "assistant", "content": bot_response})
                return "", history

            msg.submit(respond, [msg, chatbot], [msg, chatbot])

    # Auto-load dashboard on start
    app.load(fn=build_dashboard, outputs=dashboard_html)


if __name__ == "__main__":
    app.launch(server_name="0.0.0.0", server_port=8000)
