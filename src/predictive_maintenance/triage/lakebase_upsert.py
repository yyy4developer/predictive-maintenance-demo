"""Upsert health scores to Lakebase (Serverless Postgres)."""
import psycopg
from datetime import datetime


CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS asset_health_scores (
    asset_id TEXT PRIMARY KEY,
    asset_type TEXT,
    production_line TEXT,
    health_score DOUBLE PRECISION NOT NULL,
    risk_level TEXT NOT NULL,
    time_to_failure_hours DOUBLE PRECISION,
    avg_vibration DOUBLE PRECISION,
    avg_temperature DOUBLE PRECISION,
    anomaly_rate DOUBLE PRECISION,
    emergency_count INTEGER DEFAULT 0,
    total_maintenance_cost DOUBLE PRECISION DEFAULT 0,
    last_updated TIMESTAMP DEFAULT NOW()
);
"""

UPSERT_SQL = """
INSERT INTO asset_health_scores (
    asset_id, asset_type, production_line,
    health_score, risk_level, time_to_failure_hours,
    avg_vibration, avg_temperature, anomaly_rate,
    emergency_count, total_maintenance_cost, last_updated
) VALUES (
    %(asset_id)s, %(asset_type)s, %(production_line)s,
    %(health_score)s, %(risk_level)s, %(time_to_failure_hours)s,
    %(avg_vibration)s, %(avg_temperature)s, %(anomaly_rate)s,
    %(emergency_count)s, %(total_maintenance_cost)s, %(last_updated)s
)
ON CONFLICT (asset_id) DO UPDATE SET
    health_score = EXCLUDED.health_score,
    risk_level = EXCLUDED.risk_level,
    time_to_failure_hours = EXCLUDED.time_to_failure_hours,
    avg_vibration = EXCLUDED.avg_vibration,
    avg_temperature = EXCLUDED.avg_temperature,
    anomaly_rate = EXCLUDED.anomaly_rate,
    emergency_count = EXCLUDED.emergency_count,
    total_maintenance_cost = EXCLUDED.total_maintenance_cost,
    last_updated = EXCLUDED.last_updated;
"""


def init_table(conn_string: str) -> None:
    """Create the health scores table if it doesn't exist."""
    with psycopg.connect(conn_string) as conn:
        conn.execute(CREATE_TABLE_SQL)
        conn.commit()


def upsert_health_scores(conn_string: str, records: list[dict]) -> int:
    """Upsert health score records into Lakebase.

    Args:
        conn_string: PostgreSQL connection string.
        records: List of dicts with asset health data.

    Returns:
        Number of records upserted.
    """
    with psycopg.connect(conn_string) as conn:
        with conn.cursor() as cur:
            for record in records:
                record.setdefault("last_updated", datetime.now())
                cur.execute(UPSERT_SQL, record)
        conn.commit()
    return len(records)


def build_upsert_sql() -> str:
    """Return the upsert SQL template for testing."""
    return UPSERT_SQL
