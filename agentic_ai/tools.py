import os
import sys
import logging
from typing import Dict, Any, List

# Add project root to sys.path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.database.connection import SessionLocal
from backend.services.services import EnergyService, NlpService
from backend.repositories.repositories import AlertRepository, BuildingRepository, EnergyRepository
from backend.models.models import Alert
from slm.slm_assistant import SLMAssistant

logger = logging.getLogger("agent_tools")

class AgentTools:
    def __init__(self):
        self.slm = SLMAssistant()

    def query_ml_prediction(self, building_id: int, temp: float, humidity: float, occupancy: int, is_holiday: int, hvac: int, lights: int) -> float:
        """Query Scikit-Learn pipeline to predict energy demand."""
        db = SessionLocal()
        try:
            service = EnergyService(db)
            return service.predict_consumption(building_id, temp, humidity, occupancy, is_holiday, hvac, lights)
        finally:
            db.close()

    def query_lstm_forecast(self, building_id: int, hours: int = 24) -> List[Dict[str, Any]]:
        """Query LSTM pipeline for forecasting."""
        db = SessionLocal()
        try:
            service = EnergyService(db)
            return service.forecast_consumption(building_id, hours)
        finally:
            db.close()

    def run_nlp_text_mining(self, text: str) -> Dict[str, Any]:
        """Query NLP pipeline for sentiment and keywords."""
        from nlp.nlp_pipeline import NLPPipeline
        pipeline = NLPPipeline()
        sentiment = pipeline.analyze_sentiment(text)
        keywords = pipeline.extract_keywords(text)
        entities = pipeline.extract_entities(text)
        return {
            "sentiment": sentiment["sentiment"],
            "keywords": keywords,
            "entities": entities
        }

    def query_slm(self, prompt: str, context: str = "") -> str:
        """Call SLM Co-pilot for advice."""
        return self.slm.ask(prompt, context)

    def trigger_db_alert(self, building_id: int, alert_type: str, message: str, severity: str = "Medium"):
        """Raise an active alert in the system database."""
        db = SessionLocal()
        try:
            repo = AlertRepository(db)
            alert = Alert(
                building_id=building_id,
                alert_type=alert_type,
                message=message,
                severity=severity,
                status="Active"
            )
            repo.create(alert)
            logger.info(f"Database Alert Triggered: [{severity}] {alert_type} - {message}")
        finally:
            db.close()

    def fetch_building_parameters(self, building_id: int) -> Dict[str, Any]:
        """Fetch building constraints from relational database."""
        db = SessionLocal()
        try:
            repo = BuildingRepository(db)
            building = repo.get_by_id(building_id)
            if building:
                return {
                    "id": building.id,
                    "name": building.name,
                    "type": building.type,
                    "occupancy_max": building.occupancy_max,
                    "temp_target": building.temp_target,
                    "base_load": building.base_load
                }
            return {}
        finally:
            db.close()
