from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.enums import TicketEventType

_EVENT_VALUES = ", ".join(f"'{e.value}'" for e in TicketEventType)


class TicketEvent(Base):
    """Immutable append-only audit log for ticket lifecycle changes."""

    __tablename__ = "ticket_events"
    __table_args__ = (
        CheckConstraint(f"event_type IN ({_EVENT_VALUES})", name="ck_ticket_events_type"),
        Index("ix_ticket_events_ticket_id", "ticket_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id", ondelete="CASCADE"), nullable=False)
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    old_value: Mapped[str | None] = mapped_column(String(255), nullable=True)
    new_value: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    ticket = relationship("Ticket", back_populates="events")
    actor = relationship("User", back_populates="events")
