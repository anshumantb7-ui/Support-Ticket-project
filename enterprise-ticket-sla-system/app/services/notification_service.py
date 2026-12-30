from sqlalchemy.orm import Session

from app.models.notification import Notification
from app.models.ticket import Ticket


def create_notification(
    db: Session,
    *,
    user_id: int,
    ticket_id: int,
    message: str,
) -> Notification:
    """Queue an in-app notification inside the caller's active DB transaction."""
    notification = Notification(
        user_id=user_id,
        ticket_id=ticket_id,
        message=message[:500],
        is_read=False,
    )
    db.add(notification)
    return notification


def notify_ticket_participants(
    db: Session,
    *,
    ticket: Ticket,
    actor_id: int,
    message: str,
    include_requester: bool = True,
    include_assignee: bool = True,
) -> None:
    """Notify the requester and/or assignee of a ticket update, skipping the actor."""
    recipient_ids: set[int] = set()
    if include_requester and ticket.requester_id != actor_id:
        recipient_ids.add(ticket.requester_id)
    if include_assignee and ticket.assignee_id is not None and ticket.assignee_id != actor_id:
        recipient_ids.add(ticket.assignee_id)

    for user_id in recipient_ids:
        create_notification(
            db,
            user_id=user_id,
            ticket_id=ticket.id,
            message=message,
        )
