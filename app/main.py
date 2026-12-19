from fastapi import FastAPI, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError

from app.api.dashboard import router as dashboard_router
from app.api.events import router as events_router
from app.api.incidents import router as incidents_router
from app.core.database import check_database_connection

app = FastAPI(
    title="SentinelOps",
    description="Cloud Incident Detection and Response Engine",
    version="0.1.0",
)

app.include_router(events_router, prefix="/api/v1")
app.include_router(incidents_router, prefix="/api/v1")
app.include_router(dashboard_router, prefix="/api/v1")


@app.get("/health")
def health_check():
    try:
        check_database_connection()
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"status": "unhealthy", "database": "unavailable"},
        ) from None

    return {
        "status": "healthy",
        "service": "sentinelops",
        "database": "connected",
    }
