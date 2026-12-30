from collections.abc import Callable

from fastapi.testclient import TestClient

from app.models.enums import (
    TicketCategory,
    TicketEventType,
    TicketPriority,
    TicketStatus,
    UserRole,
)
from app.models.user import User


def _create_ticket(
    client: TestClient,
    emp_headers: dict[str, str],
    *,
    priority: TicketPriority = TicketPriority.MEDIUM,
) -> dict:
    resp = client.post(
        "/api/tickets",
        headers=emp_headers,
        json={
            "title": "Database latency spike",
            "description": "Queries are taking over 5 seconds since release.",
            "category": TicketCategory.SOFTWARE.value,
            "priority": priority.value,
        },
    )
    assert resp.status_code == 201
    return resp.json()


def test_assign_rejects_non_agent_and_inactive_agent(
    client: TestClient,
    admin_user: User,
    employee_user: User,
    make_user: Callable[..., User],
    auth_headers: Callable[[User], dict[str, str]],
) -> None:
    admin_headers = auth_headers(admin_user)
    emp_headers = auth_headers(employee_user)
    inactive_agent = make_user(
        name="Dormant Agent",
        email="dormant@company.com",
        role=UserRole.SUPPORT_AGENT,
        is_active=False,
    )

    tid = _create_ticket(client, emp_headers)["id"]

    # Assigning to Employee must fail.
    assert (
        client.post(
            f"/api/tickets/{tid}/assign",
            headers=admin_headers,
            json={"assignee_id": employee_user.id},
        ).status_code
        == 400
    )

    # Assigning to Admin must fail.
    assert (
        client.post(
            f"/api/tickets/{tid}/assign",
            headers=admin_headers,
            json={"assignee_id": admin_user.id},
        ).status_code
        == 400
    )

    # Assigning to inactive Support Agent must fail.
    assert (
        client.post(
            f"/api/tickets/{tid}/assign",
            headers=admin_headers,
            json={"assignee_id": inactive_agent.id},
        ).status_code
        == 400
    )


def test_full_lifecycle_audit_events_and_closed_lock(
    client: TestClient,
    admin_user: User,
    agent_user: User,
    employee_user: User,
    auth_headers: Callable[[User], dict[str, str]],
) -> None:
    admin_headers = auth_headers(admin_user)
    agent_headers = auth_headers(agent_user)
    emp_headers = auth_headers(employee_user)

    ticket = _create_ticket(client, emp_headers, priority=TicketPriority.MEDIUM)
    tid = ticket["id"]
    assert ticket["ticket_number"].startswith("TCK-")
    assert ticket["status"] == TicketStatus.OPEN.value

    # Invalid skip transition: Open -> Resolved.
    assert (
        client.patch(
            f"/api/tickets/{tid}/status",
            headers=admin_headers,
            json={"status": TicketStatus.RESOLVED.value},
        ).status_code
        == 409
    )

    # Open -> Assigned (via /assign)
    r = client.post(
        f"/api/tickets/{tid}/assign",
        headers=admin_headers,
        json={"assignee_id": agent_user.id},
    )
    assert r.status_code == 200
    assert r.json()["status"] == TicketStatus.ASSIGNED.value

    # Employee cannot jump Assigned -> In Progress.
    assert (
        client.patch(
            f"/api/tickets/{tid}/status",
            headers=emp_headers,
            json={"status": TicketStatus.IN_PROGRESS.value},
        ).status_code
        == 403
    )

    # Assigned -> In Progress (Agent)
    r = client.patch(
        f"/api/tickets/{tid}/status",
        headers=agent_headers,
        json={"status": TicketStatus.IN_PROGRESS.value},
    )
    assert r.status_code == 200
    assert r.json()["status"] == TicketStatus.IN_PROGRESS.value

    # Comment allowed while open/in-progress.
    c = client.post(
        f"/api/tickets/{tid}/comments",
        headers=agent_headers,
        json={"body": "Added missing index and testing."},
    )
    assert c.status_code == 201

    # In Progress -> Resolved (Agent)
    r = client.patch(
        f"/api/tickets/{tid}/status",
        headers=agent_headers,
        json={"status": TicketStatus.RESOLVED.value},
    )
    assert r.status_code == 200

    # Agent cannot close a Resolved ticket; Employee can.
    assert (
        client.patch(
            f"/api/tickets/{tid}/status",
            headers=agent_headers,
            json={"status": TicketStatus.CLOSED.value},
        ).status_code
        == 403
    )
    r = client.patch(
        f"/api/tickets/{tid}/status",
        headers=emp_headers,
        json={"status": TicketStatus.CLOSED.value},
    )
    assert r.status_code == 200
    assert r.json()["status"] == TicketStatus.CLOSED.value

    # Closed ticket lock: comments, assign, and priority changes rejected.
    assert (
        client.post(f"/api/tickets/{tid}/comments", headers=emp_headers, json={"body": "Too late"})
        .status_code
        == 409
    )
    assert (
        client.post(
            f"/api/tickets/{tid}/assign",
            headers=admin_headers,
            json={"assignee_id": agent_user.id},
        ).status_code
        == 409
    )
    assert (
        client.patch(
            f"/api/tickets/{tid}/priority",
            headers=admin_headers,
            json={"priority": TicketPriority.CRITICAL.value},
        ).status_code
        == 409
    )

    # Reopen -> In Progress
    assert (
        client.patch(
            f"/api/tickets/{tid}/status",
            headers=emp_headers,
            json={"status": TicketStatus.REOPENED.value},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/tickets/{tid}/status",
            headers=agent_headers,
            json={"status": TicketStatus.IN_PROGRESS.value},
        ).status_code
        == 200
    )

    # Verify audit trail contains every major event in order.
    detail = client.get(f"/api/tickets/{tid}", headers=admin_headers).json()
    event_types = [e["event_type"] for e in detail["events"]]
    assert event_types[0] == TicketEventType.CREATED.value
    assert TicketEventType.ASSIGNED.value in event_types
    assert event_types.count(TicketEventType.STATUS_CHANGED.value) == 6


def test_priority_update_recalculates_due_at_and_logs_event(
    client: TestClient,
    admin_user: User,
    employee_user: User,
    auth_headers: Callable[[User], dict[str, str]],
) -> None:
    ticket = _create_ticket(client, auth_headers(employee_user), priority=TicketPriority.LOW)
    old_due_at = ticket["due_at"]

    resp = client.patch(
        f"/api/tickets/{ticket['id']}/priority",
        headers=auth_headers(admin_user),
        json={"priority": TicketPriority.CRITICAL.value},
    )
    assert resp.status_code == 200
    updated = resp.json()
    assert updated["priority"] == TicketPriority.CRITICAL.value
    assert updated["due_at"] < old_due_at
    assert any(
        e["event_type"] == TicketEventType.PRIORITY_CHANGED.value
        and e["old_value"] == "Low"
        and e["new_value"] == "Critical"
        for e in updated["events"]
    )
