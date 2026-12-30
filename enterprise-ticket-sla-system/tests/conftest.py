from collections.abc import Callable, Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.models.enums import UserRole
from app.models.user import User
from app.services.auth_service import create_access_token, hash_password

if "test" not in settings.test_database_url.lower():
    raise RuntimeError(
        f"Refusing to run tests against non-test database URL: {settings.test_database_url}"
    )

test_engine = create_engine(settings.test_database_url, pool_pre_ping=True)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture(scope="session", autouse=True)
def setup_test_database() -> Generator[None, None, None]:
    """Create schema once per test session in the dedicated PostgreSQL test database."""
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    yield
    Base.metadata.drop_all(bind=test_engine)
    test_engine.dispose()


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """Run each test inside a transaction rolled back at teardown (supports inner commits)."""
    connection = test_engine.connect()
    transaction = connection.begin()
    session = TestingSessionLocal(
        bind=connection,
        join_transaction_mode="create_savepoint",
    )
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def make_user(db_session: Session) -> Callable[..., User]:
    def _create(
        *,
        name: str = "Test User",
        email: str = "user@example.com",
        password: str = "Password123!",
        role: UserRole = UserRole.EMPLOYEE,
        is_active: bool = True,
    ) -> User:
        user = User(
            name=name,
            email=email.lower(),
            password_hash=hash_password(password),
            role=role.value,
            is_active=is_active,
        )
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)
        return user

    return _create


@pytest.fixture()
def admin_user(make_user: Callable[..., User]) -> User:
    return make_user(
        name="Alice Admin",
        email="admin@company.com",
        role=UserRole.ADMINISTRATOR,
    )


@pytest.fixture()
def agent_user(make_user: Callable[..., User]) -> User:
    return make_user(
        name="Bob Agent",
        email="agent1@company.com",
        role=UserRole.SUPPORT_AGENT,
    )


@pytest.fixture()
def second_agent_user(make_user: Callable[..., User]) -> User:
    return make_user(
        name="Carol Agent",
        email="agent2@company.com",
        role=UserRole.SUPPORT_AGENT,
    )


@pytest.fixture()
def employee_user(make_user: Callable[..., User]) -> User:
    return make_user(
        name="Dave Employee",
        email="emp1@company.com",
        role=UserRole.EMPLOYEE,
    )


@pytest.fixture()
def second_employee_user(make_user: Callable[..., User]) -> User:
    return make_user(
        name="Eve Employee",
        email="emp2@company.com",
        role=UserRole.EMPLOYEE,
    )


@pytest.fixture()
def auth_headers() -> Callable[[User], dict[str, str]]:
    def _headers(user: User) -> dict[str, str]:
        token = create_access_token(user.id, user.role, user.token_version)
        return {"Authorization": f"Bearer {token}"}

    return _headers
