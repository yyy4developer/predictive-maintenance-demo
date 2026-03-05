"""Gold layer: Asset health summary joining sensor stats with maintenance history."""
from pyspark import pipelines as dp
from pyspark.sql import functions as F


@dp.materialized_view(
    name="gold_asset_health",
    comment="Asset health summary: sensor statistics joined with maintenance history and risk scores",
    cluster_by=["asset_id"],
)
def gold_asset_health():
    # Aggregate sensor stats per asset
    sensor_stats = (
        spark.read.table("silver_sensor_readings")
        .groupBy("asset_id", "asset_type", "production_line")
        .agg(
            F.avg("vibration").alias("avg_vibration"),
            F.max("vibration").alias("max_vibration"),
            F.avg("temperature").alias("avg_temperature"),
            F.max("temperature").alias("max_temperature"),
            F.avg("current").alias("avg_current"),
            F.count("*").alias("total_readings"),
            F.sum(F.when(F.col("is_vibration_anomaly"), 1).otherwise(0)).alias("vibration_anomaly_count"),
            F.sum(F.when(F.col("is_temperature_anomaly"), 1).otherwise(0)).alias("temperature_anomaly_count"),
            F.max("timestamp").alias("last_reading_time"),
            # Recent trend: last 24h avg vs overall avg
            F.avg(
                F.when(
                    F.col("timestamp") >= F.date_sub(F.current_timestamp(), 1),
                    F.col("vibration"),
                )
            ).alias("vibration_last_24h"),
            F.avg(
                F.when(
                    F.col("timestamp") >= F.date_sub(F.current_timestamp(), 1),
                    F.col("temperature"),
                )
            ).alias("temperature_last_24h"),
        )
    )

    # Aggregate maintenance stats per asset
    maint_stats = (
        spark.read.table("silver_maintenance_logs")
        .groupBy("asset_id")
        .agg(
            F.count("*").alias("total_work_orders"),
            F.sum(F.when(F.col("maintenance_type") == "emergency", 1).otherwise(0)).alias("emergency_count"),
            F.sum(F.when(F.col("maintenance_type") == "corrective", 1).otherwise(0)).alias("corrective_count"),
            F.sum("total_cost").alias("total_maintenance_cost"),
            F.avg("duration_hours").alias("avg_repair_duration"),
            F.avg(F.when(F.col("first_time_fix"), 1).otherwise(0)).alias("first_time_fix_rate"),
            F.max("start_time").alias("last_maintenance_date"),
            F.collect_set("failure_mode").alias("failure_modes"),
        )
    )

    # Join and compute health score
    return (
        sensor_stats.join(maint_stats, on="asset_id", how="left")
        .withColumn(
            "anomaly_rate",
            (F.col("vibration_anomaly_count") + F.col("temperature_anomaly_count"))
            / F.col("total_readings"),
        )
        .withColumn(
            "health_score",
            F.greatest(
                F.lit(0.0),
                F.least(
                    F.lit(100.0),
                    F.lit(100.0)
                    - (F.col("anomaly_rate") * 200)
                    - (F.coalesce(F.col("emergency_count"), F.lit(0)) * 5)
                    - (F.coalesce(F.col("corrective_count"), F.lit(0)) * 2),
                ),
            ),
        )
        .withColumn(
            "risk_level",
            F.when(F.col("health_score") < 40, "critical")
            .when(F.col("health_score") < 60, "high")
            .when(F.col("health_score") < 80, "medium")
            .otherwise("low"),
        )
    )
