from collections.abc import Callable
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.models.enums import SLAStatus, TicketCategory, TicketPriority, TicketStatus
from app.models.ticket import Ticket
from app.models.user import User
from app.services.sla_service import calculate_due_at, compute_sla_status


def test_sla_due_at_window_rules() -> None:
    start = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    assert calculate_due_at(TicketPriority.CRITICAL, start) == start + timedelta(hours=4)
    assert calculate_due_at(TicketPriority.HIGH, start) == start + timedelta(hours=24)
    assert calculate_due_at(TicketPriority.MEDIUM, start) == start + timedelta(hours=48)
    assert calculate_due_at(TicketPriority.LOW, start) == start + timedelta(hours=72)


def test_sla_status_indicator_thresholds() -> None:
    start = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    due = calculate_due_at(TicketPriority.CRITICAL, start)  # 4h window; 25% = 1h

    assert (
        compute_sla_status(due, TicketStatus.OPEN, TicketPriority.CRITICAL, now=start + timedelta(hours=2))
        == SLAStatus.ON_TRACK
    )
    assert (
        compute_sla_status(due, TicketStatus.OPEN, TicketPriority.CRITICAL, now=start + timedelta(hours=3))
        == SLAStatus.DUE_SOON
    )
    assert (
        compute_sla_status(
            due, TicketStatus.IN_PROGRESS, TicketPriority.CRITICAL, now=start + timedelta(hours=5)
        )
        == SLAStatus.OVERDUE
    )
    assert (
        compute_sla_status(
            due, TicketStatus.RESOLVED, TicketPriority.CRITICAL, now=start + timedelta(hours=10)
        )
        == SLAStatus.COMPLETED
    )
    assert (
        compute_sla_status(
            due, TicketStatus.CLOSED, TicketPriority.CRITICAL, now=start + timedelta(hours=10)
        )
        == SLAStatus.COMPLETED
    )


def test_dashboard_metrics_notifications_and_search(
    client: TestClient,
    db_session,
    admin_user: User,
    agent_user: User,
    employee_user: User,
    second_employee_user: User,
    auth_headers: Callable[[User], dict[str, str]],
) -> None:
    admin_headers = auth_headers(admin_user)
    agent_headers = auth_headers(agent_user)
    emp1_headers = auth_headers(employee_user)
    emp2_headers = auth_headers(second_employee_user)

    # Create 2 tickets: 1 critical (assigned & pushed overdue), 1 low (unassigned & on track).
    t1 = client.post(
        "/api/tickets",
        headers=emp1_headers,
        json={
            "title": "Payroll server outage",
            "description": "Payroll portal returns 502 error.",
            "category": TicketCategory.NETWORK.value,
            "priority": TicketPriority.CRITICAL.value,
        },
    ).json()
    t2 = client.post(
        "/api/tickets",
        headers=emp2_headers,
        json={
            "title": "Monitor stand request",
            "description": "Need ergonomic monitor stand.",
            "category": TicketCategory.HARDWARE.value,
            "priority": TicketPriority.LOW.value,
        },
    ).json()

    # Assign t1 to agent_user (creates notifications for agent and emp1).
    assert (
        client.post(
            f"/api/tickets/{t1['id']}/assign",
            headers=admin_headers,
            json={"assignee_id": agent_user.id},
        ).status_code
        == 200
    )

    # Force t1 overdue in DB.
    db_ticket = db_session.get(Ticket, t1["id"])
    db_ticket.due_at = datetime.now(timezone.utc) - timedelta(hours=2)
    db_session.commit()

    # Admin dashboard sees both tickets, 1 unassigned, 1 overdue.
    admin_dash = client.get("/api/dashboard/summary", headers=admin_headers).json()
    assert admin_dash["total_tickets"] == 2
    assert admin_dash["unassigned_count"] == 1
    assert admin_dash["overdue_count"] == 1
    assert admin_dash["overdue_alerts"][0]["ticket_number"] == t1["ticket_number"]

    # Agent dashboard sees only assigned ticket (1 overdue, 1 unread notification).
    agent_dash = client.get("/api/dashboard/summary", headers=agent_headers).json()
    assert agent_dash["total_tickets"] == 1
    assert agent_dash["unassigned_count"] is None
    assert agent_dash["overdue_count"] == 1
    assert agent_dash["unread_notifications_count"] == 1

    # Employee 2 sees only own ticket (0 overdue).
    emp2_dash = client.get("/api/dashboard/summary", headers=emp2_headers).json()
    assert emp2_dash["total_tickets"] == 1
    assert emp2_dash["overdue_count"] == 0

    # Notification read flow + ownership isolation.
    agent_notifs = client.get("/api/notifications", headers=agent_headers).json()
    assert agent_notifs["unread_count"] == 1
    notif_id = agent_notifs["items"][0]["id"]

    # Emp2 cannot mark agent's notification read.
    assert client.patch(f"/api/notifications/{notif_id}/read", headers=emp2_headers).status_code == 403

    # Agent marks it read -> unread_count becomes 0.
    assert client.patch(f"/api/notifications/{notif_id}/read", headers=agent_headers).status_code == 200
    assert client.get("/api/notifications", headers=agent_headers).json()["unread_count"] == 0

    # Search & filter by keyword + category.
    found = client.get(
        "/api/tickets",
        headers=admin_headers,
        params={"search": "payroll", "category": TicketCategory.NETWORK.value},
    ).json()
    assert len(found) == 1
    assert found[0]["id"] == t1["id"]
    assert found[0]["sla_status"] == SLAStatus.OVERDUE.value
