from datetime import date

from pydantic import BaseModel, Field


class EventActivityPoint(BaseModel):
    date: date
    count: int


class DashboardSummaryResponse(BaseModel):
    total_events: int
    total_incidents: int
    active_incidents: int
    incidents_by_severity: dict[str, int]
    incidents_by_status: dict[str, int]
    recent_event_activity: list[EventActivityPoint] = Field(
        description="Daily event totals for the current UTC day and previous six days."
    )
