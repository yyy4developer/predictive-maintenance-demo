"""Upload generated data to Unity Catalog Volume on Databricks.

This script is designed to run on a Databricks cluster where `spark` is available.
"""
from predictive_maintenance.simulate.generate_sensor_data import generate_sensor_readings, CATALOG, SCHEMA
from predictive_maintenance.simulate.generate_maintenance_logs import generate_maintenance_logs


VOLUME_PATH = f"/Volumes/{CATALOG}/{SCHEMA}/raw_data"


def upload_all():
    """Generate and upload all datasets to UC Volume."""
    from pyspark.sql import SparkSession
    spark = SparkSession.builder.getOrCreate()

    # Create infrastructure
    print(f"Creating catalog/schema/volume if needed...")
    spark.sql(f"CREATE CATALOG IF NOT EXISTS {CATALOG}")
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{SCHEMA}")
    spark.sql(f"CREATE VOLUME IF NOT EXISTS {CATALOG}.{SCHEMA}.raw_data")

    # Generate sensor readings
    print("Generating sensor readings...")
    sensor_df = generate_sensor_readings()
    print(f"  {len(sensor_df):,} rows")
    spark.createDataFrame(sensor_df).write.mode("overwrite").parquet(f"{VOLUME_PATH}/sensor_readings")
    print(f"  Saved to {VOLUME_PATH}/sensor_readings")

    # Generate maintenance logs
    print("Generating maintenance logs...")
    maint_df = generate_maintenance_logs()
    print(f"  {len(maint_df):,} rows")
    spark.createDataFrame(maint_df).write.mode("overwrite").parquet(f"{VOLUME_PATH}/maintenance_logs")
    print(f"  Saved to {VOLUME_PATH}/maintenance_logs")

    print("\nDone! All data uploaded to Volume.")


def main():
    upload_all()


if __name__ == "__main__":
    main()
