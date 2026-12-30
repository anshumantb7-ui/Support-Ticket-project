from collections.abc import Callable

from fastapi.testclient import TestClient

from app.models.enums import UserRole
from app.models.user import User


def test_login_success_and_no_password_hash_leak(
    client: TestClient,
    employee_user: User,
) -> None:
    resp = client.post(
        "/api/auth/login",
        json={"email": "EMP1@company.com", "password": "Password123!"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["user"]["email"] == employee_user.email
    assert body["user"]["role"] == UserRole.EMPLOYEE.value
    assert "password_hash" not in body["user"]
    assert "token_version" not in body["user"]


def test_login_invalid_password_returns_generic_error(
    client: TestClient,
    employee_user: User,
) -> None:
    resp = client.post(
        "/api/auth/login",
        json={"email": employee_user.email, "password": "WrongPassword!"},
    )
    assert resp.status_code == 401
    assert resp.json()["detail"] == "Invalid email or password"


def test_login_unknown_email_returns_same_generic_error(client: TestClient) -> None:
    resp = client.post(
        "/api/auth/login",
        json={"email": "nobody@company.com", "password": "Password123!"},
    )
    assert resp.status_code == 401
    assert resp.json()["detail"] == "Invalid email or password"


def test_login_deactivated_user_blocked(
    client: TestClient,
    make_user: Callable[..., User],
) -> None:
    inactive = make_user(
        name="Inactive User",
        email="inactive@company.com",
        role=UserRole.EMPLOYEE,
        is_active=False,
    )
    resp = client.post(
        "/api/auth/login",
        json={"email": inactive.email, "password": "Password123!"},
    )
    assert resp.status_code == 401
    assert resp.json()["detail"] == "Invalid email or password"


def test_me_requires_auth(client: TestClient) -> None:
    resp = client.get("/api/auth/me")
    assert resp.status_code == 401


def test_me_returns_profile_without_sensitive_fields(
    client: TestClient,
    agent_user: User,
    auth_headers: Callable[[User], dict[str, str]],
) -> None:
    resp = client.get("/api/auth/me", headers=auth_headers(agent_user))
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == agent_user.id
    assert body["role"] == UserRole.SUPPORT_AGENT.value
    assert "password_hash" not in body
    assert "token_version" not in body


def test_logout_revokes_existing_token(
    client: TestClient,
    employee_user: User,
    auth_headers: Callable[[User], dict[str, str]],
) -> None:
    headers = auth_headers(employee_user)
    assert client.get("/api/auth/me", headers=headers).status_code == 200
    assert client.post("/api/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_deactivated_user_existing_token_rejected(
    client: TestClient,
    db_session,
    employee_user: User,
    auth_headers: Callable[[User], dict[str, str]],
) -> None:
    headers = auth_headers(employee_user)
    employee_user.is_active = False
    db_session.commit()
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_public_register_always_creates_employee_and_blocks_duplicates(
    client: TestClient,
) -> None:
    # Even if a client sends role="Administrator", backend ignores it and forces Employee.
    resp = client.post(
        "/api/auth/register",
        json={
            "name": "New Signup",
            "email": "NEWSIGNUP@company.com",
            "password": "Password123!",
            "role": UserRole.ADMINISTRATOR.value,
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["access_token"]
    assert body["user"]["email"] == "newsignup@company.com"
    assert body["user"]["role"] == UserRole.EMPLOYEE.value
    assert "password_hash" not in body["user"]

    dup = client.post(
        "/api/auth/register",
        json={
            "name": "Duplicate Signup",
            "email": "newsignup@company.com",
            "password": "Password123!",
        },
    )
    assert dup.status_code == 409
