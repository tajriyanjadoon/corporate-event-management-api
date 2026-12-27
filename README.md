# Corporate Event Management API (Acme Corp)

A production-structured RESTful backend API built with **FastAPI**, **PostgreSQL**, **SQLAlchemy 2.0 (Async)**, **Pydantic v2**, **JWT Authentication**, and **pytest** for Acme Corp's internal Corporate Event Management System.

---

## Features

### Mandatory Features
- **Event Management (Full CRUD)**: Create, retrieve, update, and delete corporate events (`POST /events`, `GET /events`, `GET /events/{id}`, `PUT /events/{id}`, `DELETE /events/{id}`).
- **Event Registrations**: Register attendees (`POST /events/{id}/registrations`), list all registrations for an event (`GET /events/{id}/registrations`), and cancel a registration (`DELETE /registrations/{id}`).
- **Strict Business Rules**:
  - Prevents duplicate registrations for the same event (enforced both in `services.py` and via a PostgreSQL composite `UniqueConstraint` on `(event_id, employee_email)`).
  - Prevents registrations beyond an event's `max_capacity` (`409 Conflict`).
  - Prevents registering for non-existent events (`404 Not Found`).
  - Prevents shrinking `max_capacity` below the current number of confirmed registrations (`409 Conflict`).
- **Pydantic v2 Validation**: Rejects empty/whitespace titles, invalid dates, capacity `<= 0`, missing required fields, and malformed emails (`422 Unprocessable Entity`).
- **Standard HTTP Status Codes**: `200 OK`, `201 Created`, `204 No Content`, `401 Unauthorized`, `404 Not Found`, `409 Conflict`, `422 Unprocessable Entity`.
- **Interactive OpenAPI / Swagger UI**: Automatically documented at `http://127.0.0.1:8000/docs`.

### Bonus Features Implemented
- **Pagination**: `skip` and `limit` query parameters on `GET /events` and `GET /events/{id}/registrations`.
- **Search & Filtering**: Case-insensitive title search (`GET /events?title=Python`) and exact date filtering (`GET /events?date=2026-11-20`).
- **JWT Authentication**: Bcrypt password hashing + signed JWT Bearer tokens (`POST /auth/register`, `POST /auth/login`, `GET /auth/me`). Event write routes (`POST`, `PUT`, `DELETE`) require authentication while public users can still view events.
- **Asynchronous SQLAlchemy 2.0**: Uses `create_async_engine`, `AsyncSession`, and `async`/`await` across all database operations.
- **Automated Unit & Integration Tests**: 13 `pytest` + `pytest-asyncio` + `httpx` tests covering happy paths, auth, validation, business rules, pagination, and filtering.
- **Optional Demo Frontend**: Lightweight HTML/CSS/JS web app served at `http://127.0.0.1:8000/app`.

---

## Project Architecture

```text
.
├── db.py                 # Async SQLAlchemy 2.0 engine, session factory, Base, get_db()
├── models.py             # SQLAlchemy ORM models: User, Event, Registration
├── schemas.py            # Pydantic v2 request/response validation schemas
├── auth.py               # Bcrypt password hashing, JWT creation/verification, OAuth2 dependency
├── services.py           # Business logic & async database operations (separated from routes)
├── main.py               # FastAPI app entry point, lifespan, CORS, and API routes
├── frontend/             # Optional interactive demo web UI (served at /app)
│   ├── index.html
│   ├── styles.css
│   └── app.js
├── tests/                # Automated pytest test suite
│   ├── conftest.py       # Isolated in-memory async DB & HTTP client fixtures
│   └── test_api.py       # End-to-end tests for CRUD, auth, business rules, & filters
├── pytest.ini            # Pytest async configuration
├── requirements.txt      # Pinned Python dependencies
├── .env.example          # Environment variable template (PostgreSQL + JWT)
├── AI_USAGE.md           # Transparent AI usage documentation
└── README.md             # Project documentation
```

---

## Installation & Setup

### 1. Clone the Repository
```bash
git clone <your-public-github-repo-url>
cd <repo-folder>
```

### 2. Create & Activate a Virtual Environment
```bash
# Windows (PowerShell)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

### 4. Configure PostgreSQL & Environment Variables
1. Create a PostgreSQL database named `acme_events_db`:
   ```sql
   CREATE DATABASE acme_events_db;
   ```
2. Copy `.env.example` to `.env` and update your credentials:
   ```bash
   cp .env.example .env
   ```
   ```env
   DATABASE_URL=postgresql+asyncpg://postgres:YOUR_PASSWORD@localhost:5432/acme_events_db
   SECRET_KEY=your-strong-random-secret-key
   ALGORITHM=HS256
   ACCESS_TOKEN_EXPIRE_MINUTES=60
   ```
   > **Note**: If `DATABASE_URL` is omitted from `.env`, the application defaults to a local async SQLite database (`sqlite+aiosqlite:///./acme_events.db`) for quick local verification. Tables are created automatically on startup via FastAPI's `lifespan` hook.

---

## Running the Application

Start the Uvicorn ASGI server:
```bash
uvicorn main:app --reload
```

- **Swagger UI Documentation**: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- **ReDoc Documentation**: [http://127.0.0.1:8000/redoc](http://127.0.0.1:8000/redoc)
- **Demo Frontend UI**: [http://127.0.0.1:8000/app](http://127.0.0.1:8000/app)

---

## API Endpoints Reference

| Method | Endpoint | Auth Required | Status Codes | Description |
| :--- | :--- | :---: | :--- | :--- |
| `POST` | `/auth/register` | No | `201`, `409`, `422` | Register a new employee account |
| `POST` | `/auth/login` | No | `200`, `401` | Authenticate and receive a JWT Bearer token |
| `GET` | `/auth/me` | Yes | `200`, `401` | Get current authenticated user profile |
| `POST` | `/events` | Yes | `201`, `401`, `422` | Create a new corporate event |
| `GET` | `/events` | No | `200` | List events (`?skip=0&limit=10&title=...&date=YYYY-MM-DD`) |
| `GET` | `/events/{id}` | No | `200`, `404` | Retrieve a specific event with live capacity counts |
| `PUT` | `/events/{id}` | Yes | `200`, `401`, `404`, `409`, `422` | Update an existing event |
| `DELETE` | `/events/{id}` | Yes | `204`, `401`, `404` | Delete an event and its registrations |
| `POST` | `/events/{id}/registrations` | No | `201`, `404`, `409`, `422` | Register an employee for an event |
| `GET` | `/events/{id}/registrations` | No | `200`, `404` | View all registrations for an event (`?skip=0&limit=100`) |
| `DELETE` | `/registrations/{id}` | No | `204`, `404` | Cancel a registration and free up a spot |

---

## Running Unit Tests

Run the full asynchronous `pytest` suite:
```bash
pytest -v
```

Tests run against an isolated in-memory async database (`sqlite+aiosqlite:///:memory:`) and verify:
- Employee registration, login, duplicate email prevention, and invalid JWT handling
- Full Event CRUD lifecycle and JWT protection on write endpoints
- Pydantic validation errors (`422`) for blank titles, invalid dates, non-positive capacity, and malformed emails
- Registration business rules (non-existent event `404`, duplicate email `409`, capacity limit `409`, cancellation freeing a spot)
- Pagination (`skip`/`limit`), title search (`title`), and date filtering (`date`)

---

## Git Branching Workflow

Development followed a structured feature-branch workflow merged cleanly into `main`:
- `feature/database-models-schemas` — Async SQLAlchemy 2.0 setup, ORM models, Pydantic v2 schemas
- `feature/jwt-auth` — Bcrypt password hashing and JWT authentication utilities
- `feature/event-crud-and-registrations` — Service layer business rules, pagination, search/filter, and FastAPI routes
- `feature/unit-tests` — Comprehensive async `pytest` test suite
- `feature/frontend-and-docs` — Optional interactive demo frontend, `README.md`, and `AI_USAGE.md`
