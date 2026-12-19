import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.core.detection_config import DETECTION_JOB_MAX_ATTEMPTS
from app.models.detection_job import DetectionJob
from app.models.event import Event
from app.schemas.event import EventCreate, EventResponse

router = APIRouter(prefix="/events", tags=["events"])
logger = logging.getLogger(__name__)


def _raise_database_error(db: Session) -> None:
    try:
        db.rollback()
    except SQLAlchemyError:
        logger.exception("Event query rollback failed")
    logger.exception("Event query failed")
    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Unable to retrieve events.",
    ) from None


@router.get("", response_model=list[EventResponse])
def list_events(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
    severity: str | None = None,
    source: str | None = None,
    event_type: str | None = None,
    event_outcome: Literal["success", "failure"] | None = None,
    db: Session = Depends(get_db),
) -> list[Event]:
    try:
        query = db.query(Event)
        if severity is not None:
            query = query.filter(Event.severity == severity)
        if source is not None:
            query = query.filter(Event.source == source)
        if event_type is not None:
            query = query.filter(Event.event_type == event_type)
        if event_outcome is not None:
            query = query.filter(Event.event_outcome == event_outcome)
        return (
            query.order_by(Event.created_at.desc(), Event.id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )
    except SQLAlchemyError:
        _raise_database_error(db)


@router.post("", response_model=EventResponse, status_code=status.HTTP_201_CREATED)
def create_event(event_data: EventCreate, db: Session = Depends(get_db)) -> EventResponse:
    try:
        with db.begin():
            event = Event(**event_data.model_dump())
            db.add(event)
            db.flush()
            db.add(
                DetectionJob(
                    event_id=event.id,
                    status="pending",
                    max_attempts=DETECTION_JOB_MAX_ATTEMPTS,
                )
            )
            response = EventResponse.model_validate(event)
    except Exception:
        logger.exception("Event or detection job creation failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to save event.",
        ) from None

    return response
