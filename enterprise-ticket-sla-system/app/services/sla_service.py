from datetime import datetime, timedelta, timezone

from app.models.enums import SLAStatus, TicketPriority, TicketStatus

SLA_HOURS: dict[str, int] = {
    TicketPriority.CRITICAL.value: 4,
    TicketPriority.HIGH.value: 24,
    TicketPriority.MEDIUM.value: 48,
    TicketPriority.LOW.value: 72,
}

_COMPLETED_STATUSES = {
    TicketStatus.RESOLVED.value,
    TicketStatus.CLOSED.value,
}


def _to_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def get_sla_hours(priority: TicketPriority | str) -> int:
    key = priority.value if isinstance(priority, TicketPriority) else priority
    if key not in SLA_HOURS:
        raise ValueError(f"Unsupported ticket priority: {key}")
    return SLA_HOURS[key]


def calculate_due_at(
    priority: TicketPriority | str,
    created_at: datetime | None = None,
) -> datetime:
    """Calculate the SLA resolution deadline from priority and start timestamp."""
    start = _to_utc(created_at or datetime.now(timezone.utc))
    return start + timedelta(hours=get_sla_hours(priority))


def compute_sla_status(
    due_at: datetime,
    ticket_status: TicketStatus | str,
    priority: TicketPriority | str,
    now: datetime | None = None,
) -> SLAStatus:
    """Compute dynamic SLA indicator: On Track, Due Soon (<=25% window left), Overdue, or Completed."""
    status_val = ticket_status.value if isinstance(ticket_status, TicketStatus) else ticket_status
    if status_val in _COMPLETED_STATUSES:
        return SLAStatus.COMPLETED

    current = _to_utc(now or datetime.now(timezone.utc))
    deadline = _to_utc(due_at)
    remaining_seconds = (deadline - current).total_seconds()

    if remaining_seconds < 0:
        return SLAStatus.OVERDUE

    total_window_seconds = get_sla_hours(priority) * 3600
    if remaining_seconds <= total_window_seconds * 0.25:
        return SLAStatus.DUE_SOON

    return SLAStatus.ON_TRACK


def compute_sla_remaining_minutes(
    due_at: datetime,
    now: datetime | None = None,
) -> int:
    """Return remaining minutes until due_at (negative if overdue)."""
    current = _to_utc(now or datetime.now(timezone.utc))
    deadline = _to_utc(due_at)
    return int((deadline - current).total_seconds() // 60)
