from datetime import datetime

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, require_roles
from app.models.enums import TicketCategory, TicketPriority, TicketStatus, UserRole
from app.models.user import User
from app.schemas.comment import CommentCreate, CommentResponse
from app.schemas.ticket import (
    TicketAssignRequest,
    TicketCreate,
    TicketDetailResponse,
    TicketPriorityUpdateRequest,
    TicketStatusUpdateRequest,
    TicketSummaryResponse,
)
from app.services import ticket_service

router = APIRouter(prefix="/api/tickets", tags=["Tickets"])


@router.post("", response_model=TicketDetailResponse, status_code=status.HTTP_201_CREATED)
def create_ticket(
    payload: TicketCreate,
    current_user: User = Depends(require_roles(UserRole.EMPLOYEE)),
    db: Session = Depends(get_db),
) -> TicketDetailResponse:
    """Create a new support ticket (Employee only) and compute SLA deadline."""
    return ticket_service.create_ticket(db, payload, current_user)


@router.get("", response_model=list[TicketSummaryResponse])
def list_tickets(
    status_filter: TicketStatus | None = Query(default=None, alias="status"),
    priority: TicketPriority | None = Query(default=None),
    category: TicketCategory | None = Query(default=None),
    search: str | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    unassigned_only: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TicketSummaryResponse]:
    """List tickets scoped by role with filtering and keyword search."""
    return ticket_service.list_tickets(
        db,
        current_user,
        ticket_status=status_filter,
        priority=priority,
        category=category,
        search=search,
        date_from=date_from,
        date_to=date_to,
        unassigned_only=unassigned_only,
    )


@router.get("/{ticket_id}", response_model=TicketDetailResponse)
def get_ticket(
    ticket_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TicketDetailResponse:
    """Fetch full ticket details, SLA status, comments, and audit event timeline."""
    return ticket_service.get_ticket_detail(db, ticket_id, current_user)


@router.post("/{ticket_id}/assign", response_model=TicketDetailResponse)
def assign_ticket(
    ticket_id: int,
    payload: TicketAssignRequest,
    admin_user: User = Depends(require_roles(UserRole.ADMINISTRATOR)),
    db: Session = Depends(get_db),
) -> TicketDetailResponse:
    """Assign or reassign a ticket to an active Support Agent (Administrator only)."""
    return ticket_service.assign_ticket(db, ticket_id, payload.assignee_id, admin_user)


@router.patch("/{ticket_id}/status", response_model=TicketDetailResponse)
def update_ticket_status(
    ticket_id: int,
    payload: TicketStatusUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TicketDetailResponse:
    """Transition ticket status enforcing workflow state machine and role rules."""
    return ticket_service.update_ticket_status(db, ticket_id, payload.status, current_user)


@router.patch("/{ticket_id}/priority", response_model=TicketDetailResponse)
def update_ticket_priority(
    ticket_id: int,
    payload: TicketPriorityUpdateRequest,
    admin_user: User = Depends(require_roles(UserRole.ADMINISTRATOR)),
    db: Session = Depends(get_db),
) -> TicketDetailResponse:
    """Update ticket priority, recalculate SLA due time, and log PRIORITY_CHANGED (Admin only)."""
    return ticket_service.update_ticket_priority(db, ticket_id, payload.priority, admin_user)


@router.post(
    "/{ticket_id}/comments",
    response_model=CommentResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_comment(
    ticket_id: int,
    payload: CommentCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CommentResponse:
    """Post a comment on an accessible, non-closed ticket."""
    return ticket_service.add_comment(db, ticket_id, payload.body, current_user)
