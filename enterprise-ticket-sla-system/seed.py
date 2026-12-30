"""Idempotent account seed script.

Populates ONLY the 3 base role accounts with ZERO preloaded ticket data:
- Admin:    anshumantb7@gmail.com  (password: 123456789)
- Agent:    agent@company.com      (password: Password123!)
- Employee: employee@company.com   (password: Password123!)

No tickets, assignments, comments, audit events, or notifications are inserted.

Run with:
    python seed.py
"""
from sqlalchemy import func, select

from app.database import SessionLocal
from app.models.enums import UserRole
from app.models.user import User
from app.services.auth_service import hash_password


def get_or_create_user(
    db,
    *,
    name: str,
    email: str,
    password: str,
    role: UserRole,
) -> User:
    normalized = email.strip().lower()
    existing = db.scalar(select(User).where(func.lower(User.email) == normalized))
    if existing is not None:
        return existing

    user = User(
        name=name,
        email=normalized,
        password_hash=hash_password(password),
        role=role.value,
        is_active=True,
    )
    db.add(user)
    db.flush()
    return user


def seed() -> None:
    db = SessionLocal()
    try:
        get_or_create_user(
            db,
            name="Anshuman (Admin)",
            email="anshumantb7@gmail.com",
            password="123456789",
            role=UserRole.ADMINISTRATOR,
        )
        get_or_create_user(
            db,
            name="Support Agent",
            email="agent@company.com",
            password="Password123!",
            role=UserRole.SUPPORT_AGENT,
        )
        get_or_create_user(
            db,
            name="Employee User",
            email="employee@company.com",
            password="Password123!",
            role=UserRole.EMPLOYEE,
        )

        db.commit()
        print("Seed completed (accounts only — zero tickets preloaded):")
        print("  Admin:    anshumantb7@gmail.com  / 123456789")
        print("  Agent:    agent@company.com      / Password123!")
        print("  Employee: employee@company.com   / Password123!")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed()
