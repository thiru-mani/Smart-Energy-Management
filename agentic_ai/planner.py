import logging
from typing import Dict, Any, List

logger = logging.getLogger("agent_planner")

class AgentPlanner:
    def __init__(self):
        pass

    def create_plan(self, building_name: str, occupancy: int, max_occ: int, temp: float, target_temp: float, is_anomaly: bool) -> List[str]:
        """Constructs a step-by-step checklist of actions to be executed by the agent."""
        plan = []
        plan.append(f"1. Poll telemetry sensors for {building_name}.")
        
        if is_anomaly:
            plan.append("2. Inspect database for active maintenance tickets.")
            plan.append("3. Call Anomaly Detection logs to verify degradation percentage.")
            plan.append("4. Generate corrective damper override recommendations.")
        else:
            plan.append("2. Run baseline prediction to confirm actual load is within standard thresholds.")
            
        # Occupancy checking
        occ_ratio = occupancy / max_occ if max_occ > 0 else 0
        if occ_ratio > 0.8:
            plan.append("5. Warning: High Occupancy. Elevate ventilation rates and dim lights to offset heat gain.")
        elif occupancy == 0:
            plan.append("5. Info: Building unoccupied. Prepare setback target scheduling (Eco mode).")

        plan.append("6. Compile optimization reports and stage decisions in memory.")
        return plan
