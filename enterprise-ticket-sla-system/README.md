# Enterprise Support Ticket & SLA Tracking System

A full-stack Python backend and REST API platform for role-based issue tracking, automated SLA monitoring, workflow state enforcement, immutable audit logging, and in-app notifications.

## Tech Stack
- **Backend:** Python 3.10+ (tested on 3.14.6), FastAPI, Pydantic v2
- **Database:** PostgreSQL (Neon cloud Postgres or local/Docker Postgres), SQLAlchemy 2.0, `psycopg` v3, Alembic migrations
- **Auth & Security:** `bcrypt` password hashing, `PyJWT` signed Bearer tokens with `token_version` revocation, strict backend RBAC
- **Testing:** Pytest + FastAPI `TestClient` against a dedicated PostgreSQL test database
- **Frontend:** Plain HTML / CSS / vanilla JavaScript served directly by FastAPI (zero Node.js, zero TypeScript)

## Quick Start

### 1. Create virtual environment & install dependencies
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Configure environment variables
Copy `.env.example` to `.env` and fill in your PostgreSQL connection strings (must use the `postgresql+psycopg://` prefix for `psycopg` v3):
```env
DATABASE_URL=postgresql+psycopg://<user>:<password>@<host>/neondb?sslmode=require
TEST_DATABASE_URL=postgresql+psycopg://<user>:<password>@<host>/ticket_sla_test?sslmode=require
SECRET_KEY=<generate-random-hex-key>
```
Generate a strong secret key with:
```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

### 3. Run database migrations (Alembic)
```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
```

### 4. Seed base role accounts (zero tickets preloaded)
```powershell
.\.venv\Scripts\python.exe seed.py
```
Accounts created (no preloaded tickets, assignments, comments, or notifications):
- **Admin:** `anshumantb7@gmail.com` / `123456789`
- **Support Agent:** `agent@company.com` / `Password123!`
- **Employee:** `employee@company.com` / `Password123!`
- Public **Sign Up** (`POST /api/auth/register`) always creates an **Employee** account (never allows self-elevation).

### 5. Run the API server
```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```
- **Web UI:** `http://127.0.0.1:8000/`
- **Interactive OpenAPI / Swagger UI:** `http://127.0.0.1:8000/docs`

### 6. Run automated tests
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
> Tests run against `TEST_DATABASE_URL` inside per-test savepoint transactions so each test is isolated and never touches dev data.

## REST API Contract

| Method | Endpoint | Allowed Role(s) | Purpose |
|---|---|---|---|
| `GET` | `/api/health` | Public | Health check |
| `POST` | `/api/auth/register` | Public | Self-register as Employee & issue JWT |
| `POST` | `/api/auth/login` | Public | Verify credentials & issue JWT |
| `POST` | `/api/auth/logout` | Authenticated | Revoke active JWTs (`token_version++`) |
| `GET` | `/api/auth/me` | Authenticated | Return current user profile & role |
| `GET` / `POST` | `/api/users` | Administrator | List users / create new user |
| `PATCH` | `/api/users/{id}` | Administrator | Update name, role, or active status |
| `POST` | `/api/tickets` | Employee | Create ticket (`TCK-XXXX`) & compute SLA `due_at` |
| `GET` | `/api/tickets` | Authenticated | Role-scoped list with search & filters |
| `GET` | `/api/tickets/{id}` | Authorized | Full ticket detail, SLA status, comments, timeline |
| `POST` | `/api/tickets/{id}/assign` | Administrator | Assign/reassign to an active Support Agent |
| `PATCH` | `/api/tickets/{id}/status` | Emp / Agent / Admin | Transition status with workflow & lock checks |
| `PATCH` | `/api/tickets/{id}/priority` | Administrator | Update priority, recompute SLA `due_at`, audit |
| `POST` | `/api/tickets/{id}/comments` | Authorized | Add comment on non-closed ticket |
| `GET` | `/api/dashboard/summary` | Authenticated | Role-scoped counts, splits, overdue SLA alerts |
| `GET` | `/api/notifications` | Authenticated | List own notifications & unread count |
| `PATCH` | `/api/notifications/{id}/read` | Owner | Mark notification as read |
| `PATCH` | `/api/notifications/read-all` | Authenticated | Mark all own notifications as read |

## SLA Windows (FR-11 / FR-12)
- **Critical:** 4 hours
- **High:** 24 hours
- **Medium:** 48 hours
- **Low:** 72 hours
- **Status indicators:** `On Track` (>25% left), `Due Soon` (≤25% left), `Overdue` (past `due_at` and not Resolved/Closed), `Completed` (Resolved/Closed).

## Optional: Local Docker PostgreSQL
If Docker Desktop is working on your machine, you can run PostgreSQL locally instead of Neon:
```powershell
docker compose up -d
```
