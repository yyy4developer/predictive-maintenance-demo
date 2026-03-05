"""Silver layer: Cleaned maintenance logs with computed fields."""
from pyspark import pipelines as dp
from pyspark.sql import functions as F


@dp.materialized_view(
    name="silver_maintenance_logs",
    comment="Cleaned maintenance logs with total cost and categorization",
    cluster_by=["asset_id", "start_time"],
)
def silver_maintenance_logs():
    return (
        spark.read.table("bronze_maintenance_logs")
        .filter(F.col("asset_id").isNotNull() & F.col("start_time").isNotNull())
        .withColumn("total_cost", F.col("parts_cost") + F.col("labor_cost"))
        .withColumn("maintenance_date", F.to_date("start_time"))
        .withColumn(
            "severity",
            F.when(F.col("maintenance_type") == "emergency", "critical")
            .when(F.col("maintenance_type") == "corrective", "high")
            .when(F.col("maintenance_type") == "preventive", "medium")
            .otherwise("low"),
        )
    )
