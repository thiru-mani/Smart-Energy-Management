import os
import sys
import logging
import uuid
import datetime
from typing import Dict, Any, List

# Add project root to sys.path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agentic_ai.memory import AgentMemory
from agentic_ai.tools import AgentTools
from agentic_ai.anomaly_detector import AnomalyDetector
from agentic_ai.recommendation_engine import RecommendationEngine
from agentic_ai.planner import AgentPlanner
from backend.database.connection import SessionLocal
from backend.models.models import AuditLog, HVACSystem, LightingSystem

logger = logging.getLogger("energy_agent")

class EnergyAgent:
    def __init__(self, human_in_the_loop: bool = True):
        self.memory = AgentMemory()
        self.tools = AgentTools()
        self.detector = AnomalyDetector()
        self.recommender = RecommendationEngine()
        self.planner = AgentPlanner()
        self.human_in_the_loop = human_in_the_loop

    def run_optimization_cycle(self, building_id: int, actual_kwh: float) -> Dict[str, Any]:
        """Runs a complete monitoring, anomaly inspection, and optimization cycle."""
        logger.info(f"--- Starting Agentic Optimization Cycle for Building ID: {building_id} ---")
        
        # 1. Fetch metadata
        meta = self.tools.fetch_building_parameters(building_id)
        if not meta:
            logger.error(f"Could not retrieve building parameters for building {building_id}")
            return {"status": "Error", "message": "Building not found."}
            
        building_name = meta["name"]
        max_occ = meta["occupancy_max"]
        target_temp = meta["temp_target"]
        
        # 2. Simulate current sensor telemetry (in real production, read from DB sensor readings)
        hour = datetime.datetime.now().hour
        occupancy = int(max_occ * 0.7) if (8 <= hour <= 18) else 0
        if meta["type"] == "Hospital":
            occupancy = int(max_occ * 0.5)
            
        temp = target_temp + 1.5 # slightly warmer
        humidity = 55.0
        
        # 3. Query ML baseline model
        predicted_kwh = self.tools.query_ml_prediction(
            building_id=building_id,
            temp=temp,
            humidity=humidity,
            occupancy=occupancy,
            is_holiday=0,
            hvac=1,
            lights=1
        )
        
        # 4. Check anomalies
        anomaly_res = self.detector.inspect(actual_kwh, predicted_kwh)
        is_anomaly = anomaly_res["is_anomaly"]
        
        # 5. Create Planner steps
        plan = self.planner.create_plan(
            building_name=building_name,
            occupancy=occupancy,
            max_occ=max_occ,
            temp=temp,
            target_temp=target_temp,
            is_anomaly=is_anomaly
        )
        
        # Log active plan to memory
        self.memory.store_context("active_plan", plan)
        
        # If anomaly, trigger alerts
        if is_anomaly:
            self.tools.trigger_db_alert(
                building_id=building_id,
                alert_type="Energy Anomaly",
                message=anomaly_res["description"],
                severity="High"
            )
            
        # 6. Generate Recommendations
        recs = self.recommender.generate_recommendations(
            building_id=building_id,
            building_name=building_name,
            occupancy=occupancy,
            max_occ=max_occ,
            temp=temp,
            target_temp=target_temp,
            is_anomaly=is_anomaly
        )
        
        # 7. Action Execution (Human-in-the-loop check)
        execution_status = "Pending Approval"
        decisions_taken = []
        
        for rec in recs:
            rec["id"] = str(uuid.uuid4())[:8]
            rec["timestamp"] = datetime.datetime.utcnow().isoformat()
            
            if self.human_in_the_loop:
                # Stage recommendations in pending memory
                self.memory.stage_for_approval(rec)
            else:
                # Direct override execution
                execution_status = "Executed"
                decision = self._execute_control_override(building_id, rec)
                decisions_taken.append(decision)
                
                # Log audit action
                db = SessionLocal()
                try:
                    audit = AuditLog(
                        user_id=1, # Admin ID
                        action="Agent Override Execution",
                        details=f"Agent override applied for building {building_id}: {rec['action']}"
                    )
                    db.add(audit)
                    db.commit()
                finally:
                    db.close()
                    
        # Log to memory decisions
        summary = {
            "timestamp": datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"),
            "building_id": building_id,
            "building_name": building_name,
            "actual_kwh": actual_kwh,
            "predicted_kwh": round(predicted_kwh, 2),
            "deviation_pct": anomaly_res["deviation_pct"],
            "is_anomaly": is_anomaly,
            "plan": plan,
            "recommendations": recs,
            "execution_status": execution_status,
            "decisions_taken": decisions_taken
        }
        self.memory.log_decision(summary)
        
        return summary

    def _execute_control_override(self, building_id: int, recommendation: Dict[str, Any]) -> Dict[str, Any]:
        """Directly writes state overrides to Relational Database."""
        action = recommendation["action"]
        db = SessionLocal()
        try:
            hvac = db.query(HVACSystem).filter(HVACSystem.building_id == building_id).first()
            lighting = db.query(LightingSystem).filter(LightingSystem.building_id == building_id).first()
            
            changes = {}
            if "Eco Mode" in action:
                if hvac:
                    hvac.status = "off"
                    hvac.mode = "eco"
                if lighting:
                    lighting.status = "off"
                    lighting.brightness_pct = 0
                changes = {"hvac": "eco_mode_off", "lighting": "off"}
            elif "Pre-cool" in action:
                if hvac:
                    hvac.status = "on"
                    hvac.mode = "cooling"
                    hvac.target_temperature = 22.0
                changes = {"hvac_target": 22.0, "hvac_status": "on"}
                
            db.commit()
            logger.info(f"Direct override applied for building {building_id}: {changes}")
            return {"status": "Success", "changes": changes, "action": action}
        except Exception as e:
            db.rollback()
            logger.error(f"Failed to execute control override: {e}")
            return {"status": "Failed", "error": str(e)}
        finally:
            db.close()

if __name__ == "__main__":
    # Test cycle
    agent = EnergyAgent(human_in_the_loop=False)
    # Simulate an anomaly: actual load (220 kWh) is much higher than base (50 kWh)
    res = agent.run_optimization_cycle(1, 220.0)
    print("Agent Cycle Output Summary:")
    import json
    print(json.dumps(res, indent=4, default=str))
