import logging
import os
import sys
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

# Add project root to sys.path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.api.routes import router as api_router
from backend.database.connection import init_db
from backend.middleware.cors_logging import RequestLoggingMiddleware, setup_cors

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("backend_server.log", encoding="utf-8")
    ]
)
logger = logging.getLogger("backend_main")

# Initialize database schemas and seeds on startup
logger.info("Initializing database...")
init_db(seed=True)

app = FastAPI(
    title="Smart Energy Management API",
    description="REST backend service for predicts, forecasts, NLP feedback parsing, and equipment states.",
    version="1.0.0"
)

# Set up middleware
setup_cors(app)
app.add_middleware(RequestLoggingMiddleware)

# Include API routes
app.include_router(api_router, prefix="/api/v1")
app.include_router(api_router)

# Global Exception Handlers
@app.exception_handler(ValueError)
async def value_error_handler(request: Request, exc: ValueError):
    logger.error(f"ValueError: {exc} on request {request.url.path}")
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"detail": str(exc)}
    )

@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled Exception: {exc} on request {request.url.path}", exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "An internal server error occurred. Please consult the system logs."}
    )

@app.get("/")
def read_root():
    return {
        "message": "Smart Energy Management Backend API is running.",
        "docs_url": "/docs",
        "health_url": "/health"
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host="0.0.0.0", port=8000, reload=True)
