"""Generate mock sensor telemetry data for factory floor assets."""
import numpy as np
import pandas as pd
from datetime import datetime, timedelta


# =============================================================================
# CONFIGURATION
# =============================================================================
CATALOG = "serverless_sandbox_tjmjb6_yao_catalog"
SCHEMA = "predictive_maintenance"

ASSETS = [
    {"asset_id": "Motor-1", "type": "motor", "line": "Line-A"},
    {"asset_id": "Motor-2", "type": "motor", "line": "Line-A"},
    {"asset_id": "Motor-3", "type": "motor", "line": "Line-B"},
    {"asset_id": "Motor-4", "type": "motor", "line": "Line-B"},
    {"asset_id": "Motor-5", "type": "motor", "line": "Line-C"},
    {"asset_id": "Motor-6", "type": "motor", "line": "Line-C"},
    {"asset_id": "Motor-7", "type": "motor", "line": "Line-D"},
    {"asset_id": "Motor-8", "type": "motor", "line": "Line-D"},
    {"asset_id": "Pump-1", "type": "pump", "line": "Line-A"},
    {"asset_id": "Pump-2", "type": "pump", "line": "Line-B"},
    {"asset_id": "Pump-3", "type": "pump", "line": "Line-C"},
    {"asset_id": "Pump-4", "type": "pump", "line": "Line-D"},
    {"asset_id": "Compressor-1", "type": "compressor", "line": "Line-A"},
    {"asset_id": "Compressor-2", "type": "compressor", "line": "Line-C"},
]

# Baseline ranges by asset type
BASELINES = {
    "motor": {"vibration": (2.0, 4.0), "temperature": (55, 75), "pressure": (0, 0), "current": (15, 25)},
    "pump": {"vibration": (1.5, 3.5), "temperature": (40, 60), "pressure": (3.0, 6.0), "current": (10, 18)},
    "compressor": {"vibration": (3.0, 5.0), "temperature": (60, 85), "pressure": (6.0, 10.0), "current": (20, 35)},
}

# Assets that will show degradation patterns
DEGRADING_ASSETS = {
    "Motor-4": {"signal": "vibration", "start_days_ago": 2, "severity": "high"},
    "Pump-2": {"signal": "temperature", "start_days_ago": 5, "severity": "medium"},
    "Compressor-1": {"signal": "vibration", "start_days_ago": 10, "severity": "low"},
}

SEED = 42
INTERVAL_MINUTES = 5
NUM_DAYS = 30


def generate_sensor_readings(
    assets: list[dict] | None = None,
    num_days: int = NUM_DAYS,
    interval_minutes: int = INTERVAL_MINUTES,
    degrading_assets: dict | None = None,
    seed: int = SEED,
) -> pd.DataFrame:
    """Generate sensor readings with realistic patterns and degradation curves.

    Args:
        assets: List of asset dicts with asset_id, type, line.
        num_days: Number of days of data to generate.
        interval_minutes: Minutes between readings.
        degrading_assets: Dict of asset_id -> degradation config.
        seed: Random seed for reproducibility.

    Returns:
        DataFrame with columns: timestamp, asset_id, asset_type, production_line,
        vibration, temperature, pressure, current, sensor_status
    """
    np.random.seed(seed)

    if assets is None:
        assets = ASSETS
    if degrading_assets is None:
        degrading_assets = DEGRADING_ASSETS

    end_time = datetime.now().replace(second=0, microsecond=0)
    start_time = end_time - timedelta(days=num_days)
    timestamps = pd.date_range(start=start_time, end=end_time, freq=f"{interval_minutes}min")
    total_readings = len(timestamps)

    rows = []
    for asset in assets:
        aid = asset["asset_id"]
        atype = asset["type"]
        line = asset["line"]
        base = BASELINES[atype]

        # Generate baseline signals with noise
        vibration = np.random.uniform(base["vibration"][0], base["vibration"][1], total_readings)
        temperature = np.random.uniform(base["temperature"][0], base["temperature"][1], total_readings)
        pressure = np.random.uniform(base["pressure"][0], base["pressure"][1], total_readings)
        current = np.random.uniform(base["current"][0], base["current"][1], total_readings)

        # Add daily cyclic pattern (higher during work hours)
        hours = np.array([t.hour for t in timestamps])
        work_factor = np.where((hours >= 6) & (hours <= 22), 1.0, 0.7)
        vibration *= work_factor
        temperature *= (0.9 + 0.1 * work_factor)
        current *= work_factor

        # Add Gaussian noise
        vibration += np.random.normal(0, 0.3, total_readings)
        temperature += np.random.normal(0, 1.5, total_readings)
        current += np.random.normal(0, 0.5, total_readings)

        # Apply degradation pattern if this asset is degrading
        if aid in degrading_assets:
            deg = degrading_assets[aid]
            deg_start_idx = max(0, total_readings - int(deg["start_days_ago"] * 24 * 60 / interval_minutes))
            deg_length = total_readings - deg_start_idx

            severity_mult = {"low": 1.5, "medium": 3.0, "high": 5.0}[deg["severity"]]
            # Exponential ramp-up
            ramp = np.zeros(total_readings)
            ramp[deg_start_idx:] = np.linspace(0, 1, deg_length) ** 2 * severity_mult

            if deg["signal"] == "vibration":
                vibration[deg_start_idx:] += ramp[deg_start_idx:] * base["vibration"][1]
            elif deg["signal"] == "temperature":
                temperature[deg_start_idx:] += ramp[deg_start_idx:] * 15

        # Determine sensor status
        vib_threshold = base["vibration"][1] * 2.0
        temp_threshold = base["temperature"][1] * 1.3
        status = np.where(
            (vibration > vib_threshold) | (temperature > temp_threshold),
            "warning",
            "normal",
        )
        status = np.where(
            (vibration > vib_threshold * 1.5) | (temperature > temp_threshold * 1.2),
            "critical",
            status,
        )

        for i in range(total_readings):
            rows.append({
                "timestamp": timestamps[i],
                "asset_id": aid,
                "asset_type": atype,
                "production_line": line,
                "vibration": round(float(max(0, vibration[i])), 3),
                "temperature": round(float(max(0, temperature[i])), 2),
                "pressure": round(float(max(0, pressure[i])), 2),
                "current": round(float(max(0, current[i])), 2),
                "sensor_status": status[i],
            })

    df = pd.DataFrame(rows)
    return df


def main():
    """Entry point for CLI / Databricks job."""
    df = generate_sensor_readings()
    print(f"Generated {len(df):,} sensor readings for {df['asset_id'].nunique()} assets")
    print(f"Date range: {df['timestamp'].min()} to {df['timestamp'].max()}")
    print(f"\nStatus distribution:\n{df['sensor_status'].value_counts()}")
    print(f"\nDegrading asset stats:")
    for aid in DEGRADING_ASSETS:
        subset = df[df["asset_id"] == aid]
        sig = DEGRADING_ASSETS[aid]["signal"]
        print(f"  {aid} ({sig}): mean={subset[sig].mean():.2f}, max={subset[sig].max():.2f}")

    # Save locally for testing
    df.to_csv("/tmp/sensor_readings.csv", index=False)
    print(f"\nSaved to /tmp/sensor_readings.csv")


if __name__ == "__main__":
    main()
