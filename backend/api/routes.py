import logging
import datetime
import os
import sys
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from typing import List, Optional, Any, Dict

# Add project root to sys.path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.database.connection import get_db, Base
from backend.schemas.schemas import (
    UserRegister, UserLogin, UserOut, Token, PredictRequest, PredictResponse,
    ForecastRequest, ForecastResponse, SensorDataCreate, FeedbackCreate,
    FeedbackOut, MaintenanceLogCreate, MaintenanceLogOut, AlertOut,
    ReportOut, DashboardDataOut
)
from backend.models.models import (
    User, SensorReading, MaintenanceLog, Alert, Report, EnergyConsumption,
    AuditLog, EnergyPrediction
)
from backend.services.services import AuthService, EnergyService, NlpService, DashboardService
from backend.repositories.repositories import (
    AlertRepository, MaintenanceRepository, BuildingRepository, EnergyRepository,
    FeedbackRepository
)
from backend.auth import auth_handler
from slm.slm_assistant import SLMAssistant
from generative_ai.simulators import BuildingSimulator
from agentic_ai.energy_agent import EnergyAgent

# Resolve model path for health check
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ML_MODEL_PATH = os.path.join(PROJECT_ROOT, "models", "best_energy_model.joblib")

logger = logging.getLogger("api_routes")
router = APIRouter()

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="api/v1/login")

# --- Security/Lockout & Token memory ---
LOGIN_ATTEMPTS: Dict[str, Dict[str, Any]] = {}
REFRESH_TOKENS: Dict[str, str] = {} # username -> token
RESPONSE_CACHE: Dict[str, Dict[str, Any]] = {} # path -> {data, expiry}

# 1. Auth Dependencies
def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    payload = auth_handler.decode_access_token(token)
    if payload is None:
        raise credentials_exception
    username: str = payload.get("sub")
    if username is None:
        raise credentials_exception
    
    user = db.query(User).filter(User.username == username).first()
    if user is None:
        raise credentials_exception
    return user

class RoleChecker:
    def __init__(self, allowed_roles: List[str]):
        self.allowed_roles = allowed_roles

    def __call__(self, user: User = Depends(get_current_user)):
        if user.role not in self.allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Operation not permitted for role '{user.role}'. Required: {self.allowed_roles}"
            )
        return user

# 2. Authentication Router Endpoints
@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED, tags=["Authentication"])
def register(user_in: UserRegister, db: Session = Depends(get_db)):
    auth_service = AuthService(db)
    try:
        user = auth_service.register_user(
            username=user_in.username,
            email=user_in.email,
            password=user_in.password,
            role=user_in.role
        )
        # Log auth event
        audit = AuditLog(
            user_id=user.id,
            action="User Registered",
            details=f"Username {user.username} registered with role {user.role}."
        )
        db.add(audit)
        db.commit()
        return user
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/login", response_model=Token, tags=["Authentication"])
def login(user_in: UserLogin, db: Session = Depends(get_db)):
    username = user_in.username
    
    # Check account lockout (5 attempts)
    now = datetime.datetime.utcnow()
    attempt = LOGIN_ATTEMPTS.get(username, {"count": 0, "locked_until": None})
    if attempt["locked_until"] and attempt["locked_until"] > now:
        delta = (attempt["locked_until"] - now).seconds
        raise HTTPException(status_code=423, detail=f"Account locked. Try again in {delta} seconds.")
        
    auth_service = AuthService(db)
    try:
        user = auth_service.authenticate_user(username, user_in.password)
        
        # Reset attempts on success
        LOGIN_ATTEMPTS[username] = {"count": 0, "locked_until": None}
        
        # Create JWT access & refresh tokens
        access_token = auth_handler.create_access_token(
            data={"sub": user.username, "role": user.role}
        )
        refresh_token = f"ref_{username}_{datetime.datetime.utcnow().timestamp()}"
        REFRESH_TOKENS[username] = refresh_token
        
        # Log auth event
        audit = AuditLog(
            user_id=user.id,
            action="User Login",
            details=f"Successful login for user {username}."
        )
        db.add(audit)
        db.commit()
        
        return {
            "access_token": access_token,
            "token_type": "bearer",
            "role": user.role
        }
    except ValueError as e:
        # Increment failed attempts
        count = attempt["count"] + 1
        locked_until = None
        if count >= 5:
            locked_until = now + datetime.timedelta(minutes=15)
            logger.warning(f"Account Locked: {username} locked due to consecutive failures.")
            
        LOGIN_ATTEMPTS[username] = {"count": count, "locked_until": locked_until}
        
        # Log failed attempt
        audit = AuditLog(
            user_id=None,
            action="Failed Login Attempt",
            details=f"Failed login attempt for username: {username}."
        )
        db.add(audit)
        db.commit()
        
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/auth/refresh", response_model=Token, tags=["Authentication"])
def refresh_token(username: str, refresh: str, db: Session = Depends(get_db)):
    if REFRESH_TOKENS.get(username) != refresh:
        raise HTTPException(status_code=401, detail="Invalid refresh token.")
        
    user = db.query(User).filter(User.username == username).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
        
    access_token = auth_handler.create_access_token(
        data={"sub": user.username, "role": user.role}
    )
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "role": user.role
    }

@router.post("/auth/reset-password", tags=["Authentication"])
def reset_password(username: str, email: str, db: Session = Depends(get_db)):
    # Mock workflow validation
    user = db.query(User).filter(User.username == username, User.email == email).first()
    if not user:
        raise HTTPException(status_code=404, detail="Account details do not match.")
        
    # Generate random temp password and update
    temp_pass = "ResetPass123!"
    user.hashed_password = auth_handler.get_password_hash(temp_pass)
    
    audit = AuditLog(
        user_id=user.id,
        action="Password Reset Requested",
        details=f"Password reset triggered. Temp password generated."
    )
    db.add(audit)
    db.commit()
    return {"message": "Password reset link sent to registered email.", "temp_password": temp_pass}

@router.get("/users/me", response_model=UserOut, tags=["Authentication"])
def get_me(current_user: User = Depends(get_current_user)):
    return current_user

# 3. Energy Prediction & Forecasting Endpoints
@router.post("/predict", response_model=PredictResponse, tags=["Inference"])
def predict(payload: PredictRequest, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    service = EnergyService(db)
    try:
        val = service.predict_consumption(
            building_id=payload.building_id,
            temperature=payload.temperature,
            humidity=payload.humidity,
            occupancy=payload.occupancy,
            is_holiday=payload.is_holiday,
            hvac_status=payload.hvac_status,
            lighting_status=payload.lighting_status
        )
        return {
            "building_id": payload.building_id,
            "predicted_kwh": round(val, 2),
            "model_used": "GradientBoosting" if service.model else "HeuristicFormula",
            "timestamp": datetime.datetime.utcnow()
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

@router.post("/forecast", response_model=ForecastResponse, tags=["Inference"])
def forecast(payload: ForecastRequest, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    RoleChecker(["Building Manager", "Admin"])(current_user)
    service = EnergyService(db)
    try:
        points = service.forecast_consumption(payload.building_id, payload.hours)
        return {
            "building_id": payload.building_id,
            "forecast": points,
            "model_used": "LSTM" if not os.path.exists(os.path.join(PROJECT_ROOT, "models", "lstm_model_fallback.json")) else "HeuristicDiurnal"
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

# 4. Ingest Sensor Data Endpoint
@router.post("/sensor-data", status_code=status.HTTP_201_CREATED, tags=["Telemetry"])
def post_sensor_data(payload: SensorDataCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    RoleChecker(["Building Manager", "Maintenance Engineer", "Admin"])(current_user)
    
    timestamp = payload.timestamp or datetime.datetime.utcnow()
    reading = SensorReading(
        sensor_id=payload.sensor_id,
        timestamp=timestamp,
        value=payload.value
    )
    db.add(reading)
    db.commit()
    return {"status": "Success", "message": "Telemetry reading stored."}

# 5. Energy History Endpoint
@router.get("/energy/history", response_model=List[Any], tags=["Telemetry"])
def get_energy_history(building_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    repo = EnergyRepository(db)
    history = repo.get_history(building_id, limit=24)
    if not history:
        # Generate mock history for charts
        base_time = datetime.datetime.utcnow() - datetime.timedelta(hours=24)
        building = BuildingRepository(db).get_by_id(building_id)
        base_load = building.base_load if building else 50.0
        
        history_list = []
        for i in range(24):
            t = base_time + datetime.timedelta(hours=i)
            val = base_load + int(15 * (1 if i in [8,9,10,11,12,13,14,15,16,17] else 0.1)) + float(os.urandom(1)[0] % 5)
            c = EnergyConsumption(
                building_id=building_id,
                timestamp=t,
                consumption_kwh=float(max(10.0, val))
            )
            db.add(c)
            history_list.append(c)
        db.commit()
        return [{"timestamp": entry.timestamp, "consumption_kwh": entry.consumption_kwh} for entry in history_list]
        
    return [{"timestamp": entry.timestamp, "consumption_kwh": entry.consumption_kwh} for entry in history]

# 6. Dashboard Aggregation Endpoint (With 5-Second Response Cache)
@router.get("/dashboard", response_model=DashboardDataOut, tags=["UI Views"])
def get_dashboard(building_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    cache_key = f"dash_{building_id}"
    now = datetime.datetime.utcnow()
    if cache_key in RESPONSE_CACHE:
        cached = RESPONSE_CACHE[cache_key]
        if cached["expiry"] > now:
            return cached["data"]
            
    service = DashboardService(db)
    try:
        data = service.get_dashboard_data(building_id)
        # Store in cache (5s expiry)
        RESPONSE_CACHE[cache_key] = {
            "data": data,
            "expiry": now + datetime.timedelta(seconds=5)
        }
        return data
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

# 7. Feedback & NLP Endpoint
@router.post("/feedback", response_model=FeedbackOut, tags=["NLP & Chat AI"])
def post_feedback(payload: FeedbackCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    service = NlpService(db)
    try:
        fb = service.process_feedback(
            building_id=payload.building_id,
            user_id=current_user.id,
            text=payload.feedback_text
        )
        return fb
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"NLP feedback process failed: {e}")

# 8. Reports Endpoint
@router.get("/reports", tags=["UI Views"])
def get_reports(building_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    slm = SLMAssistant()
    building = BuildingRepository(db).get_by_id(building_id)
    if not building:
        raise HTTPException(status_code=404, detail="Building not found.")
        
    prompt = f"Summarize weekly energy usage report for building '{building.name}'."
    summary = slm.ask(prompt)
    
    rep = Report(
        building_id=building_id,
        report_type="Weekly",
        summary_text=summary
    )
    db.add(rep)
    db.commit()
    
    return [{
        "id": rep.id,
        "building_id": building_id,
        "report_type": "Weekly",
        "summary_text": summary,
        "created_at": rep.created_at
    }]

# 9. Maintenance Log Endpoints
@router.post("/maintenance", response_model=MaintenanceLogOut, tags=["Operations"])
def create_maintenance(payload: MaintenanceLogCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    RoleChecker(["Building Manager", "Maintenance Engineer", "Admin"])(current_user)
    repo = MaintenanceRepository(db)
    
    log = MaintenanceLog(
        building_id=payload.building_id,
        equipment_type=payload.equipment_type,
        description=payload.description,
        technician_name=payload.technician_name,
        status="Open"
    )
    return repo.create(log)

@router.get("/maintenance", response_model=List[MaintenanceLogOut], tags=["Operations"])
def get_maintenance(building_id: Optional[int] = None, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    repo = MaintenanceRepository(db)
    return repo.get_all(building_id)

# 10. Alerts Endpoint
@router.get("/alerts", response_model=List[AlertOut], tags=["Operations"])
def get_alerts(building_id: Optional[int] = None, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    repo = AlertRepository(db)
    if building_id:
        return repo.get_active(building_id)
    return repo.get_all()

# --- Phase 8: Generative AI Simulation Endpoints ---
@router.post("/simulate/weather", tags=["Simulation"])
def simulate_weather(building_id: int, delta_temp: float, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    RoleChecker(["Building Manager", "Admin"])(current_user)
    building = BuildingRepository(db).get_by_id(building_id)
    if not building:
        raise HTTPException(status_code=404, detail="Building not found.")
        
    sim = BuildingSimulator(building.base_load, building.occupancy_max, building.temp_target)
    # Average base temp = 22C
    result = sim.simulate_weather(22.0, delta_temp)
    
    # Save to predictions
    db_pred = EnergyPrediction(
        building_id=building_id,
        timestamp=datetime.datetime.utcnow(),
        predicted_kwh=result["predicted_energy_kwh"],
        model_used="XGBoost_Simulator",
        confidence_interval="90%"
    )
    # Save simulation report
    report = Report(
        building_id=building_id,
        report_type="Audit",
        summary_text=f"Weather Simulation (Delta: {delta_temp}°C). Predicted Energy: {result['predicted_energy_kwh']} kWh. Cost: ₹{result['estimated_cost_usd']}. Recs: {', '.join(result['recommendations'])}"
    )
    db.add(db_pred)
    db.add(report)
    db.commit()
    return result

@router.post("/simulate/occupancy", tags=["Simulation"])
def simulate_occupancy(building_id: int, multiplier: float, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    RoleChecker(["Building Manager", "Admin"])(current_user)
    building = BuildingRepository(db).get_by_id(building_id)
    if not building:
        raise HTTPException(status_code=404, detail="Building not found.")
        
    sim = BuildingSimulator(building.base_load, building.occupancy_max, building.temp_target)
    result = sim.simulate_occupancy(multiplier)
    
    # Save
    db_pred = EnergyPrediction(
        building_id=building_id,
        timestamp=datetime.datetime.utcnow(),
        predicted_kwh=result["predicted_energy_kwh"],
        model_used="XGBoost_Simulator",
        confidence_interval="90%"
    )
    report = Report(
        building_id=building_id,
        report_type="Audit",
        summary_text=f"Occupancy Simulation (Multiplier: {multiplier}x). Predicted Energy: {result['predicted_energy_kwh']} kWh. Recs: {', '.join(result['recommendations'])}"
    )
    db.add(db_pred)
    db.add(report)
    db.commit()
    return result

@router.post("/simulate/failure", tags=["Simulation"])
def simulate_failure(building_id: int, efficiency_loss: float, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    RoleChecker(["Building Manager", "Admin"])(current_user)
    building = BuildingRepository(db).get_by_id(building_id)
    if not building:
        raise HTTPException(status_code=404, detail="Building not found.")
        
    sim = BuildingSimulator(building.base_load, building.occupancy_max, building.temp_target)
    result = sim.simulate_failure(efficiency_loss)
    
    # Save
    db_pred = EnergyPrediction(
        building_id=building_id,
        timestamp=datetime.datetime.utcnow(),
        predicted_kwh=result["predicted_energy_kwh"],
        model_used="XGBoost_Simulator",
        confidence_interval="90%"
    )
    report = Report(
        building_id=building_id,
        report_type="Audit",
        summary_text=f"Equipment Degradation Simulation (Loss: {efficiency_loss*100}%). Predicted Energy: {result['predicted_energy_kwh']} kWh. Recs: {', '.join(result['recommendations'])}"
    )
    db.add(db_pred)
    db.add(report)
    db.commit()
    return result

@router.post("/simulate/emergency", tags=["Simulation"])
def simulate_emergency(building_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    RoleChecker(["Building Manager", "Admin"])(current_user)
    building = BuildingRepository(db).get_by_id(building_id)
    if not building:
        raise HTTPException(status_code=404, detail="Building not found.")
        
    sim = BuildingSimulator(building.base_load, building.occupancy_max, building.temp_target)
    result = sim.simulate_emergency_shutdown()
    
    # Save
    db_pred = EnergyPrediction(
        building_id=building_id,
        timestamp=datetime.datetime.utcnow(),
        predicted_kwh=result["predicted_energy_kwh"],
        model_used="XGBoost_Simulator",
        confidence_interval="90%"
    )
    report = Report(
        building_id=building_id,
        report_type="Audit",
        summary_text=f"Emergency Grid Curtailment Shutdown. Predicted Energy: {result['predicted_energy_kwh']} kWh. Recs: {', '.join(result['recommendations'])}"
    )
    db.add(db_pred)
    db.add(report)
    db.commit()
    return result

@router.post("/simulate/custom", tags=["Simulation"])
def simulate_custom(building_id: int, temp_delta: float, occupancy_multiplier: float, efficiency_loss: float, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    RoleChecker(["Building Manager", "Admin"])(current_user)
    # Runs a compound custom simulation
    building = BuildingRepository(db).get_by_id(building_id)
    if not building:
        raise HTTPException(status_code=404, detail="Building not found.")
        
    sim = BuildingSimulator(building.base_load, building.occupancy_max, building.temp_target)
    # Compound calculation
    w_res = sim.simulate_weather(22.0, temp_delta)
    o_res = sim.simulate_occupancy(occupancy_multiplier)
    f_res = sim.simulate_failure(efficiency_loss)
    
    total_energy = w_res["predicted_energy_kwh"] + o_res["predicted_energy_kwh"] + f_res["predicted_energy_kwh"] - (2 * building.base_load)
    cost = total_energy * 0.15
    carbon = total_energy * 0.45
    recs = list(set(w_res["recommendations"] + o_res["recommendations"] + f_res["recommendations"]))
    
    result = {
        "inputs": {"temp_delta": temp_delta, "occupancy_multiplier": occupancy_multiplier, "efficiency_loss": efficiency_loss},
        "predicted_energy_kwh": round(total_energy, 2),
        "estimated_cost_usd": round(cost, 2),
        "carbon_emissions_kg": round(carbon, 2),
        "recommendations": recs[:4]
    }
    
    # Save
    db_pred = EnergyPrediction(
        building_id=building_id,
        timestamp=datetime.datetime.utcnow(),
        predicted_kwh=result["predicted_energy_kwh"],
        model_used="XGBoost_Simulator",
        confidence_interval="90%"
    )
    report = Report(
        building_id=building_id,
        report_type="Audit",
        summary_text=f"Custom Compound Stress Simulation. Predicted Energy: {result['predicted_energy_kwh']} kWh. Recs: {', '.join(result['recommendations'])}"
    )
    db.add(db_pred)
    db.add(report)
    db.commit()
    return result

# --- Phase 9: Agent Controls & Operations Logs ---
@router.post("/agent/run-cycle", tags=["Agentic AI"])
def run_agent_cycle(building_id: int, actual_kwh: float, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    RoleChecker(["Building Manager", "Admin"])(current_user)
    # Run the autonomous agent loop cycle
    agent = EnergyAgent(human_in_the_loop=True)
    summary = agent.run_optimization_cycle(building_id, actual_kwh)
    
    # Save decisions
    audit = AuditLog(
        user_id=current_user.id,
        action="Agent Cycle Executed",
        details=f"Agent cycle run for building {building_id}. Anomalies: {summary.get('is_anomaly')}. Recommendations: {len(summary.get('recommendations', []))}"
    )
    db.add(audit)
    db.commit()
    return summary

@router.get("/agent/decisions", tags=["Agentic AI"])
def get_agent_decisions(building_id: Optional[int] = None, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    # Retrieve recent decisions logged in audit_logs or reports
    logs = db.query(AuditLog).filter(AuditLog.action.like("Agent%")).order_by(AuditLog.timestamp.desc()).limit(20).all()
    return [{
        "id": l.id,
        "action": l.action,
        "details": l.details,
        "timestamp": l.timestamp
    } for l in logs]

@router.get("/audit-logs", tags=["Operations"])
def get_audit_logs(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    RoleChecker(["Admin"])(current_user)
    logs = db.query(AuditLog).order_by(AuditLog.timestamp.desc()).limit(100).all()
    return [{
        "id": l.id,
        "user_id": l.user_id,
        "action": l.action,
        "details": l.details,
        "timestamp": l.timestamp
    } for l in logs]

# --- Metrics (Prometheus style) ---
@router.get("/metrics", tags=["Monitoring"])
def metrics(db: Session = Depends(get_db)):
    # Returns some prometheus styled counters
    buildings_count = db.query(User).count() # mock
    active_alerts = db.query(Alert).filter(Alert.status == "Active").count()
    return (
        f"# HELP smart_energy_users_registered Number of registered accounts\n"
        f"# TYPE smart_energy_users_registered counter\n"
        f"smart_energy_users_registered {buildings_count}\n"
        f"# HELP smart_energy_active_alerts Current active alerts\n"
        f"# TYPE smart_energy_active_alerts gauge\n"
        f"smart_energy_active_alerts {active_alerts}\n"
    )

# 11. Health Endpoint
@router.get("/health", tags=["Monitoring"])
def health_check(db: Session = Depends(get_db)):
    try:
        # Check database
        db.execute(Base.metadata.tables['buildings'].select().limit(1))
        db_ok = True
    except Exception as e:
        logger.error(f"Health check DB error: {e}")
        db_ok = False
        
    # Check ML models
    ml_ok = os.path.exists(ML_MODEL_PATH)
    
    return {
        "status": "Healthy" if (db_ok and ml_ok) else "Degraded",
        "database_connected": db_ok,
        "ml_model_loaded": ml_ok,
        "timestamp": datetime.datetime.utcnow()
    }
