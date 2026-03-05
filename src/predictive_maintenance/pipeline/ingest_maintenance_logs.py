"""Bronze layer: Ingest raw maintenance logs from UC Volume."""
from pyspark import pipelines as dp
from pyspark.sql.functions import current_timestamp

volume_path = spark.conf.get("volume_path", "/Volumes/predictive_maintenance/factory_floor/raw_data")


@dp.table(
    name="bronze_maintenance_logs",
    comment="Raw maintenance work order logs ingested from JSON files in UC Volume",
    cluster_by=["asset_id", "start_time"],
)
@dp.expect_or_drop("valid_log_id", "log_id IS NOT NULL")
@dp.expect_or_drop("valid_asset_id", "asset_id IS NOT NULL")
def bronze_maintenance_logs():
    return (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "json")
        .option("cloudFiles.inferColumnTypes", "true")
        .option("multiLine", "false")
        .option("cloudFiles.schemaLocation", f"{volume_path}/_schemas/maintenance_logs")
        .load(f"{volume_path}/maintenance_logs/")
        .withColumn("_ingested_at", current_timestamp())
    )
