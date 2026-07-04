import uuid
from typing import Dict, Any, List

class RecommendationEngine:
    def __init__(self):
        pass

    def generate_recommendations(self, building_id: int, building_name: str, occupancy: int, max_occ: int, temp: float, target_temp: float, is_anomaly: bool) -> List[Dict[str, Any]]:
        """Generate actionable energy optimization recommendations."""
        recs = []

        # 1. Check Unoccupied status
        if occupancy == 0:
            recs.append({
                "id": str(uuid.uuid4())[:8],
                "building_id": building_id,
                "building_name": building_name,
                "action": "Set HVAC to Eco Mode & Turn Off Lights",
                "impact": "High energy saving with zero comfort degradation (Building is empty).",
                "est_savings_usd": 45.0,
                "carbon_reduction_kg": 15.0,
                "category": "HVAC & Lighting"
            })

        # 2. Check temperature delta
        temp_delta = temp - target_temp
        if temp_delta >= 3.0:
            recs.append({
                "id": str(uuid.uuid4())[:8],
                "building_id": building_id,
                "building_name": building_name,
                "action": f"Pre-cool HVAC target to {target_temp + 1}°C",
                "impact": "Reduces peak cooling load whilst maintaining occupant comfort.",
                "est_savings_usd": 12.5,
                "carbon_reduction_kg": 4.2,
                "category": "HVAC"
            })

        # 3. Check anomaly status
        if is_anomaly:
            recs.append({
                "id": str(uuid.uuid4())[:8],
                "building_id": building_id,
                "building_name": building_name,
                "action": "Inspect Zone Air Dampers & Fans",
                "impact": "Identifies mechanical failure or damper blockages causing efficiency losses.",
                "est_savings_usd": 30.0,
                "carbon_reduction_kg": 10.0,
                "category": "Maintenance"
            })

        # Default fallback if nothing matches
        if not recs:
            recs.append({
                "id": str(uuid.uuid4())[:8],
                "building_id": building_id,
                "building_name": building_name,
                "action": "Maintain optimal ASHRAE settings",
                "impact": "Continuous monitoring. Currently operating within standard efficiency ranges.",
                "est_savings_usd": 0.0,
                "carbon_reduction_kg": 0.0,
                "category": "Monitoring"
            })

        return recs
