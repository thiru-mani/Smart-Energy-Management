import os
import sys
import json
import logging
import datetime
import pandas as pd
import numpy as np
import joblib
from sqlalchemy.orm import Session
from typing import List, Optional, Dict, Any

# Add project root to sys.path
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from backend.models.models import User, Building, EnergyConsumption, EnergyPrediction, Feedback, Alert, Report, HVACSystem, LightingSystem
from backend.repositories.repositories import UserRepository, BuildingRepository, EnergyRepository, MaintenanceRepository, AlertRepository, FeedbackRepository
from backend.auth import auth_handler
from nlp.nlp_pipeline import NLPPipeline
from slm.slm_assistant import SLMAssistant

logger = logging.getLogger("services")

# Resolve model paths
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ML_MODEL_PATH = os.path.join(PROJECT_ROOT, "models", "best_energy_model.joblib")
PREPROCESSOR_PATH = os.path.join(PROJECT_ROOT, "models", "preprocessor.joblib")

class AuthService:
    def __init__(self, db: Session):
        self.repo = UserRepository(db)

    def register_user(self, username: str, email: str, password: str, role: str) -> User:
        # Check existing
        if self.repo.get_by_username(username):
            raise ValueError("Username already registered.")
        if self.repo.get_by_email(email):
            raise ValueError("Email already registered.")
            
        hashed_password = auth_handler.get_password_hash(password)
        user = User(username=username, email=email, hashed_password=hashed_password, role=role)
        return self.repo.create(user)

    def authenticate_user(self, username: str, password: str) -> User:
        user = self.repo.get_by_username(username)
        if not user or not auth_handler.verify_password(password, user.hashed_password):
            raise ValueError("Invalid username or password.")
        return user

class EnergyService:
    def __init__(self, db: Session):
        self.db = db
        self.energy_repo = EnergyRepository(db)
        self.building_repo = BuildingRepository(db)
        self.model = None
        self.preprocessor = None
        
        # Load ML model and preprocessor
        self._load_ml_model()

    def _load_ml_model(self):
        try:
            if os.path.exists(ML_MODEL_PATH) and os.path.exists(PREPROCESSOR_PATH):
                self.model = joblib.load(ML_MODEL_PATH)
                self.preprocessor = joblib.load(PREPROCESSOR_PATH)
                logger.info("Successfully loaded ML model and preprocessor for API inference.")
            else:
                logger.warning("ML model or preprocessor files not found. Inference will use formula fallback.")
        except Exception as e:
            logger.error(f"Error loading ML model components: {e}")

    def predict_consumption(self, building_id: int, temperature: float, humidity: float, occupancy: int, is_holiday: int, hvac_status: int, lighting_status: int) -> float:
        """Run ML prediction. Falls back to deterministic formulas if files are missing."""
        building = self.building_repo.get_by_id(building_id)
        if not building:
            raise ValueError(f"Building ID {building_id} not found.")
            
        if self.model and self.preprocessor:
            try:
                # Prepare DataFrame
                data = {
                    "timestamp": [datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")],
                    "building_id": [building_id],
                    "building_type": [building.type],
                    "temperature": [temperature],
                    "humidity": [humidity],
                    "occupancy": [occupancy],
                    "is_holiday": [is_holiday],
                    "hvac_status": [hvac_status],
                    "lighting_status": [lighting_status]
                }
                df = pd.DataFrame(data)
                
                # Preprocess & predict
                X = self.preprocessor.transform(df)
                pred = self.model.predict(X)[0]
                return float(max(10.0, pred))
            except Exception as e:
                logger.error(f"Model prediction error: {e}. Falling back to formula.")
                
        # Heuristic fallback
        base = building.base_load
        hvac = abs(temperature - building.temp_target) * 3.5 * (1 + occupancy / building.occupancy_max)
        light = occupancy * 0.15 if lighting_status else occupancy * 0.02
        equip = occupancy * 0.25
        pred = base + hvac + light + equip
        return float(max(10.0, pred))

    def forecast_consumption(self, building_id: int, hours: int = 24) -> List[Dict[str, Any]]:
        """Forecast energy consumption for next N hours."""
        building = self.building_repo.get_by_id(building_id)
        if not building:
            raise ValueError(f"Building ID {building_id} not found.")
            
        forecast_list = []
        base_time = datetime.datetime.utcnow()
        
        # Simulate weather profile for forecast hours
        # Winter: Jan/Dec, Summer: Jun/Jul
        month = base_time.month
        
        for h in range(1, hours + 1):
            future_time = base_time + datetime.timedelta(hours=h)
            hour = future_time.hour
            is_holiday = 1 if (future_time.weekday() >= 5) else 0
            
            # Simple diurnal temp curve
            temp_baseline = 28.0 if month in [6,7,8] else 8.0
            temp = temp_baseline + np.sin((hour - 9) * 2 * np.pi / 24) * 5.0
            
            # Estimate occupancy based on hour and building type
            occupancy = 0
            if building.type == "Office":
                if not is_holiday and 8 <= hour <= 17:
                    occupancy = int(building.occupancy_max * 0.8)
            elif building.type == "Hospital":
                occupancy = int(building.occupancy_max * 0.6)
            else:
                if 9 <= hour <= 20:
                    occupancy = int(building.occupancy_max * 0.5)
                    
            hvac_status = 1 if abs(temp - building.temp_target) > 3.0 and occupancy > 0 else 0
            lighting_status = 1 if occupancy > 0 and (hour < 7 or hour > 18) else 0
            
            pred = self.predict_consumption(
                building_id=building_id,
                temperature=temp,
                humidity=50.0,
                occupancy=occupancy,
                is_holiday=is_holiday,
                hvac_status=hvac_status,
                lighting_status=lighting_status
            )
            
            # Record prediction in DB
            db_pred = EnergyPrediction(
                building_id=building_id,
                timestamp=future_time,
                predicted_kwh=pred,
                model_used="GradientBoosting" if self.model else "HeuristicFormula",
                confidence_interval="95%"
            )
            self.db.add(db_pred)
            
            forecast_list.append({
                "timestamp": future_time,
                "predicted_kwh": round(pred, 2)
            })
            
        self.db.commit()
        return forecast_list

class NlpService:
    def __init__(self, db: Session):
        self.fb_repo = FeedbackRepository(db)
        self.pipeline = NLPPipeline()

    def process_feedback(self, building_id: int, user_id: Optional[int], text: str) -> Feedback:
        """Run text analysis, score, and write feedback to the DB."""
        sentiment_res = self.pipeline.analyze_sentiment(text)
        keywords_res = self.pipeline.extract_keywords(text, top_n=5)
        entities_res = self.pipeline.extract_entities(text)
        
        # Serialize entities
        entities_json = json.dumps([{e['text']: e['label']} for e in entities_res])
        
        fb = Feedback(
            building_id=building_id,
            user_id=user_id,
            feedback_text=text,
            sentiment=sentiment_res["sentiment"],
            keywords=", ".join(keywords_res),
            entities=entities_json
        )
        return self.fb_repo.create(fb)

class DashboardService:
    def __init__(self, db: Session):
        self.db = db
        self.building_repo = BuildingRepository(db)
        self.energy_repo = EnergyRepository(db)
        self.alert_repo = AlertRepository(db)
        self.energy_service = EnergyService(db)

    def get_dashboard_data(self, building_id: int) -> Dict[str, Any]:
        """Aggregate data to form the dashboard payload."""
        building = self.building_repo.get_by_id(building_id)
        if not building:
            raise ValueError(f"Building ID {building_id} not found.")
            
        hvac = self.building_repo.get_hvac_system(building_id)
        lighting = self.building_repo.get_lighting_system(building_id)
        active_alerts = self.alert_repo.get_active(building_id)
        
        # Generate some mock telemetry values for demo
        hour = datetime.datetime.now().hour
        occupancy = int(building.occupancy_max * 0.7) if (8 <= hour <= 18) else int(building.occupancy_max * 0.05)
        if building.type == "Hospital":
            occupancy = int(building.occupancy_max * 0.5)
            
        current_temp = hvac.current_temperature if hvac else 22.0
        current_humidity = 55.0
        
        # Predict next hour usage
        pred_next = self.energy_service.predict_consumption(
            building_id=building_id,
            temperature=current_temp + 2.0, # warmer next hour
            humidity=current_humidity,
            occupancy=occupancy,
            is_holiday=0,
            hvac_status=1 if hvac and hvac.status == "on" else 0,
            lighting_status=1 if lighting and lighting.status == "on" else 0
        )
        
        # Current daily energy consumption sum (mock base + cumulative)
        daily_kwh = building.base_load * 12.0 + occupancy * 0.15 * 8.0
        
        # Savings
        cost_saved = daily_kwh * 0.12 * 0.15 # 15% optimization @ ₹0.12 per kWh
        carbon = daily_kwh * 0.45 * 0.15 # 0.45 kg CO2 per kWh
        
        # Efficiency Score calculation
        eff_score = 92
        if len(active_alerts) > 0:
            eff_score -= len(active_alerts) * 5
        eff_score = max(50, eff_score)
        
        return {
            "building_id": building_id,
            "building_name": building.name,
            "current_occupancy": occupancy,
            "current_temp": round(current_temp, 2),
            "current_humidity": current_humidity,
            "hvac_status": hvac.status if hvac else "off",
            "lighting_status": lighting.status if lighting else "off",
            "today_energy_usage_kwh": round(daily_kwh, 2),
            "predicted_next_hour_kwh": round(pred_next, 2),
            "efficiency_score": eff_score,
            "cost_saved_usd": round(cost_saved, 2),
            "carbon_reduced_kg": round(carbon, 2),
            "recent_alerts": active_alerts[:5]
        }
