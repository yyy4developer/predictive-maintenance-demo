"""Maintenance Control Tower - Databricks App for asset health monitoring and AI-powered repair planning."""
import os
import json
import requests
from flask import Flask, render_template_string, request, jsonify
from openai import OpenAI


# =============================================================================
# CONFIGURATION
# =============================================================================
_host = os.getenv("DATABRICKS_HOST", "")
DATABRICKS_HOST = _host if _host.startswith("https://") else f"https://{_host}" if _host else ""
CATALOG = os.getenv("CATALOG", "serverless_sandbox_tjmjb6_yao_catalog")
SCHEMA = os.getenv("SCHEMA", "predictive_maintenance")
SERVING_ENDPOINT = os.getenv("SERVING_ENDPOINT", "databricks-meta-llama-3-3-70b-instruct")
WAREHOUSE_ID = os.getenv("WAREHOUSE_ID", "fbf839b7f79a5d11")


def _get_token():
    """Get auth token - try DATABRICKS_TOKEN first, then SP OAuth."""
    token = os.getenv("DATABRICKS_TOKEN", "")
    if token:
        return token
    sp_id = os.getenv("DATABRICKS_CLIENT_ID", "")
    sp_secret = os.getenv("DATABRICKS_CLIENT_SECRET", "")
    if sp_id and sp_secret:
        resp = requests.post(
            f"{DATABRICKS_HOST}/oidc/v1/token",
            data={"grant_type": "client_credentials", "scope": "all-apis"},
            auth=(sp_id, sp_secret),
        )
        return resp.json().get("access_token", "")
    return ""


# Foundation Model API client (lazy init to use fresh token)
_client = None


def get_ai_client():
    global _client
    _client = OpenAI(api_key=_get_token(), base_url=f"{DATABRICKS_HOST}/serving-endpoints")
    return _client


app = Flask(__name__)


# =============================================================================
# DATA ACCESS
# =============================================================================
def run_sql(statement):
    """Execute SQL via the Databricks SQL Statements API."""
    token = _get_token()
    url = f"{DATABRICKS_HOST}/api/2.0/sql/statements"
    headers = {"Authorization": f"Bearer {token}"}
    payload = {"warehouse_id": WAREHOUSE_ID, "statement": statement, "wait_timeout": "30s"}
    resp = requests.post(url, json=payload, headers=headers)
    data = resp.json()
    if data.get("status", {}).get("state") != "SUCCEEDED":
        return [], []
    columns = [c["name"] for c in data["manifest"]["schema"]["columns"]]
    rows = data["result"]["data_array"]
    return columns, rows


def get_asset_health():
    """Fetch asset health data."""
    return run_sql(f"""
        SELECT asset_id, asset_type, production_line,
               round(health_score, 1) as health_score, risk_level,
               vibration_anomaly_count, temperature_anomaly_count,
               coalesce(emergency_count, 0) as emergency_count,
               round(coalesce(total_maintenance_cost, 0), 0) as total_maintenance_cost
        FROM {CATALOG}.{SCHEMA}.gold_asset_health
        ORDER BY health_score ASC
    """)


def get_maintenance_history(asset_id):
    """Fetch maintenance history for a specific asset."""
    return run_sql(f"""
        SELECT maintenance_type, failure_mode, description,
               start_time, round(duration_hours, 1) as duration_hours,
               parts_replaced, round(total_cost, 0) as total_cost,
               first_time_fix, severity
        FROM {CATALOG}.{SCHEMA}.silver_maintenance_logs
        WHERE asset_id = '{asset_id}'
        ORDER BY start_time DESC
        LIMIT 10
    """)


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


def chat_with_ai(message, history, asset_context=""):
    """Chat with the maintenance reasoning agent."""
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    if asset_context:
        messages.append({"role": "system", "content": f"Current asset context:\n{asset_context}"})
    for h in history:
        messages.append({"role": h["role"], "content": h["content"]})
    messages.append({"role": "user", "content": message})

    try:
        response = get_ai_client().chat.completions.create(
            model=SERVING_ENDPOINT, messages=messages, max_tokens=1024, temperature=0.7,
        )
        return response.choices[0].message.content
    except Exception as e:
        return f"Error: {str(e)}"


# =============================================================================
# HTML TEMPLATE
# =============================================================================
HTML_TEMPLATE = """<!DOCTYPE html>
<html><head>
<title>Maintenance Control Tower</title>
<style>
  * { margin: 0; padding: 0; box-sizing: border-box; }
  body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #f5f5f5; color: #333; }
  .header { background: linear-gradient(135deg, #1b3a4b 0%, #065a82 100%); color: white; padding: 20px 30px; }
  .header h1 { font-size: 24px; } .header p { opacity: 0.8; font-size: 14px; margin-top: 4px; }
  .tabs { display: flex; background: #fff; border-bottom: 2px solid #e0e0e0; padding: 0 20px; }
  .tab { padding: 12px 24px; cursor: pointer; border-bottom: 3px solid transparent; font-weight: 500; color: #666; }
  .tab.active { color: #065a82; border-bottom-color: #065a82; }
  .tab:hover { color: #065a82; }
  .content { padding: 20px 30px; max-width: 1200px; }
  .panel { display: none; } .panel.active { display: block; }
  table { width: 100%; border-collapse: collapse; background: white; border-radius: 8px; overflow: hidden; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }
  th { background: #f8f9fa; padding: 12px; text-align: left; font-size: 13px; color: #555; border-bottom: 2px solid #e0e0e0; }
  td { padding: 10px 12px; border-bottom: 1px solid #f0f0f0; font-size: 13px; }
  .badge { padding: 3px 10px; border-radius: 12px; color: white; font-size: 11px; font-weight: 600; text-transform: uppercase; }
  .badge-critical { background: #dc3545; } .badge-high { background: #fd7e14; }
  .badge-medium { background: #ffc107; color: #333; } .badge-low { background: #28a745; }
  .score-critical { color: #dc3545; font-weight: 700; } .score-high { color: #fd7e14; font-weight: 700; }
  .score-medium { color: #ffc107; font-weight: 700; } .score-low { color: #28a745; font-weight: 700; }
  .btn { padding: 8px 20px; background: #065a82; color: white; border: none; border-radius: 6px; cursor: pointer; font-size: 13px; }
  .btn:hover { background: #054a6e; }
  select { padding: 8px 12px; border: 1px solid #ccc; border-radius: 6px; font-size: 13px; min-width: 200px; }
  .chat-box { background: white; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); overflow: hidden; }
  .chat-messages { height: 400px; overflow-y: auto; padding: 16px; }
  .msg { margin-bottom: 12px; } .msg-user { text-align: right; }
  .msg-bubble { display: inline-block; padding: 8px 14px; border-radius: 12px; max-width: 80%; text-align: left; font-size: 14px; line-height: 1.5; white-space: pre-wrap; }
  .msg-user .msg-bubble { background: #065a82; color: white; }
  .msg-bot .msg-bubble { background: #f0f0f0; }
  .chat-input { display: flex; border-top: 1px solid #e0e0e0; padding: 12px; gap: 8px; }
  .chat-input input { flex: 1; padding: 10px; border: 1px solid #ccc; border-radius: 6px; font-size: 14px; }
  .maint-card { background: white; border-radius: 8px; padding: 16px; margin-bottom: 8px; box-shadow: 0 1px 2px rgba(0,0,0,0.05); border-left: 4px solid #065a82; }
  .refresh-row { margin-bottom: 16px; display: flex; gap: 12px; align-items: center; }
  #loading { display: none; color: #666; font-style: italic; }
</style>
</head><body>
<div class="header">
  <h1>Maintenance Control Tower</h1>
  <p>Real-time asset health monitoring and AI-powered repair planning</p>
</div>
<div class="tabs">
  <div class="tab active" onclick="showTab('dashboard')">Dashboard</div>
  <div class="tab" onclick="showTab('detail')">Asset Detail</div>
  <div class="tab" onclick="showTab('chat')">AI Assistant</div>
</div>
<div class="content">
  <!-- Dashboard -->
  <div id="dashboard" class="panel active">
    <div class="refresh-row"><button class="btn" onclick="loadDashboard()">Refresh Dashboard</button><span id="loading">Loading...</span></div>
    <div id="dashboard-table"></div>
  </div>
  <!-- Asset Detail -->
  <div id="detail" class="panel">
    <div class="refresh-row">
      <select id="asset-select" onchange="loadAssetDetail()"><option value="">Select an asset...</option></select>
      <button class="btn" onclick="loadAssetList()">Refresh Assets</button>
    </div>
    <div id="asset-detail"></div>
  </div>
  <!-- AI Chat -->
  <div id="chat" class="panel">
    <p style="margin-bottom:12px; color:#666;">Chat with the maintenance AI to get repair plans, risk assessments, and recommendations.</p>
    <div class="chat-box">
      <div class="chat-messages" id="chat-messages"></div>
      <div class="chat-input">
        <input id="chat-input" placeholder="e.g., Generate a repair plan for Motor-4..." onkeydown="if(event.key==='Enter')sendChat()">
        <button class="btn" onclick="sendChat()">Send</button>
      </div>
    </div>
  </div>
</div>
<script>
let chatHistory = [];
function showTab(name) {
  document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
  document.getElementById(name).classList.add('active');
  event.target.classList.add('active');
}
async function loadDashboard() {
  document.getElementById('loading').style.display = 'inline';
  const resp = await fetch('/api/dashboard');
  const data = await resp.json();
  document.getElementById('loading').style.display = 'none';
  if (!data.rows || !data.rows.length) { document.getElementById('dashboard-table').innerHTML = '<p>No data available.</p>'; return; }
  let html = '<table><tr>';
  ['Asset','Type','Line','Health','Risk','Anomalies','Emergency','Cost'].forEach(c => html += '<th>'+c+'</th>');
  html += '</tr>';
  data.rows.forEach(r => {
    const risk = r.risk_level;
    html += '<tr>';
    html += '<td><b>'+r.asset_id+'</b></td>';
    html += '<td>'+r.asset_type+'</td>';
    html += '<td>'+r.production_line+'</td>';
    html += '<td><span class="score-'+risk+'">'+r.health_score+'</span></td>';
    html += '<td><span class="badge badge-'+risk+'">'+risk+'</span></td>';
    html += '<td>'+r.vibration_anomaly_count+'V / '+r.temperature_anomaly_count+'T</td>';
    html += '<td>'+r.emergency_count+'</td>';
    html += '<td>$'+r.total_maintenance_cost+'</td>';
    html += '</tr>';
  });
  html += '</table>';
  document.getElementById('dashboard-table').innerHTML = html;
}
async function loadAssetList() {
  const resp = await fetch('/api/assets');
  const data = await resp.json();
  const sel = document.getElementById('asset-select');
  sel.innerHTML = '<option value="">Select an asset...</option>';
  data.assets.forEach(a => { const o = document.createElement('option'); o.value = a; o.text = a; sel.add(o); });
}
async function loadAssetDetail() {
  const asset = document.getElementById('asset-select').value;
  if (!asset) return;
  const resp = await fetch('/api/maintenance?asset_id='+encodeURIComponent(asset));
  const data = await resp.json();
  if (!data.rows || !data.rows.length) { document.getElementById('asset-detail').innerHTML = '<p>No maintenance records.</p>'; return; }
  let html = '<h3 style="margin-bottom:12px;">Maintenance History: '+asset+'</h3>';
  data.rows.forEach(r => {
    html += '<div class="maint-card">';
    html += '<b>['+r.start_time+'] '+r.maintenance_type.toUpperCase()+'</b><br>';
    html += r.description+'<br>';
    html += '<small>Cost: $'+r.total_cost+' | Duration: '+r.duration_hours+'h | Severity: '+r.severity+' | First-time fix: '+r.first_time_fix+'</small>';
    html += '</div>';
  });
  document.getElementById('asset-detail').innerHTML = html;
}
async function sendChat() {
  const input = document.getElementById('chat-input');
  const msg = input.value.trim();
  if (!msg) return;
  input.value = '';
  addChatMsg(msg, 'user');
  addChatMsg('Thinking...', 'bot', 'thinking-msg');
  const resp = await fetch('/api/chat', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({message: msg, history: chatHistory})});
  const data = await resp.json();
  const el = document.getElementById('thinking-msg');
  if (el) el.remove();
  addChatMsg(data.response, 'bot');
  chatHistory.push({role:'user', content:msg});
  chatHistory.push({role:'assistant', content:data.response});
}
function addChatMsg(text, role, id) {
  const div = document.createElement('div');
  div.className = 'msg msg-'+role;
  if (id) div.id = id;
  div.innerHTML = '<div class="msg-bubble">'+text.replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/\\n/g,'<br>')+'</div>';
  document.getElementById('chat-messages').appendChild(div);
  document.getElementById('chat-messages').scrollTop = 99999;
}
loadDashboard();
loadAssetList();
</script>
</body></html>"""


# =============================================================================
# ROUTES
# =============================================================================
@app.route("/")
def index():
    return render_template_string(HTML_TEMPLATE)


@app.route("/api/dashboard")
def api_dashboard():
    try:
        columns, rows = get_asset_health()
        records = [dict(zip(columns, r)) for r in rows]
        return jsonify({"rows": records})
    except Exception as e:
        return jsonify({"rows": [], "error": str(e)})


@app.route("/api/assets")
def api_assets():
    try:
        columns, rows = get_asset_health()
        assets = [dict(zip(columns, r))["asset_id"] for r in rows]
        return jsonify({"assets": assets})
    except Exception as e:
        return jsonify({"assets": [], "error": str(e)})


@app.route("/api/maintenance")
def api_maintenance():
    asset_id = request.args.get("asset_id", "")
    if not asset_id:
        return jsonify({"rows": []})
    try:
        columns, rows = get_maintenance_history(asset_id)
        records = [dict(zip(columns, r)) for r in rows]
        return jsonify({"rows": records})
    except Exception as e:
        return jsonify({"rows": [], "error": str(e)})


@app.route("/api/chat", methods=["POST"])
def api_chat():
    data = request.get_json()
    message = data.get("message", "")
    history = data.get("history", [])

    # Build asset context
    context = ""
    try:
        columns, rows = get_asset_health()
        if rows:
            context = "Current Asset Health Summary:\n"
            for row in rows:
                r = dict(zip(columns, row))
                context += f"- {r['asset_id']} ({r['asset_type']}, {r['production_line']}): Score={r['health_score']}, Risk={r['risk_level']}\n"
    except Exception:
        pass

    response = chat_with_ai(message, history, context)
    return jsonify({"response": response})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=False)
