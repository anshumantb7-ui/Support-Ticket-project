from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Sequence,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.enums import TicketCategory, TicketPriority, TicketStatus

_CATEGORY_VALUES = ", ".join(f"'{c.value}'" for c in TicketCategory)
_PRIORITY_VALUES = ", ".join(f"'{p.value}'" for p in TicketPriority)
_STATUS_VALUES = ", ".join(f"'{s.value}'" for s in TicketStatus)

ticket_number_seq = Sequence("ticket_number_seq", start=1001, metadata=Base.metadata)


class Ticket(Base):
    __tablename__ = "tickets"
    __table_args__ = (
        CheckConstraint(f"category IN ({_CATEGORY_VALUES})", name="ck_tickets_category"),
        CheckConstraint(f"priority IN ({_PRIORITY_VALUES})", name="ck_tickets_priority"),
        CheckConstraint(f"status IN ({_STATUS_VALUES})", name="ck_tickets_status"),
        Index("ix_tickets_status", "status"),
        Index("ix_tickets_requester_id", "requester_id"),
        Index("ix_tickets_assignee_id", "assignee_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ticket_number: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    priority: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default=TicketStatus.OPEN.value)

    requester_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    assignee_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )

    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    requester = relationship("User", back_populates="requested_tickets", foreign_keys=[requester_id])
    assignee = relationship("User", back_populates="assigned_tickets", foreign_keys=[assignee_id])
    comments = relationship(
        "Comment",
        back_populates="ticket",
        order_by="Comment.created_at.asc()",
        cascade="all, delete-orphan",
    )
    events = relationship(
        "TicketEvent",
        back_populates="ticket",
        order_by="TicketEvent.created_at.asc()",
        cascade="all, delete-orphan",
    )
    notifications = relationship(
        "Notification",
        back_populates="ticket",
        cascade="all, delete-orphan",
    )
