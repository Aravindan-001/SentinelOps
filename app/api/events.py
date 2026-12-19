import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.core.detection_config import DETECTION_JOB_MAX_ATTEMPTS
from app.models.detection_job import DetectionJob
from app.models.event import Event
from app.schemas.event import EventCreate, EventResponse

router = APIRouter(prefix="/events", tags=["events"])
logger = logging.getLogger(__name__)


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
