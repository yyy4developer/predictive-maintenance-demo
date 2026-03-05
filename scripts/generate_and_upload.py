"""Generate and upload mock data to Unity Catalog Volume on Databricks."""
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from faker import Faker

# =============================================================================
# CONFIGURATION
# =============================================================================
CATALOG = "predictive_maintenance"
SCHEMA = "factory_floor"
VOLUME_PATH = f"/Volumes/{CATALOG}/{SCHEMA}/raw_data"
SEED = 42
NUM_DAYS_SENSOR = 30
NUM_DAYS_MAINT = 180
INTERVAL_MINUTES = 5

np.random.seed(SEED)
Faker.seed(SEED)
fake = Faker()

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

BASELINES = {
    "motor": {"vibration": (2.0, 4.0), "temperature": (55, 75), "pressure": (0, 0), "current": (15, 25)},
    "pump": {"vibration": (1.5, 3.5), "temperature": (40, 60), "pressure": (3.0, 6.0), "current": (10, 18)},
    "compressor": {"vibration": (3.0, 5.0), "temperature": (60, 85), "pressure": (6.0, 10.0), "current": (20, 35)},
}

DEGRADING_ASSETS = {
    "Motor-4": {"signal": "vibration", "start_days_ago": 2, "severity": "high"},
    "Pump-2": {"signal": "temperature", "start_days_ago": 5, "severity": "medium"},
    "Compressor-1": {"signal": "vibration", "start_days_ago": 10, "severity": "low"},
}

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

# =============================================================================
# CREATE INFRASTRUCTURE
# =============================================================================
print("Using pre-created catalog/schema/volume...")
spark.sql(f"USE CATALOG {CATALOG}")
print("Infrastructure ready.")

# =============================================================================
# GENERATE SENSOR READINGS
# =============================================================================
print(f"\nGenerating sensor readings ({NUM_DAYS_SENSOR} days, {INTERVAL_MINUTES}min intervals)...")
end_time = datetime.now().replace(second=0, microsecond=0)
start_time = end_time - timedelta(days=NUM_DAYS_SENSOR)
timestamps = pd.date_range(start=start_time, end=end_time, freq=f"{INTERVAL_MINUTES}min")
total_readings = len(timestamps)

sensor_rows = []
for asset in ASSETS:
    aid = asset["asset_id"]
    atype = asset["type"]
    line = asset["line"]
    base = BASELINES[atype]

    vibration = np.random.uniform(base["vibration"][0], base["vibration"][1], total_readings)
    temperature = np.random.uniform(base["temperature"][0], base["temperature"][1], total_readings)
    pressure = np.random.uniform(base["pressure"][0], base["pressure"][1], total_readings)
    current = np.random.uniform(base["current"][0], base["current"][1], total_readings)

    hours = np.array([t.hour for t in timestamps])
    work_factor = np.where((hours >= 6) & (hours <= 22), 1.0, 0.7)
    vibration *= work_factor
    temperature *= (0.9 + 0.1 * work_factor)
    current *= work_factor

    vibration += np.random.normal(0, 0.3, total_readings)
    temperature += np.random.normal(0, 1.5, total_readings)
    current += np.random.normal(0, 0.5, total_readings)

    if aid in DEGRADING_ASSETS:
        deg = DEGRADING_ASSETS[aid]
        deg_start_idx = max(0, total_readings - int(deg["start_days_ago"] * 24 * 60 / INTERVAL_MINUTES))
        deg_length = total_readings - deg_start_idx
        severity_mult = {"low": 1.5, "medium": 3.0, "high": 5.0}[deg["severity"]]
        ramp = np.zeros(total_readings)
        ramp[deg_start_idx:] = np.linspace(0, 1, deg_length) ** 2 * severity_mult
        if deg["signal"] == "vibration":
            vibration[deg_start_idx:] += ramp[deg_start_idx:] * base["vibration"][1]
        elif deg["signal"] == "temperature":
            temperature[deg_start_idx:] += ramp[deg_start_idx:] * 15

    vib_threshold = base["vibration"][1] * 2.0
    temp_threshold = base["temperature"][1] * 1.3
    status = np.where(
        (vibration > vib_threshold) | (temperature > temp_threshold), "warning", "normal")
    status = np.where(
        (vibration > vib_threshold * 1.5) | (temperature > temp_threshold * 1.2), "critical", status)

    for i in range(total_readings):
        sensor_rows.append({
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

sensor_pdf = pd.DataFrame(sensor_rows)
print(f"  Generated {len(sensor_pdf):,} sensor readings")

# =============================================================================
# GENERATE MAINTENANCE LOGS
# =============================================================================
print(f"\nGenerating maintenance logs ({NUM_DAYS_MAINT} days)...")
end_date = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
start_date = end_date - timedelta(days=NUM_DAYS_MAINT)
asset_ids = [a["asset_id"] for a in ASSETS]

maint_logs = []
log_idx = 0

for asset_id in asset_ids:
    prev_dates = pd.date_range(start=start_date, end=end_date, freq="30D")
    for d in prev_dates:
        actual_date = d + timedelta(days=int(np.random.randint(-3, 4)))
        if actual_date < start_date or actual_date > end_date:
            continue
        duration_hours = np.random.exponential(scale=2.0)
        part_name, part_cost = PARTS_CATALOG[np.random.randint(len(PARTS_CATALOG))]
        maint_logs.append({
            "log_id": f"WO-{log_idx:06d}", "asset_id": asset_id,
            "maintenance_type": "preventive", "failure_mode": None,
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

    base_events = 8 if asset_id in ("Motor-4", "Pump-2", "Compressor-1") else 3
    for _ in range(np.random.poisson(base_events)):
        event_date = fake.date_time_between(start_date=start_date, end_date=end_date)
        mtype = np.random.choice(["corrective", "emergency"], p=[0.7, 0.3])
        failure = np.random.choice(FAILURE_MODES)
        duration = np.random.exponential(scale=6.0 if mtype == "emergency" else 3.0)
        part_name, part_cost = PARTS_CATALOG[np.random.randint(len(PARTS_CATALOG))]
        maint_logs.append({
            "log_id": f"WO-{log_idx:06d}", "asset_id": asset_id,
            "maintenance_type": mtype, "failure_mode": failure,
            "description": f"{mtype.title()} repair: {failure.replace('_', ' ')} on {asset_id}",
            "technician_id": np.random.choice(TECHNICIANS),
            "start_time": event_date,
            "duration_hours": round(float(max(0.5, duration)), 1),
            "parts_replaced": part_name,
            "parts_cost": round(float(part_cost * np.random.uniform(1.0, 2.0)), 2),
            "labor_cost": round(float(max(0.5, duration) * 85), 2),
            "first_time_fix": bool(np.random.random() > (0.4 if mtype == "emergency" else 0.2)),
            "notes": fake.sentence(nb_words=10),
        })
        log_idx += 1

    insp_dates = pd.date_range(start=start_date, end=end_date, freq="7D")
    for d in insp_dates:
        if np.random.random() > 0.6:
            continue
        maint_logs.append({
            "log_id": f"WO-{log_idx:06d}", "asset_id": asset_id,
            "maintenance_type": "inspection", "failure_mode": None,
            "description": f"Routine inspection of {asset_id}",
            "technician_id": np.random.choice(TECHNICIANS),
            "start_time": d + timedelta(hours=int(np.random.randint(6, 18))),
            "duration_hours": round(float(np.random.uniform(0.5, 1.5)), 1),
            "parts_replaced": None, "parts_cost": 0.0,
            "labor_cost": round(float(np.random.uniform(0.5, 1.5) * 85), 2),
            "first_time_fix": True,
            "notes": fake.sentence(nb_words=6),
        })
        log_idx += 1

maint_pdf = pd.DataFrame(maint_logs).sort_values("start_time").reset_index(drop=True)
print(f"  Generated {len(maint_pdf):,} maintenance logs")

# =============================================================================
# SAVE TO VOLUME
# =============================================================================
print(f"\nSaving to {VOLUME_PATH}...")
spark.createDataFrame(sensor_pdf).write.mode("overwrite").parquet(f"{VOLUME_PATH}/sensor_readings")
print(f"  sensor_readings saved")
spark.createDataFrame(maint_pdf).write.mode("overwrite").parquet(f"{VOLUME_PATH}/maintenance_logs")
print(f"  maintenance_logs saved")

# =============================================================================
# VALIDATION
# =============================================================================
print("\n=== VALIDATION ===")
sr = spark.read.parquet(f"{VOLUME_PATH}/sensor_readings")
ml = spark.read.parquet(f"{VOLUME_PATH}/maintenance_logs")
print(f"sensor_readings: {sr.count():,} rows, {len(sr.columns)} columns")
print(f"maintenance_logs: {ml.count():,} rows, {len(ml.columns)} columns")
print("\nDone!")
