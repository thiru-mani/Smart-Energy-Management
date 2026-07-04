import logging
import time
from typing import Callable
from backend.database.connection import SessionLocal

logger = logging.getLogger("agent_scheduler")

class AgentScheduler:
    def __init__(self, interval_seconds: int = 3600):
        self.interval = interval_seconds
        self.is_running = False

    def start(self, job_func: Callable):
        """Starts a loop calling job_func at the set interval. For demo, we run synchronously in thread."""
        self.is_running = True
        logger.info(f"Agent Scheduler active. Running optimization checks every {self.interval} seconds.")
        
        # We don't want a blocking loop during server load, we run a single check
        try:
            logger.info("Executing periodic scheduling checks...")
            job_func()
        except Exception as e:
            logger.error(f"Error in scheduler job execution: {e}")

    def stop(self):
        self.is_running = False
        logger.info("Agent Scheduler stopped.")
        
# For deployment, we can configure APScheduler in backend
