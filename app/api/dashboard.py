import logging
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import Date, cast, func, literal_column
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.core.detection_engine import ACTIVE_INCIDENT_STATUSES
from app.models.event import Event
from app.models.incident import Incident
from app.schemas.dashboard import DashboardSummaryResponse, EventActivityPoint

router = APIRouter(prefix="/dashboard", tags=["dashboard"])
logger = logging.getLogger(__name__)
RECENT_ACTIVITY_DAYS = 7


def _activity_date(value: date | datetime | str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(value)


def _raise_database_error(db: Session) -> None:
    try:
        db.rollback()
    except SQLAlchemyError:
        logger.exception("Dashboard query rollback failed")
    logger.exception("Dashboard summary query failed")
    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Unable to retrieve dashboard summary.",
    ) from None


@router.get("/summary", response_model=DashboardSummaryResponse)
def get_dashboard_summary(
    db: Session = Depends(get_db),
) -> DashboardSummaryResponse:
    now = datetime.now(timezone.utc)
    today = now.date()
    first_day = today - timedelta(days=RECENT_ACTIVITY_DAYS - 1)
    activity_start = datetime.combine(
        first_day,
        datetime.min.time(),
        tzinfo=timezone.utc,
    )

    try:
        total_events = db.query(func.count(Event.id)).scalar() or 0
        total_incidents = db.query(func.count(Incident.id)).scalar() or 0
        active_incidents = (
            db.query(func.count(Incident.id))
            .filter(Incident.status.in_(ACTIVE_INCIDENT_STATUSES))
            .scalar()
            or 0
        )
        severity_rows = (
            db.query(Incident.severity, func.count(Incident.id))
            .group_by(Incident.severity)
            .all()
        )
        status_rows = (
            db.query(Incident.status, func.count(Incident.id))
            .group_by(Incident.status)
            .all()
        )

        if db.get_bind().dialect.name == "postgresql":
            activity_day = cast(
                func.timezone(literal_column("'UTC'"), Event.created_at),
                Date,
            )
        else:
            activity_day = func.date(Event.created_at)
        activity_rows = (
            db.query(activity_day, func.count(Event.id))
            .filter(
                Event.created_at >= activity_start,
                Event.created_at <= now,
            )
            .group_by(activity_day)
            .all()
        )
    except SQLAlchemyError:
        _raise_database_error(db)

    activity_counts = {
        _activity_date(day): count
        for day, count in activity_rows
    }
    recent_event_activity = [
        EventActivityPoint(
            date=first_day + timedelta(days=offset),
            count=activity_counts.get(first_day + timedelta(days=offset), 0),
        )
        for offset in range(RECENT_ACTIVITY_DAYS)
    ]

    return DashboardSummaryResponse(
        total_events=total_events,
        total_incidents=total_incidents,
        active_incidents=active_incidents,
        incidents_by_severity={
            severity: count for severity, count in severity_rows
        },
        incidents_by_status={
            incident_status: count for incident_status, count in status_rows
        },
        recent_event_activity=recent_event_activity,
    )
