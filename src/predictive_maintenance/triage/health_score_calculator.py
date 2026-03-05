"""Calculate health scores and time-to-failure predictions for assets."""
import math


def calculate_health_score(
    anomaly_rate: float,
    emergency_count: int = 0,
    corrective_count: int = 0,
    vibration_trend: float = 0.0,
    temperature_trend: float = 0.0,
) -> float:
    """Calculate a 0-100 health score for an asset.

    Args:
        anomaly_rate: Fraction of readings that are anomalous (0-1).
        emergency_count: Number of emergency maintenance events.
        corrective_count: Number of corrective maintenance events.
        vibration_trend: Ratio of recent vibration to historical average (>1 = increasing).
        temperature_trend: Ratio of recent temp to historical average (>1 = increasing).

    Returns:
        Health score from 0 (critical) to 100 (healthy).
    """
    score = 100.0

    # Anomaly penalty (up to 40 points)
    score -= min(40.0, anomaly_rate * 200)

    # Maintenance history penalty (up to 30 points)
    score -= min(15.0, emergency_count * 5)
    score -= min(15.0, corrective_count * 2)

    # Trend penalty (up to 30 points)
    if vibration_trend > 1.0:
        score -= min(15.0, (vibration_trend - 1.0) * 30)
    if temperature_trend > 1.0:
        score -= min(15.0, (temperature_trend - 1.0) * 30)

    return max(0.0, min(100.0, score))


def estimate_time_to_failure(
    health_score: float,
    degradation_rate: float = 0.0,
) -> float | None:
    """Estimate hours until asset failure based on health score and degradation rate.

    Args:
        health_score: Current health score (0-100).
        degradation_rate: Rate of health score decline per hour.

    Returns:
        Estimated hours to failure, or None if no degradation detected.
    """
    if degradation_rate <= 0:
        return None

    # Time until score reaches critical threshold (20)
    critical_threshold = 20.0
    if health_score <= critical_threshold:
        return 0.0

    return (health_score - critical_threshold) / degradation_rate


def classify_risk(health_score: float) -> str:
    """Classify risk level based on health score.

    Args:
        health_score: Current health score (0-100).

    Returns:
        Risk level: 'critical', 'high', 'medium', or 'low'.
    """
    if health_score < 40:
        return "critical"
    elif health_score < 60:
        return "high"
    elif health_score < 80:
        return "medium"
    return "low"
