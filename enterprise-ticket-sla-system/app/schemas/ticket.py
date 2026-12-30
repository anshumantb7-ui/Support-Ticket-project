from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import (
    SLAStatus,
    TicketCategory,
    TicketEventType,
    TicketPriority,
    TicketStatus,
)
from app.schemas.comment import CommentResponse


class TicketCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=5, max_length=5000)
    category: TicketCategory
    priority: TicketPriority


class TicketAssignRequest(BaseModel):
    assignee_id: int = Field(gt=0)


class TicketStatusUpdateRequest(BaseModel):
    status: TicketStatus


class TicketPriorityUpdateRequest(BaseModel):
    priority: TicketPriority


class TicketUserSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    role: str


class TicketEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ticket_id: int
    actor_id: int
    actor_name: str
    event_type: TicketEventType
    old_value: str | None = None
    new_value: str | None = None
    created_at: datetime


class TicketSummaryResponse(BaseModel):
    id: int
    ticket_number: str
    title: str
    description: str
    category: TicketCategory
    priority: TicketPriority
    status: TicketStatus
    requester_id: int
    requester_name: str
    assignee_id: int | None = None
    assignee_name: str | None = None
    due_at: datetime
    sla_status: SLAStatus
    sla_remaining_minutes: int
    created_at: datetime
    updated_at: datetime


class TicketDetailResponse(TicketSummaryResponse):
    requester: TicketUserSummary
    assignee: TicketUserSummary | None = None
    comments: list[CommentResponse] = Field(default_factory=list)
    events: list[TicketEventResponse] = Field(default_factory=list)
