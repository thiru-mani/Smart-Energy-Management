import logging
from typing import Dict, Any

logger = logging.getLogger("anomaly_detector")

class AnomalyDetector:
    def __init__(self, deviation_threshold: float = 0.25):
        self.deviation_threshold = deviation_threshold

    def inspect(self, actual_kwh: float, predicted_kwh: float) -> Dict[str, Any]:
        """
        Inspect actual energy consumption vs predicted baseline.
        Returns: {is_anomaly: bool, deviation_pct: float, description: str}
        """
        if predicted_kwh <= 0:
            return {"is_anomaly": False, "deviation_pct": 0.0, "description": "No baseline prediction"}

        deviation = (actual_kwh - predicted_kwh) / predicted_kwh
        
        is_anomaly = False
        description = "Consumption within normal range."
        
        if deviation >= self.deviation_threshold:
            is_anomaly = True
            description = f"Overconsumption detected! Usage is {deviation*100:.1f}% above predicted baseline."
            logger.warning(f"Energy Anomaly: {description}")
        elif deviation <= -self.deviation_threshold:
            # Shutdown or low activity
            description = f"Significant underconsumption detected: {deviation*100:.1f}% below predicted baseline."
            logger.info(f"Energy Anomaly: {description}")

        return {
            "is_anomaly": is_anomaly,
            "deviation_pct": round(deviation * 100, 2),
            "description": description
        }
