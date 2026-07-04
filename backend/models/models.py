from sqlalchemy import Column, Integer, BigInteger, String, Float, Double, Boolean, Enum, ForeignKey, Date, DateTime, JSON, Text
from sqlalchemy.orm import relationship
import datetime
from backend.database.connection import Base

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(100), unique=True, nullable=False, index=True)
    email = Column(String(150), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    role = Column(Enum('Admin', 'Building Manager', 'Maintenance Engineer', 'Viewer', name='user_roles'), nullable=False, default='Viewer')
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    # Relationships
    feedbacks = relationship("Feedback", back_populates="user")
    audit_logs = relationship("AuditLog", back_populates="user")

class Building(Base):
    __tablename__ = "buildings"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(150), nullable=False)
    type = Column(String(100), nullable=False)
    base_load = Column(Float, nullable=False)
    occupancy_max = Column(Integer, nullable=False)
    temp_target = Column(Float, nullable=False, default=21.0)
    area_sqft = Column(Float, nullable=False)
    address = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    # Relationships
    floors = relationship("Floor", back_populates="building", cascade="all, delete-orphan")
    hvac = relationship("HVACSystem", uselist=False, back_populates="building", cascade="all, delete-orphan")
    lighting = relationship("LightingSystem", uselist=False, back_populates="building", cascade="all, delete-orphan")
    energy_consumptions = relationship("EnergyConsumption", back_populates="building", cascade="all, delete-orphan")
    energy_predictions = relationship("EnergyPrediction", back_populates="building", cascade="all, delete-orphan")
    maintenance_logs = relationship("MaintenanceLog", back_populates="building", cascade="all, delete-orphan")
    feedbacks = relationship("Feedback", back_populates="building", cascade="all, delete-orphan")
    alerts = relationship("Alert", back_populates="building", cascade="all, delete-orphan")
    reports = relationship("Report", back_populates="building", cascade="all, delete-orphan")

class Floor(Base):
    __tablename__ = "floors"
    id = Column(Integer, primary_key=True, index=True)
    building_id = Column(Integer, ForeignKey("buildings.id", ondelete="CASCADE"), nullable=False)
    floor_number = Column(Integer, nullable=False)
    area_sqft = Column(Float, nullable=False)

    # Relationships
    building = relationship("Building", back_populates="floors")
    rooms = relationship("Room", back_populates="floor", cascade="all, delete-orphan")

class Room(Base):
    __tablename__ = "rooms"
    id = Column(Integer, primary_key=True, index=True)
    floor_id = Column(Integer, ForeignKey("floors.id", ondelete="CASCADE"), nullable=False)
    room_number = Column(String(50), nullable=False)
    name = Column(String(100), nullable=True)
    max_occupancy = Column(Integer, nullable=False)

    # Relationships
    floor = relationship("Floor", back_populates="rooms")
    sensors = relationship("Sensor", back_populates="room", cascade="all, delete-orphan")

class Sensor(Base):
    __tablename__ = "sensors"
    id = Column(Integer, primary_key=True, index=True)
    room_id = Column(Integer, ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    sensor_type = Column(Enum('temperature', 'humidity', 'occupancy', 'co2', 'energy', 'light', name='sensor_types'), nullable=False)
    status = Column(Enum('active', 'inactive', 'maintenance', name='sensor_statuses'), nullable=False, default='active')
    install_date = Column(Date, nullable=True)

    # Relationships
    room = relationship("Room", back_populates="sensors")
    readings = relationship("SensorReading", back_populates="sensor", cascade="all, delete-orphan")

class SensorReading(Base):
    __tablename__ = "sensor_readings"
    id = Column(Integer, primary_key=True, index=True)
    sensor_id = Column(Integer, ForeignKey("sensors.id", ondelete="CASCADE"), nullable=False)
    timestamp = Column(DateTime, nullable=False, index=True)
    value = Column(Float, nullable=False)

    # Relationships
    sensor = relationship("Sensor", back_populates="readings")

class Weather(Base):
    __tablename__ = "weather"
    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime, nullable=False, unique=True, index=True)
    temperature = Column(Float, nullable=False)
    humidity = Column(Float, nullable=False)
    wind_speed = Column(Float, nullable=False)
    condition_text = Column(String(100), nullable=True)

class Occupancy(Base):
    __tablename__ = "occupancy"
    id = Column(Integer, primary_key=True, index=True)
    building_id = Column(Integer, ForeignKey("buildings.id", ondelete="CASCADE"), nullable=False)
    room_id = Column(Integer, ForeignKey("rooms.id", ondelete="SET NULL"), nullable=True)
    timestamp = Column(DateTime, nullable=False, index=True)
    count = Column(Integer, nullable=False)

class HVACSystem(Base):
    __tablename__ = "hvac_system"
    id = Column(Integer, primary_key=True, index=True)
    building_id = Column(Integer, ForeignKey("buildings.id", ondelete="CASCADE"), unique=True, nullable=False)
    status = Column(Enum('on', 'off', name='system_status'), nullable=False, default='off')
    target_temperature = Column(Float, nullable=False, default=21.0)
    mode = Column(Enum('heating', 'cooling', 'fan', 'eco', name='hvac_modes'), nullable=False, default='eco')
    current_temperature = Column(Float, nullable=False, default=21.0)
    energy_consumption = Column(Float, nullable=False, default=0.0) # current kW draw
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    # Relationships
    building = relationship("Building", back_populates="hvac")

class LightingSystem(Base):
    __tablename__ = "lighting_system"
    id = Column(Integer, primary_key=True, index=True)
    building_id = Column(Integer, ForeignKey("buildings.id", ondelete="CASCADE"), unique=True, nullable=False)
    status = Column(Enum('on', 'off', name='light_status'), nullable=False, default='off')
    brightness_pct = Column(Integer, nullable=False, default=50)
    schedule_mode = Column(Enum('auto', 'manual', name='schedule_modes'), nullable=False, default='auto')
    energy_consumption = Column(Float, nullable=False, default=0.0) # current kW draw
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    # Relationships
    building = relationship("Building", back_populates="lighting")

class EnergyConsumption(Base):
    __tablename__ = "energy_consumption"
    id = Column(Integer, primary_key=True, index=True)
    building_id = Column(Integer, ForeignKey("buildings.id", ondelete="CASCADE"), nullable=False)
    timestamp = Column(DateTime, nullable=False, index=True)
    consumption_kwh = Column(Float, nullable=False)

    # Relationships
    building = relationship("Building", back_populates="energy_consumptions")

class EnergyPrediction(Base):
    __tablename__ = "energy_predictions"
    id = Column(Integer, primary_key=True, index=True)
    building_id = Column(Integer, ForeignKey("buildings.id", ondelete="CASCADE"), nullable=False)
    timestamp = Column(DateTime, nullable=False, index=True)
    predicted_kwh = Column(Float, nullable=False)
    model_used = Column(String(50), nullable=False)
    confidence_interval = Column(String(50), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    # Relationships
    building = relationship("Building", back_populates="energy_predictions")

class MaintenanceLog(Base):
    __tablename__ = "maintenance_logs"
    id = Column(Integer, primary_key=True, index=True)
    building_id = Column(Integer, ForeignKey("buildings.id", ondelete="CASCADE"), nullable=False)
    equipment_type = Column(String(100), nullable=False)
    description = Column(Text, nullable=False)
    technician_name = Column(String(150), nullable=True)
    status = Column(Enum('Open', 'In Progress', 'Resolved', name='maint_statuses'), nullable=False, default='Open')
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    resolved_at = Column(DateTime, nullable=True)

    # Relationships
    building = relationship("Building", back_populates="maintenance_logs")

class Feedback(Base):
    __tablename__ = "feedback"
    id = Column(Integer, primary_key=True, index=True)
    building_id = Column(Integer, ForeignKey("buildings.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    feedback_text = Column(Text, nullable=False)
    sentiment = Column(Enum('Positive', 'Neutral', 'Negative', name='sentiment_types'), nullable=False, default='Neutral')
    keywords = Column(String(255), nullable=True)
    entities = Column(Text, nullable=True) # JSON dump
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    # Relationships
    building = relationship("Building", back_populates="feedbacks")
    user = relationship("User", back_populates="feedbacks")

class Alert(Base):
    __tablename__ = "alerts"
    id = Column(Integer, primary_key=True, index=True)
    building_id = Column(Integer, ForeignKey("buildings.id", ondelete="CASCADE"), nullable=False)
    alert_type = Column(String(100), nullable=False)
    severity = Column(Enum('Low', 'Medium', 'High', 'Critical', name='alert_severities'), nullable=False, default='Medium')
    message = Column(String(255), nullable=False)
    status = Column(Enum('Active', 'Resolved', name='alert_statuses'), nullable=False, default='Active')
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    resolved_at = Column(DateTime, nullable=True)

    # Relationships
    building = relationship("Building", back_populates="alerts")

class Report(Base):
    __tablename__ = "reports"
    id = Column(Integer, primary_key=True, index=True)
    building_id = Column(Integer, ForeignKey("buildings.id", ondelete="CASCADE"), nullable=False)
    report_type = Column(Enum('Daily', 'Weekly', 'Monthly', 'Audit', name='report_types'), nullable=False)
    summary_text = Column(Text, nullable=False)
    details = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    # Relationships
    building = relationship("Building", back_populates="reports")

class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action = Column(String(255), nullable=False)
    details = Column(Text, nullable=True)
    timestamp = Column(DateTime, default=datetime.datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="audit_logs")
