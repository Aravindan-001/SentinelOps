from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Sequence

from sqlalchemy.orm import Session

from app.models.event import Event
from app.models.incident import Incident

ACTIVE_INCIDENT_STATUSES = ("open", "acknowledged", "in_progress")


@dataclass(frozen=True)
class DetectionRule:
    rule_id: str
    name: str
    description: str
    event_category: str
    event_action: str
    event_outcome: str
    threshold: int
    time_window_seconds: int
    severity: str
    enabled: bool = True

    def matches(self, event: Event) -> bool:
        return (
            event.event_category == self.event_category
            and event.event_action == self.event_action
            and event.event_outcome == self.event_outcome
        )


FAILED_LOGIN_THRESHOLD_RULE = DetectionRule(
    rule_id="failed_login_threshold",
    name="Failed Login Threshold Rule",
    description="Repeated failed login attempts were detected within five minutes.",
    event_category="authentication",
    event_action="login",
    event_outcome="failure",
    threshold=10,
    time_window_seconds=300,
    severity="high",
)

DETECTION_RULES: tuple[DetectionRule, ...] = (FAILED_LOGIN_THRESHOLD_RULE,)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def evaluate_event(
    event: Event,
    db: Session,
    rules: Sequence[DetectionRule] | None = None,
) -> list[Incident]:
    """Evaluate rules using Event.created_at as the ingestion-time timestamp."""
    if not event.event_category or not event.event_action or not event.event_outcome:
        return []

    evaluated_rules = DETECTION_RULES if rules is None else rules
    created_incidents: list[Incident] = []
    for rule in evaluated_rules:
        if not rule.enabled or not rule.matches(event):
            continue

        now = utc_now()
        cutoff = now - timedelta(seconds=rule.time_window_seconds)
        matching_events = (
            db.query(Event)
            .filter(
                Event.source == event.source,
                Event.event_category == rule.event_category,
                Event.event_action == rule.event_action,
                Event.event_outcome == rule.event_outcome,
                Event.created_at >= cutoff,
                Event.created_at <= now,
            )
            .order_by(Event.created_at.asc(), Event.id.asc())
            .all()
        )

        active_incident = (
            db.query(Incident)
            .filter(
                Incident.detection_rule_id == rule.rule_id,
                Incident.deduplication_key == event.source,
                Incident.status.in_(ACTIVE_INCIDENT_STATUSES),
            )
            .with_for_update()
            .first()
        )
        if active_incident is not None:
            associated_event_ids = {associated.id for associated in active_incident.events}
            active_incident.events.extend(
                matching_event
                for matching_event in matching_events
                if matching_event.id not in associated_event_ids
            )
            continue

        if len(matching_events) < rule.threshold:
            continue

        incident = Incident(
            title=f"{rule.name} detected",
            description=rule.description,
            severity=rule.severity,
            status="open",
            source="detection_engine",
            rule_name=rule.name,
            detection_rule_id=rule.rule_id,
            deduplication_key=event.source,
            events=matching_events,
        )
        db.add(incident)
        db.flush()
        created_incidents.append(incident)

    return created_incidents
