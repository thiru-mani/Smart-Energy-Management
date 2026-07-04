from pydantic import BaseModel, EmailStr, Field
from typing import List, Optional, Dict, Any
from datetime import datetime, date

# 1. User schemas
class UserBase(BaseModel):
    username: str
    email: EmailStr

class UserRegister(UserBase):
    password: str
    role: str = "Viewer" # Admin, Building Manager, Maintenance Engineer, Viewer

class UserLogin(BaseModel):
    username: str
    password: str

class UserOut(UserBase):
    id: int
    role: str
    created_at: datetime

    class Config:
        from_attributes = True

# 2. Token schemas
class Token(BaseModel):
    access_token: str
    token_type: str
    role: str

class TokenData(BaseModel):
    username: Optional[str] = None
    role: Optional[str] = None

# 3. Model Inference schemas
class PredictRequest(BaseModel):
    building_id: int
    temperature: float
    humidity: float
    occupancy: int
    is_holiday: int
    hvac_status: int
    lighting_status: int

class PredictResponse(BaseModel):
    building_id: int
    predicted_kwh: float
    model_used: str
    timestamp: datetime

class ForecastRequest(BaseModel):
    building_id: int
    hours: int = Field(default=24, ge=1, le=168)

class ForecastDataPoint(BaseModel):
    timestamp: datetime
    predicted_kwh: float

class ForecastResponse(BaseModel):
    building_id: int
    forecast: List[ForecastDataPoint]
    model_used: str

# 4. Sensor Data schemas
class SensorDataCreate(BaseModel):
    sensor_id: int
    value: float
    timestamp: Optional[datetime] = None

# 5. Feedback schemas
class FeedbackCreate(BaseModel):
    building_id: int
    feedback_text: str

class FeedbackOut(BaseModel):
    id: int
    building_id: int
    user_id: Optional[int]
    feedback_text: str
    sentiment: str
    keywords: Optional[str]
    entities: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True

# 6. Maintenance schemas
class MaintenanceLogCreate(BaseModel):
    building_id: int
    equipment_type: str
    description: str
    technician_name: Optional[str] = None

class MaintenanceLogOut(BaseModel):
    id: int
    building_id: int
    equipment_type: str
    description: str
    technician_name: Optional[str]
    status: str
    created_at: datetime
    resolved_at: Optional[datetime]

    class Config:
        from_attributes = True

# 7. Alert schemas
class AlertOut(BaseModel):
    id: int
    building_id: int
    alert_type: str
    severity: str
    message: str
    status: str
    created_at: datetime
    resolved_at: Optional[datetime]

    class Config:
        from_attributes = True

# 8. Report schemas
class ReportOut(BaseModel):
    id: int
    building_id: int
    report_type: str
    summary_text: str
    created_at: datetime

    class Config:
        from_attributes = True

# 9. Dashboard data schema
class DashboardDataOut(BaseModel):
    building_id: int
    building_name: str
    current_occupancy: int
    current_temp: float
    current_humidity: float
    hvac_status: str
    lighting_status: str
    today_energy_usage_kwh: float
    predicted_next_hour_kwh: float
    efficiency_score: int
    cost_saved_usd: float
    carbon_reduced_kg: float
    recent_alerts: List[AlertOut]
