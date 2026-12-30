from pydantic import BaseModel, Field

from app.models.enums import SLAStatus, UserRole


class OverdueAlertItem(BaseModel):
    id: int
    ticket_number: str
    title: str
    priority: str
    status: str
    sla_status: SLAStatus
    sla_remaining_minutes: int


class DashboardSummaryResponse(BaseModel):
    role: UserRole
    total_tickets: int
    unassigned_count: int | None = None
    overdue_count: int
    due_soon_count: int
    unread_notifications_count: int
    by_status: dict[str, int] = Field(default_factory=dict)
    by_priority: dict[str, int] = Field(default_factory=dict)
    overdue_alerts: list[OverdueAlertItem] = Field(default_factory=list)
