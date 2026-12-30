from fastapi import HTTPException, status

from app.models.enums import TicketStatus, UserRole

# Maps (current_status, target_status) -> roles allowed to perform the transition.
TRANSITION_RULES: dict[tuple[str, str], set[str]] = {
    (TicketStatus.OPEN.value, TicketStatus.ASSIGNED.value): {
        UserRole.ADMINISTRATOR.value,
    },
    (TicketStatus.ASSIGNED.value, TicketStatus.IN_PROGRESS.value): {
        UserRole.SUPPORT_AGENT.value,
        UserRole.ADMINISTRATOR.value,
    },
    (TicketStatus.IN_PROGRESS.value, TicketStatus.RESOLVED.value): {
        UserRole.SUPPORT_AGENT.value,
        UserRole.ADMINISTRATOR.value,
    },
    (TicketStatus.RESOLVED.value, TicketStatus.CLOSED.value): {
        UserRole.EMPLOYEE.value,
        UserRole.ADMINISTRATOR.value,
    },
    (TicketStatus.RESOLVED.value, TicketStatus.REOPENED.value): {
        UserRole.EMPLOYEE.value,
        UserRole.ADMINISTRATOR.value,
    },
    (TicketStatus.CLOSED.value, TicketStatus.REOPENED.value): {
        UserRole.EMPLOYEE.value,
        UserRole.ADMINISTRATOR.value,
    },
    (TicketStatus.REOPENED.value, TicketStatus.ASSIGNED.value): {
        UserRole.ADMINISTRATOR.value,
    },
    (TicketStatus.REOPENED.value, TicketStatus.IN_PROGRESS.value): {
        UserRole.SUPPORT_AGENT.value,
        UserRole.ADMINISTRATOR.value,
    },
}


def ensure_ticket_not_closed(current_status: str) -> None:
    """Reject edits/comments on Closed tickets (must be explicitly Reopened first)."""
    if current_status == TicketStatus.CLOSED.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Closed tickets are locked. Reopen the ticket before making changes or commenting.",
        )


def validate_status_transition(
    current_status: str,
    target_status: str,
    actor_role: str,
) -> None:
    """Enforce allowed ticket lifecycle transitions and role permissions."""
    if current_status == target_status:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ticket is already in '{current_status}' status.",
        )

    if current_status == TicketStatus.CLOSED.value and target_status != TicketStatus.REOPENED.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Closed tickets are locked and can only transition to 'Reopened'.",
        )

    allowed_roles = TRANSITION_RULES.get((current_status, target_status))
    if allowed_roles is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Invalid status transition from '{current_status}' to '{target_status}'.",
        )

    if actor_role not in allowed_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Role '{actor_role}' is not allowed to transition a ticket "
                f"from '{current_status}' to '{target_status}'."
            ),
        )
