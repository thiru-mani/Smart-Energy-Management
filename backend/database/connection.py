import logging
from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from backend.utils import config

logger = logging.getLogger("database_connection")

DATABASE_URL = config.DATABASE_URL
engine = None
SessionLocal = None
Base = declarative_base()

# Attempt to connect to MySQL database
try:
    if DATABASE_URL.startswith("mysql"):
        # Configure pymysql connection pool
        engine = create_engine(
            DATABASE_URL,
            pool_recycle=3600,
            pool_pre_ping=True
        )
        # Test connection
        connection = engine.connect()
        connection.close()
        logger.info("Successfully connected to MySQL database.")
    else:
        # SQLite
        engine = create_engine(
            DATABASE_URL,
            connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
        )
        logger.info("Using SQLite database.")
except Exception as e:
    logger.warning(f"MySQL connection failed: {e}. Falling back to SQLite database at sqlite:///./energy.db")
    DATABASE_URL = "sqlite:///./energy.db"
    engine = create_engine(
        DATABASE_URL,
        connect_args={"check_same_thread": False}
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db():
    """FastAPI Dependency for database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def init_db(seed: bool = True):
    """Creates tables if they don't exist and seeds default values."""
    # Import models here to register them with Base.metadata
    from backend.models.models import User, Building, Floor, Room, Sensor, SensorReading, Weather, Occupancy, HVACSystem, LightingSystem, EnergyConsumption, EnergyPrediction, MaintenanceLog, Feedback, Alert, Report, AuditLog
    
    # Create all tables
    Base.metadata.create_all(bind=engine)
    logger.info("Database tables created.")
    
    if seed:
        db = SessionLocal()
        try:
            # Check if buildings table is seeded
            if db.query(Building).count() == 0:
                logger.info("Seeding building metadata...")
                from dataset.synthetic_generator import BUILDING_PROFILES
                # Insert buildings
                buildings_dict = {}
                for b_id, profile in BUILDING_PROFILES.items():
                    building = Building(
                        id=b_id,
                        name=profile["name"],
                        type=profile["type"],
                        base_load=profile["base_load"],
                        occupancy_max=profile["occupancy_max"],
                        temp_target=profile["temp_target"],
                        area_sqft=20000.0 * b_id,
                        address=f"{100 * b_id} Commercial Rd"
                    )
                    db.add(building)
                    buildings_dict[b_id] = building
                db.commit()
                
                # Seed default HVAC and Lighting states
                for b_id in BUILDING_PROFILES.keys():
                    hvac = HVACSystem(
                        building_id=b_id,
                        status="on" if b_id != 4 else "off",
                        target_temperature=BUILDING_PROFILES[b_id]["temp_target"],
                        mode="eco" if b_id == 4 else "cooling",
                        current_temperature=BUILDING_PROFILES[b_id]["temp_target"] + 1.2
                    )
                    lighting = LightingSystem(
                        building_id=b_id,
                        status="on" if b_id != 4 else "off",
                        brightness_pct=80 if b_id != 4 else 0,
                        schedule_mode="auto"
                    )
                    db.add(hvac)
                    db.add(lighting)
                db.commit()
                
            # Seed default admin user if none exists
            if db.query(User).count() == 0:
                logger.info("Seeding default users...")
                from backend.auth import auth_handler
                hashed_pw = auth_handler.get_password_hash("password123")
                admin = User(username="admin", email="admin@smartenergy.com", hashed_password=hashed_pw, role="Admin")
                manager = User(username="manager", email="manager@smartenergy.com", hashed_password=hashed_pw, role="Building Manager")
                engineer = User(username="engineer", email="engineer@smartenergy.com", hashed_password=hashed_pw, role="Maintenance Engineer")
                viewer = User(username="viewer", email="viewer@smartenergy.com", hashed_password=hashed_pw, role="Viewer")
                db.add(admin)
                db.add(manager)
                db.add(engineer)
                db.add(viewer)
                db.commit()
                
            logger.info("Database seeding checked and completed.")
        except Exception as e:
            db.rollback()
            logger.error(f"Error seeding database: {e}")
        finally:
            db.close()
