from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.models.event import Event
from app.models.incident import Incident
from app.schemas.event import EventResponse
from app.schemas.incident import IncidentCreate, IncidentResponse, IncidentUpdate

router = APIRouter(prefix="/incidents", tags=["incidents"])


def _raise_database_error(db: Session) -> None:
    try:
        db.rollback()
    except SQLAlchemyError:
        pass
    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Unable to process incident request.",
    ) from None


def _get_incident_or_404(db: Session, incident_id: int) -> Incident:
    try:
        incident = db.query(Incident).filter(Incident.id == incident_id).first()
    except SQLAlchemyError:
        _raise_database_error(db)

    if incident is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Incident not found.",
        )
    return incident


@router.post(
    "",
    response_model=IncidentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_incident(
    incident_data: IncidentCreate,
    db: Session = Depends(get_db),
) -> Incident:
    try:
        event_ids = list(dict.fromkeys(incident_data.event_ids))
        events_by_id = {}
        if event_ids:
            events = db.query(Event).filter(Event.id.in_(event_ids)).all()
            events_by_id = {event.id: event for event in events}
            if len(events_by_id) != len(event_ids):
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="One or more events were not found.",
                )

        incident = Incident(**incident_data.model_dump(exclude={"event_ids"}))
        incident.events = [events_by_id[event_id] for event_id in event_ids]
        db.add(incident)
        db.commit()
        db.refresh(incident)
    except SQLAlchemyError:
        _raise_database_error(db)

    return incident


@router.get("", response_model=list[IncidentResponse])
def list_incidents(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[Incident]:
    try:
        return (
            db.query(Incident)
            .order_by(Incident.created_at.desc(), Incident.id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )
    except SQLAlchemyError:
        _raise_database_error(db)


@router.get("/{incident_id}", response_model=IncidentResponse)
def get_incident(incident_id: int, db: Session = Depends(get_db)) -> Incident:
    return _get_incident_or_404(db, incident_id)


@router.patch("/{incident_id}", response_model=IncidentResponse)
def update_incident(
    incident_id: int,
    updates: IncidentUpdate,
    db: Session = Depends(get_db),
) -> Incident:
    incident = _get_incident_or_404(db, incident_id)
    try:
        for field_name, value in updates.model_dump(exclude_unset=True).items():
            setattr(incident, field_name, value)
        db.commit()
        db.refresh(incident)
    except SQLAlchemyError:
        _raise_database_error(db)

    return incident


@router.get("/{incident_id}/events", response_model=list[EventResponse])
def list_incident_events(
    incident_id: int,
    db: Session = Depends(get_db),
) -> list[Event]:
    _get_incident_or_404(db, incident_id)
    try:
        return (
            db.query(Event)
            .join(Event.incidents)
            .filter(Incident.id == incident_id)
            .order_by(Event.created_at.desc(), Event.id.desc())
            .all()
        )
    except SQLAlchemyError:
        _raise_database_error(db)
