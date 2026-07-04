import logging
from typing import Dict, Any, List

logger = logging.getLogger("agent_memory")

class AgentMemory:
    """Working memory storage for the Agentic energy manager."""
    def __init__(self):
        self.context: Dict[str, Any] = {}
        self.recent_decisions: List[Dict[str, Any]] = []
        self.pending_approvals: List[Dict[str, Any]] = []
        self.active_overrides: Dict[int, Dict[str, Any]] = {} # building_id -> status

    def store_context(self, key: str, value: Any):
        self.context[key] = value

    def get_context(self, key: str, default: Any = None) -> Any:
        return self.context.get(key, default)

    def log_decision(self, decision: Dict[str, Any]):
        self.recent_decisions.append(decision)
        if len(self.recent_decisions) > 100:
            self.recent_decisions.pop(0)

    def stage_for_approval(self, recommendation: Dict[str, Any]):
        """Stage control actions for Human-in-the-loop validation."""
        self.pending_approvals.append(recommendation)
        logger.info(f"Staged action for human approval: {recommendation['action']}")

    def get_pending(self) -> List[Dict[str, Any]]:
        return self.pending_approvals

    def clear_pending(self, action_id: str):
        self.pending_approvals = [x for x in self.pending_approvals if x.get("id") != action_id]

    def set_override(self, building_id: int, overrides: Dict[str, Any]):
        self.active_overrides[building_id] = overrides

    def get_override(self, building_id: int) -> Dict[str, Any]:
        return self.active_overrides.get(building_id, {})
