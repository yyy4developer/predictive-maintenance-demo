"""Silver layer: Cleaned sensor readings with rolling statistics and Z-scores."""
from pyspark import pipelines as dp
from pyspark.sql import functions as F
from pyspark.sql.window import Window


@dp.materialized_view(
    name="silver_sensor_readings",
    comment="Cleaned sensor readings with rolling averages and anomaly Z-scores",
    cluster_by=["asset_id", "timestamp"],
)
def silver_sensor_readings():
    # 24-hour rolling window per asset (288 readings at 5-min intervals)
    window_24h = (
        Window.partitionBy("asset_id")
        .orderBy(F.col("timestamp").cast("long"))
        .rangeBetween(-86400, 0)
    )

    return (
        spark.read.table("bronze_sensor_readings")
        .filter(
            F.col("vibration").isNotNull()
            & F.col("temperature").isNotNull()
            & (F.col("vibration") >= 0)
            & (F.col("temperature") >= 0)
        )
        .withColumn("reading_date", F.to_date("timestamp"))
        .withColumn("reading_hour", F.hour("timestamp"))
        # Rolling 24h stats for vibration
        .withColumn("vibration_avg_24h", F.avg("vibration").over(window_24h))
        .withColumn("vibration_std_24h", F.stddev("vibration").over(window_24h))
        .withColumn(
            "vibration_zscore",
            F.when(
                F.col("vibration_std_24h") > 0,
                (F.col("vibration") - F.col("vibration_avg_24h")) / F.col("vibration_std_24h"),
            ).otherwise(0.0),
        )
        # Rolling 24h stats for temperature
        .withColumn("temperature_avg_24h", F.avg("temperature").over(window_24h))
        .withColumn("temperature_std_24h", F.stddev("temperature").over(window_24h))
        .withColumn(
            "temperature_zscore",
            F.when(
                F.col("temperature_std_24h") > 0,
                (F.col("temperature") - F.col("temperature_avg_24h")) / F.col("temperature_std_24h"),
            ).otherwise(0.0),
        )
        # Anomaly flags
        .withColumn(
            "is_vibration_anomaly",
            F.abs(F.col("vibration_zscore")) > 3.0,
        )
        .withColumn(
            "is_temperature_anomaly",
            F.abs(F.col("temperature_zscore")) > 3.0,
        )
    )
