from collections.abc import Callable

from fastapi.testclient import TestClient

from app.models.enums import TicketCategory, TicketPriority, UserRole
from app.models.user import User


def _create_sample_ticket(
    client: TestClient,
    headers: dict[str, str],
    title: str = "VPN is down",
) -> dict:
    resp = client.post(
        "/api/tickets",
        headers=headers,
        json={
            "title": title,
            "description": "Cannot connect to company VPN from home.",
            "category": TicketCategory.NETWORK.value,
            "priority": TicketPriority.HIGH.value,
        },
    )
    assert resp.status_code == 201
    return resp.json()


def test_non_admin_cannot_access_user_management(
    client: TestClient,
    employee_user: User,
    agent_user: User,
    auth_headers: Callable[[User], dict[str, str]],
) -> None:
    for user in (employee_user, agent_user):
        headers = auth_headers(user)
        assert client.get("/api/users", headers=headers).status_code == 403
        assert (
            client.post(
                "/api/users",
                headers=headers,
                json={
                    "name": "Hacker",
                    "email": "hacker@company.com",
                    "password": "Password123!",
                    "role": UserRole.ADMINISTRATOR.value,
                },
            ).status_code
            == 403
        )
        assert (
            client.patch(
                f"/api/users/{user.id}",
                headers=headers,
                json={"role": UserRole.ADMINISTRATOR.value},
            ).status_code
            == 403
        )


def test_admin_user_crud_and_self_protection(
    client: TestClient,
    admin_user: User,
    auth_headers: Callable[[User], dict[str, str]],
) -> None:
    headers = auth_headers(admin_user)

    create_resp = client.post(
        "/api/users",
        headers=headers,
        json={
            "name": "New Agent",
            "email": "new.agent@company.com",
            "password": "Password123!",
            "role": UserRole.SUPPORT_AGENT.value,
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["role"] == UserRole.SUPPORT_AGENT.value
    assert "password_hash" not in created

    dup_resp = client.post(
        "/api/users",
        headers=headers,
        json={
            "name": "Duplicate",
            "email": "NEW.AGENT@company.com",
            "password": "Password123!",
            "role": UserRole.EMPLOYEE.value,
        },
    )
    assert dup_resp.status_code == 409

    listed = client.get("/api/users", headers=headers, params={"role": UserRole.SUPPORT_AGENT.value})
    assert listed.status_code == 200
    assert any(u["email"] == "new.agent@company.com" for u in listed.json())

    # Admin cannot self-deactivate or strip own admin role.
    assert client.patch(
        f"/api/users/{admin_user.id}",
        headers=headers,
        json={"is_active": False},
    ).status_code == 400
    assert client.patch(
        f"/api/users/{admin_user.id}",
        headers=headers,
        json={"role": UserRole.EMPLOYEE.value},
    ).status_code == 400


def test_employee_isolation_and_record_level_auth(
    client: TestClient,
    employee_user: User,
    second_employee_user: User,
    admin_user: User,
    agent_user: User,
    auth_headers: Callable[[User], dict[str, str]],
) -> None:
    emp1_headers = auth_headers(employee_user)
    emp2_headers = auth_headers(second_employee_user)

    ticket = _create_sample_ticket(client, emp1_headers, title="Emp1 private ticket")
    tid = ticket["id"]

    # Second employee cannot view or comment on emp1's ticket.
    assert client.get(f"/api/tickets/{tid}", headers=emp2_headers).status_code == 403
    assert (
        client.post(f"/api/tickets/{tid}/comments", headers=emp2_headers, json={"body": "Snooping"})
        .status_code
        == 403
    )

    # List endpoint returns only own tickets.
    emp2_list = client.get("/api/tickets", headers=emp2_headers).json()
    assert all(t["id"] != tid for t in emp2_list)

    # Employee cannot assign tickets.
    assert (
        client.post(
            f"/api/tickets/{tid}/assign",
            headers=emp1_headers,
            json={"assignee_id": agent_user.id},
        ).status_code
        == 403
    )

    # Admin has full visibility.
    assert client.get(f"/api/tickets/{tid}", headers=auth_headers(admin_user)).status_code == 200


def test_agent_only_sees_assigned_tickets_and_cannot_assign(
    client: TestClient,
    employee_user: User,
    agent_user: User,
    second_agent_user: User,
    admin_user: User,
    auth_headers: Callable[[User], dict[str, str]],
) -> None:
    emp_headers = auth_headers(employee_user)
    admin_headers = auth_headers(admin_user)
    agent1_headers = auth_headers(agent_user)
    agent2_headers = auth_headers(second_agent_user)

    ticket = _create_sample_ticket(client, emp_headers, title="Printer issue")
    tid = ticket["id"]

    # Unassigned ticket is hidden from agents.
    assert client.get(f"/api/tickets/{tid}", headers=agent1_headers).status_code == 403

    # Assign to agent1.
    assign_resp = client.post(
        f"/api/tickets/{tid}/assign",
        headers=admin_headers,
        json={"assignee_id": agent_user.id},
    )
    assert assign_resp.status_code == 200

    # Agent1 can access; Agent2 cannot.
    assert client.get(f"/api/tickets/{tid}", headers=agent1_headers).status_code == 200
    assert client.get(f"/api/tickets/{tid}", headers=agent2_headers).status_code == 403

    # Agent cannot create tickets or reassign tickets.
    assert (
        client.post(
            "/api/tickets",
            headers=agent1_headers,
            json={
                "title": "Agent ticket",
                "description": "Agents should not submit requester tickets.",
                "category": TicketCategory.OTHER.value,
                "priority": TicketPriority.LOW.value,
            },
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/tickets/{tid}/assign",
            headers=agent1_headers,
            json={"assignee_id": second_agent_user.id},
        ).status_code
        == 403
    )
