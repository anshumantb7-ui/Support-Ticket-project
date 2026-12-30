from sqlalchemy.orm import Session

from app.models.enums import TicketEventType
from app.models.ticket_event import TicketEvent


def log_event(
    db: Session,
    *,
    ticket_id: int,
    actor_id: int,
    event_type: TicketEventType,
    old_value: str | None = None,
    new_value: str | None = None,
) -> TicketEvent:
    """Append an immutable audit event inside the caller's active DB transaction.

    Intentionally never calls db.commit() — callers must commit ticket mutations
    and audit records atomically together.
    """
    event = TicketEvent(
        ticket_id=ticket_id,
        actor_id=actor_id,
        event_type=event_type.value,
        old_value=old_value,
        new_value=new_value,
    )
    db.add(event)
    return event
