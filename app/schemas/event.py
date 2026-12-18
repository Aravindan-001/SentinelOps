from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class EventCreate(BaseModel):
    source: str = Field(min_length=1, max_length=100)
    event_type: str = Field(min_length=1, max_length=100)
    severity: str = Field(min_length=1, max_length=20)
    message: str = Field(min_length=1)


class EventResponse(EventCreate):
    id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)