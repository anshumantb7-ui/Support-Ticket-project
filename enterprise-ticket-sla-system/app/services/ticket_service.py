from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.comment import Comment
from app.models.enums import (
    TicketCategory,
    TicketEventType,
    TicketPriority,
    TicketStatus,
    UserRole,
)
from app.models.ticket import Ticket, ticket_number_seq
from app.models.ticket_event import TicketEvent
from app.models.user import User
from app.schemas.comment import CommentResponse
from app.schemas.ticket import (
    TicketCreate,
    TicketDetailResponse,
    TicketEventResponse,
    TicketSummaryResponse,
    TicketUserSummary,
)
from app.services.audit_service import log_event
from app.services.notification_service import create_notification, notify_ticket_participants
from app.services.sla_service import (
    calculate_due_at,
    compute_sla_remaining_minutes,
    compute_sla_status,
)
from app.services.workflow import ensure_ticket_not_closed, validate_status_transition


def _load_ticket_or_404(db: Session, ticket_id: int, *, with_relations: bool = False) -> Ticket:
    stmt = select(Ticket).where(Ticket.id == ticket_id)
    if with_relations:
        stmt = stmt.options(
            joinedload(Ticket.requester),
            joinedload(Ticket.assignee),
            selectinload(Ticket.comments).joinedload(Comment.author),
            selectinload(Ticket.events).joinedload(TicketEvent.actor),
        )
    else:
        stmt = stmt.options(
            joinedload(Ticket.requester),
            joinedload(Ticket.assignee),
        )

    ticket = db.scalar(stmt)
    if ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticket not found.",
        )
    return ticket


def ensure_ticket_access(ticket: Ticket, user: User) -> None:
    """Enforce record-level RBAC visibility rules (Section 2 & 4.2)."""
    if user.role == UserRole.ADMINISTRATOR.value:
        return
    if user.role == UserRole.EMPLOYEE.value and ticket.requester_id == user.id:
        return
    if user.role == UserRole.SUPPORT_AGENT.value and ticket.assignee_id == user.id:
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You do not have permission to access this ticket.",
    )


def serialize_ticket_summary(ticket: Ticket, now: datetime | None = None) -> TicketSummaryResponse:
    sla_status = compute_sla_status(ticket.due_at, ticket.status, ticket.priority, now=now)
    sla_remaining = compute_sla_remaining_minutes(ticket.due_at, now=now)
    return TicketSummaryResponse(
        id=ticket.id,
        ticket_number=ticket.ticket_number,
        title=ticket.title,
        description=ticket.description,
        category=TicketCategory(ticket.category),
        priority=TicketPriority(ticket.priority),
        status=TicketStatus(ticket.status),
        requester_id=ticket.requester_id,
        requester_name=ticket.requester.name,
        assignee_id=ticket.assignee_id,
        assignee_name=ticket.assignee.name if ticket.assignee else None,
        due_at=ticket.due_at,
        sla_status=sla_status,
        sla_remaining_minutes=sla_remaining,
        created_at=ticket.created_at,
        updated_at=ticket.updated_at,
    )


def serialize_ticket_detail(ticket: Ticket, now: datetime | None = None) -> TicketDetailResponse:
    summary = serialize_ticket_summary(ticket, now=now)
    return TicketDetailResponse(
        **summary.model_dump(),
        requester=TicketUserSummary.model_validate(ticket.requester),
        assignee=TicketUserSummary.model_validate(ticket.assignee) if ticket.assignee else None,
        comments=[
            CommentResponse(
                id=c.id,
                ticket_id=c.ticket_id,
                author_id=c.author_id,
                author_name=c.author.name,
                author_role=c.author.role,
                body=c.body,
                created_at=c.created_at,
            )
            for c in ticket.comments
        ],
        events=[
            TicketEventResponse(
                id=e.id,
                ticket_id=e.ticket_id,
                actor_id=e.actor_id,
                actor_name=e.actor.name,
                event_type=TicketEventType(e.event_type),
                old_value=e.old_value,
                new_value=e.new_value,
                created_at=e.created_at,
            )
            for e in ticket.events
        ],
    )


def create_ticket(db: Session, payload: TicketCreate, requester: User) -> TicketDetailResponse:
    """Create a ticket, generate TCK-XXXX via PG sequence, compute SLA, and log CREATED atomically."""
    now = datetime.now(timezone.utc)
    seq_val = db.execute(select(ticket_number_seq.next_value())).scalar_one()
    ticket_number = f"TCK-{seq_val}"
    due_at = calculate_due_at(payload.priority, created_at=now)

    ticket = Ticket(
        ticket_number=ticket_number,
        title=payload.title.strip(),
        description=payload.description.strip(),
        category=payload.category.value,
        priority=payload.priority.value,
        status=TicketStatus.OPEN.value,
        requester_id=requester.id,
        due_at=due_at,
        created_at=now,
        updated_at=now,
    )
    db.add(ticket)
    db.flush()

    log_event(
        db,
        ticket_id=ticket.id,
        actor_id=requester.id,
        event_type=TicketEventType.CREATED,
        old_value=None,
        new_value=f"{ticket.status} | Priority: {ticket.priority}",
    )

    db.commit()
    reloaded = _load_ticket_or_404(db, ticket.id, with_relations=True)
    return serialize_ticket_detail(reloaded)


def list_tickets(
    db: Session,
    current_user: User,
    *,
    ticket_status: TicketStatus | None = None,
    priority: TicketPriority | None = None,
    category: TicketCategory | None = None,
    search: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    unassigned_only: bool = False,
) -> list[TicketSummaryResponse]:
    """List tickets scoped strictly by role with optional filters and keyword search."""
    stmt = (
        select(Ticket)
        .options(joinedload(Ticket.requester), joinedload(Ticket.assignee))
        .order_by(Ticket.created_at.desc())
    )

    if current_user.role == UserRole.EMPLOYEE.value:
        stmt = stmt.where(Ticket.requester_id == current_user.id)
    elif current_user.role == UserRole.SUPPORT_AGENT.value:
        stmt = stmt.where(Ticket.assignee_id == current_user.id)
    elif unassigned_only:
        stmt = stmt.where(Ticket.assignee_id.is_(None))

    if ticket_status is not None:
        stmt = stmt.where(Ticket.status == ticket_status.value)
    if priority is not None:
        stmt = stmt.where(Ticket.priority == priority.value)
    if category is not None:
        stmt = stmt.where(Ticket.category == category.value)
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Ticket.ticket_number.ilike(pattern),
                Ticket.title.ilike(pattern),
            )
        )
    if date_from is not None:
        stmt = stmt.where(Ticket.created_at >= date_from)
    if date_to is not None:
        stmt = stmt.where(Ticket.created_at <= date_to)

    now = datetime.now(timezone.utc)
    tickets = db.scalars(stmt).all()
    return [serialize_ticket_summary(t, now=now) for t in tickets]


def get_ticket_detail(db: Session, ticket_id: int, current_user: User) -> TicketDetailResponse:
    """Return full ticket detail, comments, timeline, and SLA status after RBAC check."""
    ticket = _load_ticket_or_404(db, ticket_id, with_relations=True)
    ensure_ticket_access(ticket, current_user)
    return serialize_ticket_detail(ticket)


def assign_ticket(
    db: Session,
    ticket_id: int,
    assignee_id: int,
    admin_user: User,
) -> TicketDetailResponse:
    """Assign or reassign a non-closed ticket to an active Support Agent atomically."""
    ticket = _load_ticket_or_404(db, ticket_id)
    ensure_ticket_not_closed(ticket.status)

    agent = db.get(User, assignee_id)
    if agent is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Target user not found.",
        )
    if agent.role != UserRole.SUPPORT_AGENT.value or not agent.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tickets can only be assigned to active Support Agent accounts.",
        )

    old_assignee_name = ticket.assignee.name if ticket.assignee else None
    old_status = ticket.status

    ticket.assignee_id = agent.id
    ticket.updated_at = datetime.now(timezone.utc)

    log_event(
        db,
        ticket_id=ticket.id,
        actor_id=admin_user.id,
        event_type=TicketEventType.ASSIGNED,
        old_value=old_assignee_name,
        new_value=agent.name,
    )

    if old_status in {TicketStatus.OPEN.value, TicketStatus.REOPENED.value}:
        ticket.status = TicketStatus.ASSIGNED.value
        log_event(
            db,
            ticket_id=ticket.id,
            actor_id=admin_user.id,
            event_type=TicketEventType.STATUS_CHANGED,
            old_value=old_status,
            new_value=TicketStatus.ASSIGNED.value,
        )

    create_notification(
        db,
        user_id=agent.id,
        ticket_id=ticket.id,
        message=f"Ticket {ticket.ticket_number} ({ticket.title}) has been assigned to you.",
    )
    if ticket.requester_id != admin_user.id:
        create_notification(
            db,
            user_id=ticket.requester_id,
            ticket_id=ticket.id,
            message=f"Ticket {ticket.ticket_number} was assigned to {agent.name}.",
        )

    db.commit()
    reloaded = _load_ticket_or_404(db, ticket.id, with_relations=True)
    return serialize_ticket_detail(reloaded)


def update_ticket_status(
    db: Session,
    ticket_id: int,
    target_status: TicketStatus,
    current_user: User,
) -> TicketDetailResponse:
    """Enforce order: Auth (401) -> Exists (404) -> Ownership (403) -> Workflow (409/403) -> Atomic DB."""
    ticket = _load_ticket_or_404(db, ticket_id)
    ensure_ticket_access(ticket, current_user)
    validate_status_transition(ticket.status, target_status.value, current_user.role)

    old_status = ticket.status
    ticket.status = target_status.value
    ticket.updated_at = datetime.now(timezone.utc)

    log_event(
        db,
        ticket_id=ticket.id,
        actor_id=current_user.id,
        event_type=TicketEventType.STATUS_CHANGED,
        old_value=old_status,
        new_value=target_status.value,
    )

    notify_ticket_participants(
        db,
        ticket=ticket,
        actor_id=current_user.id,
        message=(
            f"Ticket {ticket.ticket_number} status changed "
            f"from '{old_status}' to '{target_status.value}'."
        ),
    )

    db.commit()
    reloaded = _load_ticket_or_404(db, ticket.id, with_relations=True)
    return serialize_ticket_detail(reloaded)


def update_ticket_priority(
    db: Session,
    ticket_id: int,
    new_priority: TicketPriority,
    admin_user: User,
) -> TicketDetailResponse:
    """Update ticket priority, recalculate SLA due_at, and record PRIORITY_CHANGED atomically."""
    ticket = _load_ticket_or_404(db, ticket_id)
    ensure_ticket_not_closed(ticket.status)

    old_priority = ticket.priority
    if old_priority == new_priority.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ticket priority is already '{old_priority}'.",
        )

    ticket.priority = new_priority.value
    ticket.due_at = calculate_due_at(new_priority, created_at=ticket.created_at)
    ticket.updated_at = datetime.now(timezone.utc)

    log_event(
        db,
        ticket_id=ticket.id,
        actor_id=admin_user.id,
        event_type=TicketEventType.PRIORITY_CHANGED,
        old_value=old_priority,
        new_value=new_priority.value,
    )

    notify_ticket_participants(
        db,
        ticket=ticket,
        actor_id=admin_user.id,
        message=(
            f"Ticket {ticket.ticket_number} priority changed "
            f"from '{old_priority}' to '{new_priority.value}'."
        ),
    )

    db.commit()
    reloaded = _load_ticket_or_404(db, ticket.id, with_relations=True)
    return serialize_ticket_detail(reloaded)


def add_comment(
    db: Session,
    ticket_id: int,
    body: str,
    current_user: User,
) -> CommentResponse:
    """Post a comment on an accessible, non-closed ticket and notify other participants."""
    ticket = _load_ticket_or_404(db, ticket_id)
    ensure_ticket_access(ticket, current_user)
    ensure_ticket_not_closed(ticket.status)

    comment = Comment(
        ticket_id=ticket.id,
        author_id=current_user.id,
        body=body.strip(),
    )
    ticket.updated_at = datetime.now(timezone.utc)
    db.add(comment)
    db.flush()

    notify_ticket_participants(
        db,
        ticket=ticket,
        actor_id=current_user.id,
        message=f"New comment on {ticket.ticket_number} by {current_user.name}.",
    )

    db.commit()
    db.refresh(comment)
    return CommentResponse(
        id=comment.id,
        ticket_id=comment.ticket_id,
        author_id=current_user.id,
        author_name=current_user.name,
        author_role=current_user.role,
        body=comment.body,
        created_at=comment.created_at,
    )
