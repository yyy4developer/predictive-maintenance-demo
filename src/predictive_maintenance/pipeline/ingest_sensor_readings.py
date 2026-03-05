"""Bronze layer: Ingest raw sensor readings from UC Volume."""
from pyspark import pipelines as dp
from pyspark.sql.functions import col, current_timestamp

volume_path = spark.conf.get("volume_path", "/Volumes/predictive_maintenance/factory_floor/raw_data")


@dp.table(
    name="bronze_sensor_readings",
    comment="Raw sensor readings ingested from CSV files in UC Volume",
    cluster_by=["asset_id", "timestamp"],
)
@dp.expect_or_drop("valid_timestamp", "timestamp IS NOT NULL")
@dp.expect_or_drop("valid_asset_id", "asset_id IS NOT NULL")
def bronze_sensor_readings():
    return (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "csv")
        .option("cloudFiles.inferColumnTypes", "true")
        .option("header", "true")
        .option("cloudFiles.schemaLocation", f"{volume_path}/_schemas/sensor_readings")
        .load(f"{volume_path}/sensor_readings/")
        .withColumn("_ingested_at", current_timestamp())
    )
