# Databricks notebook source
"""Upsert gold_asset_health data into Lakebase for low-latency app reads."""
import psycopg
from datetime import datetime

# COMMAND ----------
# Configuration
CATALOG = "serverless_sandbox_tjmjb6_yao_catalog"
SCHEMA = "predictive_maintenance"

# Lakebase connection - uses Databricks OAuth
host = spark.conf.get("spark.databricks.workspaceUrl", "")
token = dbutils.notebook.entry_point.getDbutils().notebook().getContext().apiToken().get()

LAKEBASE_HOST = "ep-snowy-darkness-d1ejamyg.database.us-west-2.cloud.databricks.com"
LAKEBASE_DB = "databricks_postgres"
LAKEBASE_USER = spark.sql("SELECT current_user()").collect()[0][0]

conn_string = f"postgresql://{LAKEBASE_USER}:{token}@{LAKEBASE_HOST}:5432/{LAKEBASE_DB}?sslmode=require"

# COMMAND ----------
# Read gold_asset_health from Unity Catalog
rows = spark.sql(f"""
    SELECT asset_id, asset_type, production_line,
           health_score, risk_level,
           vibration_anomaly_count, temperature_anomaly_count,
           coalesce(emergency_count, 0) as emergency_count,
           coalesce(total_maintenance_cost, 0) as total_maintenance_cost
    FROM {CATALOG}.{SCHEMA}.gold_asset_health
""").collect()

print(f"Read {len(rows)} assets from gold_asset_health")

# COMMAND ----------
# Upsert into Lakebase
UPSERT_SQL = """
INSERT INTO asset_health_scores (
    asset_id, asset_type, production_line,
    health_score, risk_level,
    vibration_anomaly_count, temperature_anomaly_count,
    emergency_count, total_maintenance_cost, last_updated
) VALUES (
    %(asset_id)s, %(asset_type)s, %(production_line)s,
    %(health_score)s, %(risk_level)s,
    %(vibration_anomaly_count)s, %(temperature_anomaly_count)s,
    %(emergency_count)s, %(total_maintenance_cost)s, %(last_updated)s
)
ON CONFLICT (asset_id) DO UPDATE SET
    health_score = EXCLUDED.health_score,
    risk_level = EXCLUDED.risk_level,
    vibration_anomaly_count = EXCLUDED.vibration_anomaly_count,
    temperature_anomaly_count = EXCLUDED.temperature_anomaly_count,
    emergency_count = EXCLUDED.emergency_count,
    total_maintenance_cost = EXCLUDED.total_maintenance_cost,
    last_updated = EXCLUDED.last_updated;
"""

with psycopg.connect(conn_string) as conn:
    with conn.cursor() as cur:
        for row in rows:
            cur.execute(UPSERT_SQL, {
                "asset_id": row.asset_id,
                "asset_type": row.asset_type,
                "production_line": row.production_line,
                "health_score": float(row.health_score),
                "risk_level": row.risk_level,
                "vibration_anomaly_count": int(row.vibration_anomaly_count),
                "temperature_anomaly_count": int(row.temperature_anomaly_count),
                "emergency_count": int(row.emergency_count),
                "total_maintenance_cost": float(row.total_maintenance_cost),
                "last_updated": datetime.now(),
            })
    conn.commit()

print(f"Upserted {len(rows)} records into Lakebase asset_health_scores")
