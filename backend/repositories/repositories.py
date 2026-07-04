from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime
from backend.models.models import User, Building, Floor, Room, Sensor, SensorReading, Weather, Occupancy, HVACSystem, LightingSystem, EnergyConsumption, EnergyPrediction, MaintenanceLog, Feedback, Alert, Report, AuditLog

class UserRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, user_id: int) -> Optional[User]:
        return self.db.query(User).filter(User.id == user_id).first()

    def get_by_username(self, username: str) -> Optional[User]:
        return self.db.query(User).filter(User.username == username).first()

    def get_by_email(self, email: str) -> Optional[User]:
        return self.db.query(User).filter(User.email == email).first()

    def create(self, user: User) -> User:
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user

class BuildingRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_all(self) -> List[Building]:
        return self.db.query(Building).all()

    def get_by_id(self, building_id: int) -> Optional[Building]:
        return self.db.query(Building).filter(Building.id == building_id).first()

    def get_hvac_system(self, building_id: int) -> Optional[HVACSystem]:
        return self.db.query(HVACSystem).filter(HVACSystem.building_id == building_id).first()

    def get_lighting_system(self, building_id: int) -> Optional[LightingSystem]:
        return self.db.query(LightingSystem).filter(LightingSystem.building_id == building_id).first()

    def update_hvac(self, building_id: int, status: str, temp: float, mode: str) -> Optional[HVACSystem]:
        hvac = self.get_hvac_system(building_id)
        if hvac:
            hvac.status = status
            hvac.target_temperature = temp
            hvac.mode = mode
            self.db.commit()
            self.db.refresh(hvac)
        return hvac

    def update_lighting(self, building_id: int, status: str, brightness: int, mode: str) -> Optional[LightingSystem]:
        light = self.get_lighting_system(building_id)
        if light:
            light.status = status
            light.brightness_pct = brightness
            light.schedule_mode = mode
            self.db.commit()
            self.db.refresh(light)
        return light

class EnergyRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_history(self, building_id: int, limit: int = 100) -> List[EnergyConsumption]:
        return self.db.query(EnergyConsumption)\
            .filter(EnergyConsumption.building_id == building_id)\
            .order_by(EnergyConsumption.timestamp.desc())\
            .limit(limit).all()

    def create_consumption(self, entry: EnergyConsumption) -> EnergyConsumption:
        self.db.add(entry)
        self.db.commit()
        self.db.refresh(entry)
        return entry

    def create_prediction(self, pred: EnergyPrediction) -> EnergyPrediction:
        self.db.add(pred)
        self.db.commit()
        self.db.refresh(pred)
        return pred

    def get_predictions_history(self, building_id: int, limit: int = 24) -> List[EnergyPrediction]:
        return self.db.query(EnergyPrediction)\
            .filter(EnergyPrediction.building_id == building_id)\
            .order_by(EnergyPrediction.timestamp.desc())\
            .limit(limit).all()

class MaintenanceRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_all(self, building_id: Optional[int] = None) -> List[MaintenanceLog]:
        query = self.db.query(MaintenanceLog)
        if building_id:
            query = query.filter(MaintenanceLog.building_id == building_id)
        return query.order_by(MaintenanceLog.created_at.desc()).all()

    def create(self, log: MaintenanceLog) -> MaintenanceLog:
        self.db.add(log)
        self.db.commit()
        self.db.refresh(log)
        return log

    def update_status(self, log_id: int, status: str, technician: Optional[str] = None) -> Optional[MaintenanceLog]:
        log = self.db.query(MaintenanceLog).filter(MaintenanceLog.id == log_id).first()
        if log:
            log.status = status
            if technician:
                log.technician_name = technician
            if status == "Resolved":
                log.resolved_at = datetime.utcnow()
            self.db.commit()
            self.db.refresh(log)
        return log

class AlertRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_active(self, building_id: Optional[int] = None) -> List[Alert]:
        query = self.db.query(Alert).filter(Alert.status == "Active")
        if building_id:
            query = query.filter(Alert.building_id == building_id)
        return query.order_by(Alert.created_at.desc()).all()

    def get_all(self) -> List[Alert]:
        return self.db.query(Alert).order_by(Alert.created_at.desc()).all()

    def create(self, alert: Alert) -> Alert:
        self.db.add(alert)
        self.db.commit()
        self.db.refresh(alert)
        return alert

    def resolve(self, alert_id: int) -> Optional[Alert]:
        alert = self.db.query(Alert).filter(Alert.id == alert_id).first()
        if alert:
            alert.status = "Resolved"
            alert.resolved_at = datetime.utcnow()
            self.db.commit()
            self.db.refresh(alert)
        return alert

class FeedbackRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_all(self, building_id: Optional[int] = None) -> List[Feedback]:
        query = self.db.query(Feedback)
        if building_id:
            query = query.filter(Feedback.building_id == building_id)
        return query.order_by(Feedback.created_at.desc()).all()

    def create(self, fb: Feedback) -> Feedback:
        self.db.add(fb)
        self.db.commit()
        self.db.refresh(fb)
        return fb
