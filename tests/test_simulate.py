"""Tests for mock data generation."""
import pandas as pd
import pytest

from predictive_maintenance.simulate.generate_sensor_data import generate_sensor_readings, DEGRADING_ASSETS
from predictive_maintenance.simulate.generate_maintenance_logs import generate_maintenance_logs


class TestSensorReadings:
    def test_schema(self):
        df = generate_sensor_readings(num_days=1, interval_minutes=60)
        expected = {"timestamp", "asset_id", "asset_type", "production_line",
                    "vibration", "temperature", "pressure", "current", "sensor_status"}
        assert expected == set(df.columns)

    def test_value_ranges(self):
        df = generate_sensor_readings(num_days=1, interval_minutes=60)
        assert (df["vibration"] >= 0).all()
        assert (df["vibration"] <= 50).all()
        assert (df["temperature"] >= 0).all()
        assert (df["temperature"] <= 200).all()
        assert (df["current"] >= 0).all()

    def test_all_assets_present(self):
        df = generate_sensor_readings(num_days=1, interval_minutes=60)
        assert df["asset_id"].nunique() == 14

    def test_degradation_pattern(self):
        """Motor-4 should show increasing vibration in last 2 days."""
        df = generate_sensor_readings(num_days=5, interval_minutes=30)
        motor4 = df[df["asset_id"] == "Motor-4"].sort_values("timestamp")
        early = motor4.head(len(motor4) // 3)["vibration"].mean()
        late = motor4.tail(len(motor4) // 3)["vibration"].mean()
        assert late > early, f"Motor-4 vibration should increase: early={early:.2f}, late={late:.2f}"

    def test_sensor_status_values(self):
        df = generate_sensor_readings(num_days=1, interval_minutes=60)
        valid = {"normal", "warning", "critical"}
        assert set(df["sensor_status"].unique()).issubset(valid)

    def test_reproducibility(self):
        df1 = generate_sensor_readings(num_days=1, interval_minutes=60, seed=42)
        df2 = generate_sensor_readings(num_days=1, interval_minutes=60, seed=42)
        pd.testing.assert_frame_equal(df1, df2)

    def test_custom_assets(self):
        assets = [{"asset_id": "TestMotor-1", "type": "motor", "line": "TestLine"}]
        df = generate_sensor_readings(assets=assets, num_days=1, interval_minutes=60, degrading_assets={})
        assert df["asset_id"].unique().tolist() == ["TestMotor-1"]


class TestMaintenanceLogs:
    def test_schema(self):
        df = generate_maintenance_logs(num_days=30)
        expected = {"log_id", "asset_id", "maintenance_type", "failure_mode",
                    "description", "technician_id", "start_time", "duration_hours",
                    "parts_replaced", "parts_cost", "labor_cost", "first_time_fix", "notes"}
        assert expected == set(df.columns)

    def test_all_assets_present(self):
        df = generate_maintenance_logs(num_days=60)
        assert df["asset_id"].nunique() == 14

    def test_maintenance_types(self):
        df = generate_maintenance_logs(num_days=60)
        valid = {"preventive", "corrective", "emergency", "inspection"}
        assert set(df["maintenance_type"].unique()).issubset(valid)

    def test_degrading_assets_have_more_events(self):
        df = generate_maintenance_logs(num_days=180)
        degrading = df[df["asset_id"].isin(["Motor-4", "Pump-2", "Compressor-1"])]
        normal = df[~df["asset_id"].isin(["Motor-4", "Pump-2", "Compressor-1"])]
        deg_per_asset = len(degrading) / 3
        norm_per_asset = len(normal) / 11
        assert deg_per_asset > norm_per_asset, "Degrading assets should have more maintenance events"

    def test_costs_positive(self):
        df = generate_maintenance_logs(num_days=30)
        assert (df["parts_cost"] >= 0).all()
        assert (df["labor_cost"] >= 0).all()
        assert (df["duration_hours"] > 0).all()

    def test_unique_log_ids(self):
        df = generate_maintenance_logs(num_days=60)
        assert df["log_id"].is_unique

    def test_reproducibility(self):
        df1 = generate_maintenance_logs(num_days=30, seed=42)
        df2 = generate_maintenance_logs(num_days=30, seed=42)
        pd.testing.assert_frame_equal(df1, df2)
