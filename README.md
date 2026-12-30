# Enterprise Support Ticket & SLA Tracking System

A full-stack Python platform for role-based IT/enterprise support ticket management, automated Service Level Agreement (SLA) tracking, strict workflow state enforcement, immutable audit logging, and in-app notifications.

## Key Features

- **Role-Based Access Control (RBAC):** Distinct permissions and scoped views for **Employees** (create/track own tickets), **Support Agents** (manage assigned tickets, update statuses, comment), and **Administrators** (user management, ticket assignment, priority overrides, full system visibility).
- **Automated SLA Monitoring:** Computes `due_at` deadlines automatically based on ticket priority (**Critical:** 4h, **High:** 24h, **Medium:** 48h, **Low:** 72h) and tracks real-time status indicators (`On Track`, `Due Soon`, `Overdue`, `Completed`).
- **Workflow State Enforcement:** Enforces valid ticket status transitions and locking rules on the backend.
- **Immutable Audit Trail:** Records ticket lifecycle events (creation, assignments, status changes, priority updates, comments) for full traceability.
- **In-App Notifications & Dashboard:** Role-scoped summary metrics, overdue SLA alerts, and unread notification tracking.
- **Security & Auth:** `bcrypt` password hashing and `PyJWT` Bearer tokens with `token_version`-based revocation.

## Tech Stack

- **Backend:** Python 3.10+ (tested on 3.14.6), FastAPI, Pydantic v2
- **Database & Migrations:** PostgreSQL (Neon), SQLAlchemy 2.0, `psycopg` v3, Alembic
- **Frontend:** Vanilla HTML, CSS, and JavaScript served directly by FastAPI
- **Testing:** Pytest + FastAPI `TestClient` with isolated per-test savepoint transactions

## Repository Structure

- [`enterprise-ticket-sla-system/`](./enterprise-ticket-sla-system/) — Core FastAPI application, Alembic migrations, frontend assets, seed script, and Pytest suite.
- [`Project_Architecture_and_Uvicorn_Guide.pdf`](./Project_Architecture_and_Uvicorn_Guide.pdf) — Architecture overview and Uvicorn server guide.

## Quick Start

Navigate into the application directory and follow the full setup, migration, seeding, and testing instructions in [`enterprise-ticket-sla-system/README.md`](./enterprise-ticket-sla-system/README.md):

```powershell
cd enterprise-ticket-sla-system
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

- **Web UI:** `http://127.0.0.1:8000/`
- **API Docs (Swagger):** `http://127.0.0.1:8000/docs`
