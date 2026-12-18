import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.core.detection_engine import evaluate_event
from app.models.event import Event
from app.schemas.event import EventCreate, EventResponse

router = APIRouter(prefix="/events", tags=["events"])
logger = logging.getLogger(__name__)


@router.post("", response_model=EventResponse, status_code=status.HTTP_201_CREATED)
def create_event(event_data: EventCreate, db: Session = Depends(get_db)) -> Event:
	event = Event(**event_data.model_dump())
	try:
		db.add(event)
		db.flush()
		evaluate_event(event, db)
		db.commit()
		db.refresh(event)
	except Exception:
		logger.exception("Event creation or detection evaluation failed")
		try:
			db.rollback()
		except Exception:
			logger.exception("Event transaction rollback failed")
		raise HTTPException(
			status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
			detail="Unable to save event.",
		) from None

	return event
