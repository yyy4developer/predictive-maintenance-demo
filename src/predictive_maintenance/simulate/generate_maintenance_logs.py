"""Generate mock maintenance log data for factory assets."""
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from faker import Faker


# =============================================================================
# CONFIGURATION
# =============================================================================
SEED = 42
NUM_DAYS = 180  # 6 months of maintenance history

ASSET_IDS = [
    "Motor-1", "Motor-2", "Motor-3", "Motor-4",
    "Motor-5", "Motor-6", "Motor-7", "Motor-8",
    "Pump-1", "Pump-2", "Pump-3", "Pump-4",
    "Compressor-1", "Compressor-2",
]

MAINTENANCE_TYPES = ["preventive", "corrective", "emergency", "inspection"]
FAILURE_MODES = [
    "bearing_wear", "overheating", "electrical_fault", "vibration_excess",
    "seal_leak", "belt_degradation", "lubrication_failure", "sensor_malfunction",
]
PARTS_CATALOG = [
    ("Bearing Assembly", 250.0), ("Drive Belt", 45.0), ("Seal Kit", 120.0),
    ("Thermal Sensor", 85.0), ("Lubricant Cartridge", 30.0), ("Motor Winding", 650.0),
    ("Pump Impeller", 380.0), ("Compressor Valve", 220.0), ("Control Board", 890.0),
    ("Coupling Assembly", 175.0),
]

TECHNICIANS = ["T-001", "T-002", "T-003", "T-004", "T-005", "T-006"]


def generate_maintenance_logs(
    asset_ids: list[str] | None = None,
    num_days: int = NUM_DAYS,
    seed: int = SEED,
) -> pd.DataFrame:
    """Generate maintenance log records with realistic patterns.

    Args:
        asset_ids: List of asset IDs to generate logs for.
        num_days: Number of days of history.
        seed: Random seed.

    Returns:
        DataFrame with maintenance log records.
    """
    np.random.seed(seed)
    Faker.seed(seed)
    fake = Faker()

    if asset_ids is None:
        asset_ids = ASSET_IDS

    end_date = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    start_date = end_date - timedelta(days=num_days)

    logs = []
    log_idx = 0

    for asset_id in asset_ids:
        # Each asset gets preventive maintenance every ~30 days
        prev_dates = pd.date_range(start=start_date, end=end_date, freq="30D")
        for d in prev_dates:
            # Add some jitter
            actual_date = d + timedelta(days=np.random.randint(-3, 4))
            if actual_date < start_date or actual_date > end_date:
                continue

            duration_hours = np.random.exponential(scale=2.0)
            part_name, part_cost = PARTS_CATALOG[np.random.randint(len(PARTS_CATALOG))]

            logs.append({
                "log_id": f"WO-{log_idx:06d}",
                "asset_id": asset_id,
                "maintenance_type": "preventive",
                "failure_mode": None,
                "description": f"Scheduled preventive maintenance for {asset_id}",
                "technician_id": np.random.choice(TECHNICIANS),
                "start_time": actual_date,
                "duration_hours": round(float(duration_hours), 1),
                "parts_replaced": part_name,
                "parts_cost": round(float(part_cost * np.random.uniform(0.8, 1.2)), 2),
                "labor_cost": round(float(duration_hours * 85), 2),
                "first_time_fix": True,
                "notes": fake.sentence(nb_words=8),
            })
            log_idx += 1

        # Random corrective/emergency events (more for Motor-4, Pump-2, Compressor-1)
        base_events = 3
        if asset_id in ("Motor-4", "Pump-2", "Compressor-1"):
            base_events = 8  # More failures for degrading assets

        num_events = np.random.poisson(base_events)
        for _ in range(num_events):
            event_date = fake.date_time_between(start_date=start_date, end_date=end_date)
            mtype = np.random.choice(["corrective", "emergency"], p=[0.7, 0.3])
            failure = np.random.choice(FAILURE_MODES)
            duration = np.random.exponential(scale=6.0 if mtype == "emergency" else 3.0)
            part_name, part_cost = PARTS_CATALOG[np.random.randint(len(PARTS_CATALOG))]
            ftf = np.random.random() > (0.4 if mtype == "emergency" else 0.2)

            logs.append({
                "log_id": f"WO-{log_idx:06d}",
                "asset_id": asset_id,
                "maintenance_type": mtype,
                "failure_mode": failure,
                "description": f"{mtype.title()} repair: {failure.replace('_', ' ')} on {asset_id}",
                "technician_id": np.random.choice(TECHNICIANS),
                "start_time": event_date,
                "duration_hours": round(float(max(0.5, duration)), 1),
                "parts_replaced": part_name,
                "parts_cost": round(float(part_cost * np.random.uniform(1.0, 2.0)), 2),
                "labor_cost": round(float(max(0.5, duration) * 85), 2),
                "first_time_fix": bool(ftf),
                "notes": fake.sentence(nb_words=10),
            })
            log_idx += 1

        # Inspections (weekly-ish)
        insp_dates = pd.date_range(start=start_date, end=end_date, freq="7D")
        for d in insp_dates:
            if np.random.random() > 0.6:
                continue
            logs.append({
                "log_id": f"WO-{log_idx:06d}",
                "asset_id": asset_id,
                "maintenance_type": "inspection",
                "failure_mode": None,
                "description": f"Routine inspection of {asset_id}",
                "technician_id": np.random.choice(TECHNICIANS),
                "start_time": d + timedelta(hours=np.random.randint(6, 18)),
                "duration_hours": round(float(np.random.uniform(0.5, 1.5)), 1),
                "parts_replaced": None,
                "parts_cost": 0.0,
                "labor_cost": round(float(np.random.uniform(0.5, 1.5) * 85), 2),
                "first_time_fix": True,
                "notes": fake.sentence(nb_words=6),
            })
            log_idx += 1

    df = pd.DataFrame(logs).sort_values("start_time").reset_index(drop=True)
    return df


def main():
    """Entry point for CLI / Databricks job."""
    df = generate_maintenance_logs()
    print(f"Generated {len(df):,} maintenance logs for {df['asset_id'].nunique()} assets")
    print(f"Date range: {df['start_time'].min()} to {df['start_time'].max()}")
    print(f"\nType distribution:\n{df['maintenance_type'].value_counts()}")
    print(f"\nFailure mode distribution:\n{df['failure_mode'].value_counts()}")

    # Highlight degrading assets
    for aid in ("Motor-4", "Pump-2", "Compressor-1"):
        subset = df[df["asset_id"] == aid]
        print(f"\n{aid}: {len(subset)} logs, "
              f"emergency={len(subset[subset['maintenance_type']=='emergency'])}, "
              f"total_cost=${subset['parts_cost'].sum() + subset['labor_cost'].sum():,.0f}")

    df.to_json("/tmp/maintenance_logs.json", orient="records", date_format="iso")
    print(f"\nSaved to /tmp/maintenance_logs.json")


if __name__ == "__main__":
    main()
