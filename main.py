"""
FastAPI application entry point and API route definitions.

Corporate Event Management System API for Acme Corp.
Implements:
- JWT Authentication (`/auth/register`, `/auth/login`, `/auth/me`)
- Full Event CRUD (`/events`, `/events/{id}`) with pagination, search, & date filter
- Event Registrations (`/events/{id}/registrations`, `/registrations/{id}`)
- Auto-generated OpenAPI / Swagger UI documentation at `/docs`
- Optional interactive demo web UI mounted at `/app`
"""

from contextlib import asynccontextmanager
from datetime import date as date_type
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, Query, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.staticfiles import StaticFiles
from sqlalchemy.ext.asyncio import AsyncSession

import services
from auth import create_access_token, get_current_user
from db import get_db, init_db
from models import User
from schemas import (
    EventCreate,
    EventResponse,
    EventUpdate,
    RegistrationCreate,
    RegistrationResponse,
    Token,
    UserCreate,
    UserResponse,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """
    Application lifespan handler.

    Ensures all SQLAlchemy database tables exist before serving incoming requests.
    """
    await init_db()
    yield


# Initialize the FastAPI application with rich OpenAPI metadata
app = FastAPI(
    title="Acme Corp — Corporate Event Management API",
    description=(
        "Backend REST API for managing Acme Corp's internal corporate events "
        "(product launches, technical workshops, team-building activities, and "
        "conferences) and employee registrations.\n\n"
        "### Features\n"
        "- **Event Management (CRUD)** with JWT-protected write operations\n"
        "- **Event Registrations** enforcing capacity limits and duplicate prevention\n"
        "- **Pagination, Title Search & Date Filtering** on event listings\n"
        "- **Asynchronous SQLAlchemy 2.0** database operations"
    ),
    version="1.0.0",
    lifespan=lifespan,
    openapi_tags=[
        {
            "name": "Authentication",
            "description": "Register employee accounts and obtain JWT Bearer access tokens.",
        },
        {
            "name": "Events",
            "description": "Create, view, search, update, and delete corporate events.",
        },
        {
            "name": "Registrations",
            "description": "Register attendees for events, view registrations, and cancel registrations.",
        },
    ],
)

# Enable CORS so the optional frontend (or external clients) can interact with the API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve optional demo frontend at `/app` if the `frontend` directory is present
FRONTEND_DIR = Path(__file__).resolve().parent / "frontend"
if FRONTEND_DIR.is_dir():
    app.mount("/app", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")


# ---------------------------------------------------------------------------
# Health & Root Endpoint
# ---------------------------------------------------------------------------


@app.get("/", tags=["Health"], summary="API Welcome & Status")
async def root() -> dict[str, str]:
    """Return basic API metadata and helpful links to Swagger UI and the demo frontend."""
    return {
        "message": "Welcome to Acme Corp's Corporate Event Management API",
        "docs_url": "/docs",
        "redoc_url": "/redoc",
        "frontend_url": "/app",
    }


# ---------------------------------------------------------------------------
# Authentication Endpoints (Bonus: JWT Authentication)
# ---------------------------------------------------------------------------


@app.post(
    "/auth/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Authentication"],
    summary="Register a new employee account",
    responses={
        409: {"description": "Email address is already registered"},
        422: {"description": "Invalid registration payload"},
    },
)
async def register_user(
    user_data: UserCreate,
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    """Create a new employee account that can authenticate to manage corporate events."""
    return await services.create_user(db, user_data)


@app.post(
    "/auth/login",
    response_model=Token,
    status_code=status.HTTP_200_OK,
    tags=["Authentication"],
    summary="Authenticate and receive a JWT access token",
    responses={
        401: {"description": "Incorrect email or password"},
    },
)
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db),
) -> Token:
    """
    Authenticate using OAuth2 password form (`username` = employee email, `password`).

    Returns a signed JWT Bearer token for authorizing protected endpoints in Swagger UI
    and API clients.
    """
    user = await services.authenticate_user(db, form_data.username, form_data.password)
    access_token = create_access_token(subject=user.email)
    return Token(access_token=access_token, token_type="bearer")


@app.get(
    "/auth/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    tags=["Authentication"],
    summary="Get the currently authenticated employee profile",
    responses={
        401: {"description": "Missing or invalid Bearer token"},
    },
)
async def read_current_user(
    current_user: User = Depends(get_current_user),
) -> UserResponse:
    """Return profile details of the currently authenticated user."""
    return current_user


# ---------------------------------------------------------------------------
# Event Management Endpoints (CRUD + Pagination + Search/Filtering)
# ---------------------------------------------------------------------------


@app.post(
    "/events",
    response_model=EventResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Events"],
    summary="Create a new corporate event",
    responses={
        401: {"description": "Authentication required or invalid token"},
        422: {"description": "Invalid event data"},
    },
)
async def create_event(
    event_data: EventCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> EventResponse:
    """
    Create a new corporate event.

    **Requires JWT authentication.**
    """
    return await services.create_event(db, event_data, creator_id=current_user.id)


@app.get(
    "/events",
    response_model=list[EventResponse],
    status_code=status.HTTP_200_OK,
    tags=["Events"],
    summary="Retrieve all events (with pagination, search, and date filtering)",
)
async def list_events(
    skip: int = Query(
        default=0,
        ge=0,
        description="Number of event records to skip for pagination.",
    ),
    limit: int = Query(
        default=100,
        ge=1,
        le=500,
        description="Maximum number of event records to return.",
    ),
    title: Optional[str] = Query(
        default=None,
        description="Optional case-insensitive search string to filter events by title.",
    ),
    event_date: Optional[date_type] = Query(
        default=None,
        alias="date",
        description="Optional ISO date (YYYY-MM-DD) to filter events scheduled on a specific day.",
    ),
    db: AsyncSession = Depends(get_db),
) -> list[EventResponse]:
    """
    Publicly retrieve corporate events.

    Supports pagination (`skip`, `limit`), title search (`title`), and exact date
    filtering (`date=YYYY-MM-DD`).
    """
    return await services.get_events(
        db=db,
        skip=skip,
        limit=limit,
        title=title,
        event_date=event_date,
    )


@app.get(
    "/events/{event_id}",
    response_model=EventResponse,
    status_code=status.HTTP_200_OK,
    tags=["Events"],
    summary="Retrieve a specific event by ID",
    responses={
        404: {"description": "Event not found"},
    },
)
async def get_event(
    event_id: int,
    db: AsyncSession = Depends(get_db),
) -> EventResponse:
    """Publicly retrieve details and live capacity counts for a single event."""
    return await services.get_event_by_id(db, event_id)


@app.put(
    "/events/{event_id}",
    response_model=EventResponse,
    status_code=status.HTTP_200_OK,
    tags=["Events"],
    summary="Update an existing event",
    responses={
        401: {"description": "Authentication required or invalid token"},
        404: {"description": "Event not found"},
        409: {"description": "New max_capacity is lower than current registration count"},
        422: {"description": "Invalid update payload"},
    },
)
async def update_event(
    event_id: int,
    event_data: EventUpdate,
    db: AsyncSession = Depends(get_db),
    _current_user: User = Depends(get_current_user),
) -> EventResponse:
    """
    Update an existing corporate event.

    **Requires JWT authentication.**
    """
    return await services.update_event(db, event_id, event_data)


@app.delete(
    "/events/{event_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Events"],
    summary="Delete an event",
    responses={
        401: {"description": "Authentication required or invalid token"},
        404: {"description": "Event not found"},
    },
)
async def delete_event(
    event_id: int,
    db: AsyncSession = Depends(get_db),
    _current_user: User = Depends(get_current_user),
) -> Response:
    """
    Delete a corporate event and all associated registrations.

    **Requires JWT authentication.**
    """
    await services.delete_event(db, event_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Event Registration Endpoints
# ---------------------------------------------------------------------------


@app.post(
    "/events/{event_id}/registrations",
    response_model=RegistrationResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Registrations"],
    summary="Register an employee for an event",
    responses={
        404: {"description": "Event does not exist"},
        409: {"description": "Duplicate registration or event capacity reached"},
        422: {"description": "Invalid registration data"},
    },
)
async def register_for_event(
    event_id: int,
    registration_data: RegistrationCreate,
    db: AsyncSession = Depends(get_db),
) -> RegistrationResponse:
    """
    Register an employee for a specific event.

    Enforces:
    - Target event must exist (`404 Not Found`)
    - Same employee email cannot register twice for the same event (`409 Conflict`)
    - Event capacity cannot be exceeded (`409 Conflict`)
    """
    return await services.register_for_event(db, event_id, registration_data)


@app.get(
    "/events/{event_id}/registrations",
    response_model=list[RegistrationResponse],
    status_code=status.HTTP_200_OK,
    tags=["Registrations"],
    summary="View all registrations for an event",
    responses={
        404: {"description": "Event does not exist"},
    },
)
async def list_event_registrations(
    event_id: int,
    skip: int = Query(
        default=0,
        ge=0,
        description="Number of registration records to skip for pagination.",
    ),
    limit: int = Query(
        default=100,
        ge=1,
        le=500,
        description="Maximum number of registration records to return.",
    ),
    db: AsyncSession = Depends(get_db),
) -> list[RegistrationResponse]:
    """Retrieve a paginated list of all employee registrations for a specific event."""
    return await services.get_event_registrations(db, event_id, skip=skip, limit=limit)


@app.delete(
    "/registrations/{registration_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Registrations"],
    summary="Cancel a registration",
    responses={
        404: {"description": "Registration does not exist"},
    },
)
async def cancel_registration(
    registration_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Cancel an existing event registration by its registration ID, freeing a spot."""
    await services.cancel_registration(db, registration_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
