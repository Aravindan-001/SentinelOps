from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class EventCreate(BaseModel):
    source: str = Field(min_length=1, max_length=100)
    event_type: str = Field(min_length=1, max_length=100)
    event_category: str | None = Field(default=None, min_length=1, max_length=50)
    event_action: str | None = Field(default=None, min_length=1, max_length=100)
    event_outcome: Literal["success", "failure"] | None = None
    severity: str = Field(min_length=1, max_length=20)
    message: str = Field(min_length=1)

    @field_validator("event_category", "event_action")
    @classmethod
    def normalize_structured_fields(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized_value = value.strip().lower()
        if not normalized_value:
            raise ValueError("Structured event fields cannot contain only whitespace.")
        return normalized_value

    @model_validator(mode="after")
    def validate_structured_fields(self):
        structured_values = (
            self.event_category,
            self.event_action,
            self.event_outcome,
        )
        if any(value is not None for value in structured_values) and any(
            value is None for value in structured_values
        ):
            raise ValueError(
                "event_category, event_action, and event_outcome must be provided together."
            )
        return self


class EventResponse(EventCreate):
    id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)