from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models.enums import SLAStatus, TicketPriority, TicketStatus, UserRole
from app.models.notification import Notification
from app.models.ticket import Ticket
from app.models.user import User
from app.schemas.dashboard import DashboardSummaryResponse, OverdueAlertItem
from app.services.sla_service import compute_sla_remaining_minutes, compute_sla_status

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/summary", response_model=DashboardSummaryResponse)
def get_dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardSummaryResponse:
    """Return role-scoped ticket counts, breakdowns, overdue SLA metrics, and alerts."""
    stmt = select(Ticket)
    if current_user.role == UserRole.EMPLOYEE.value:
        stmt = stmt.where(Ticket.requester_id == current_user.id)
    elif current_user.role == UserRole.SUPPORT_AGENT.value:
        stmt = stmt.where(Ticket.assignee_id == current_user.id)

    tickets = db.scalars(stmt).all()
    now = datetime.now(timezone.utc)

    by_status = {s.value: 0 for s in TicketStatus}
    by_priority = {p.value: 0 for p in TicketPriority}
    overdue_count = 0
    due_soon_count = 0
    unassigned_count = 0
    overdue_alerts: list[OverdueAlertItem] = []

    for ticket in tickets:
        by_status[ticket.status] = by_status.get(ticket.status, 0) + 1
        by_priority[ticket.priority] = by_priority.get(ticket.priority, 0) + 1

        if ticket.assignee_id is None:
            unassigned_count += 1

        sla_status = compute_sla_status(ticket.due_at, ticket.status, ticket.priority, now=now)
        if sla_status == SLAStatus.OVERDUE:
            overdue_count += 1
            overdue_alerts.append(
                OverdueAlertItem(
                    id=ticket.id,
                    ticket_number=ticket.ticket_number,
                    title=ticket.title,
                    priority=ticket.priority,
                    status=ticket.status,
                    sla_status=sla_status,
                    sla_remaining_minutes=compute_sla_remaining_minutes(ticket.due_at, now=now),
                )
            )
        elif sla_status == SLAStatus.DUE_SOON:
            due_soon_count += 1

    overdue_alerts.sort(key=lambda item: item.sla_remaining_minutes)

    unread_notifications = db.scalar(
        select(func.count(Notification.id)).where(
            Notification.user_id == current_user.id,
            Notification.is_read.is_(False),
        )
    ) or 0

    return DashboardSummaryResponse(
        role=UserRole(current_user.role),
        total_tickets=len(tickets),
        unassigned_count=(
            unassigned_count if current_user.role == UserRole.ADMINISTRATOR.value else None
        ),
        overdue_count=overdue_count,
        due_soon_count=due_soon_count,
        unread_notifications_count=unread_notifications,
        by_status=by_status,
        by_priority=by_priority,
        overdue_alerts=overdue_alerts,
    )
