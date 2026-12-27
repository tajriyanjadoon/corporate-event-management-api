"""
Business logic and asynchronous database operations (Service Layer).

Keeps all business rules, validation checks, and SQLAlchemy queries completely
separate from FastAPI route definitions in `main.py`.

Enforced business rules:
1. Users cannot register an account with an already-used email (409 Conflict).
2. Events must exist before retrieval, update, deletion, or registration (404 Not Found).
3. An employee cannot register for the same event twice (409 Conflict).
4. An event cannot accept registrations beyond its `max_capacity` (409 Conflict).
5. Updating an event's `max_capacity` below its current registration count is rejected (409 Conflict).
"""

from datetime import date
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from auth import hash_password, verify_password
from models import Event, Registration, User
from schemas import (
    EventCreate,
    EventResponse,
    EventUpdate,
    RegistrationCreate,
    UserCreate,
)


# ---------------------------------------------------------------------------
# Internal Helpers
# ---------------------------------------------------------------------------


def _serialize_event(event: Event) -> EventResponse:
    """
    Convert an Event ORM instance into an EventResponse with live capacity counts.

    Args:
        event: Event ORM model with its `registrations` relationship loaded.

    Returns:
        EventResponse populated with `registered_count` and `available_spots`.
    """
    registered_count = len(event.registrations)
    available_spots = max(0, event.max_capacity - registered_count)
    return EventResponse(
        id=event.id,
        title=event.title,
        description=event.description,
        event_date=event.event_date,
        location=event.location,
        max_capacity=event.max_capacity,
        registered_count=registered_count,
        available_spots=available_spots,
        created_by=event.created_by,
        created_at=event.created_at,
        updated_at=event.updated_at,
    )


async def _fetch_event_or_404(db: AsyncSession, event_id: int) -> Event:
    """
    Retrieve an Event ORM object by ID (with registrations eager-loaded) or raise 404.

    Args:
        db: Active asynchronous SQLAlchemy session.
        event_id: Primary key of the target event.

    Raises:
        HTTPException (404 Not Found): If no event exists with `event_id`.
    """
    stmt = (
        select(Event)
        .options(selectinload(Event.registrations))
        .where(Event.id == event_id)
    )
    result = await db.execute(stmt)
    event = result.scalar_one_or_none()
    if event is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Event with ID {event_id} not found.",
        )
    return event


# ---------------------------------------------------------------------------
# User & Authentication Services
# ---------------------------------------------------------------------------


async def create_user(db: AsyncSession, user_data: UserCreate) -> User:
    """
    Register a new employee account with a bcrypt-hashed password.

    Raises:
        HTTPException (409 Conflict): If an account with the email already exists.
    """
    existing = await db.execute(select(User).where(User.email == user_data.email))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        )

    new_user = User(
        full_name=user_data.full_name,
        email=user_data.email,
        hashed_password=hash_password(user_data.password),
    )
    db.add(new_user)
    await db.commit()
    await db.refresh(new_user)
    return new_user


async def authenticate_user(db: AsyncSession, email: str, password: str) -> User:
    """
    Validate an employee's email and password for JWT login.

    Raises:
        HTTPException (401 Unauthorized): If credentials are invalid.
    """
    normalized_email = email.strip().lower()
    result = await db.execute(select(User).where(User.email == normalized_email))
    user = result.scalar_one_or_none()

    if user is None or not verify_password(password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


# ---------------------------------------------------------------------------
# Event Management Services (CRUD + Pagination + Search/Filtering)
# ---------------------------------------------------------------------------


async def create_event(
    db: AsyncSession,
    event_data: EventCreate,
    creator_id: Optional[int] = None,
) -> EventResponse:
    """
    Create and persist a new corporate event.

    Args:
        db: Active async database session.
        event_data: Validated event payload.
        creator_id: ID of the authenticated user creating the event.

    Returns:
        Serialized EventResponse for the newly created event.
    """
    event = Event(
        title=event_data.title,
        description=event_data.description,
        event_date=event_data.event_date,
        location=event_data.location,
        max_capacity=event_data.max_capacity,
        created_by=creator_id,
    )
    db.add(event)
    await db.commit()

    # Re-fetch with registrations loaded so `_serialize_event` has full state
    created_event = await _fetch_event_or_404(db, event.id)
    return _serialize_event(created_event)


async def get_events(
    db: AsyncSession,
    skip: int = 0,
    limit: int = 100,
    title: Optional[str] = None,
    event_date: Optional[date] = None,
) -> list[EventResponse]:
    """
    Retrieve a paginated and optionally filtered list of corporate events.

    Supports:
    - Pagination via `skip` and `limit`.
    - Case-insensitive substring search by `title`.
    - Exact date filtering by `event_date`.
    """
    stmt = select(Event).options(selectinload(Event.registrations))

    if title:
        stmt = stmt.where(Event.title.ilike(f"%{title.strip()}%"))
    if event_date is not None:
        stmt = stmt.where(Event.event_date == event_date)

    stmt = stmt.order_by(Event.event_date.asc(), Event.id.asc()).offset(skip).limit(limit)
    result = await db.execute(stmt)
    events = result.scalars().all()
    return [_serialize_event(event) for event in events]


async def get_event_by_id(db: AsyncSession, event_id: int) -> EventResponse:
    """Retrieve a single event by its ID or raise 404 Not Found."""
    event = await _fetch_event_or_404(db, event_id)
    return _serialize_event(event)


async def update_event(
    db: AsyncSession,
    event_id: int,
    event_data: EventUpdate,
) -> EventResponse:
    """
    Update an existing event's attributes.

    Raises:
        HTTPException (404 Not Found): If the event does not exist.
        HTTPException (409 Conflict): If `max_capacity` is lowered below the
            current number of confirmed registrations.
    """
    event = await _fetch_event_or_404(db, event_id)
    update_fields = event_data.model_dump(exclude_unset=True)

    # Prevent shrinking capacity below existing attendee count
    if "max_capacity" in update_fields and update_fields["max_capacity"] is not None:
        current_registrations = len(event.registrations)
        if update_fields["max_capacity"] < current_registrations:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Cannot set max_capacity to {update_fields['max_capacity']}: "
                    f"{current_registrations} attendee(s) are already registered."
                ),
            )

    for field_name, value in update_fields.items():
        if value is not None:
            setattr(event, field_name, value)

    await db.commit()
    refreshed_event = await _fetch_event_or_404(db, event_id)
    return _serialize_event(refreshed_event)


async def delete_event(db: AsyncSession, event_id: int) -> None:
    """
    Delete an event and cascade-delete all associated registrations.

    Raises:
        HTTPException (404 Not Found): If the event does not exist.
    """
    event = await _fetch_event_or_404(db, event_id)
    await db.delete(event)
    await db.commit()


# ---------------------------------------------------------------------------
# Event Registration Services (Business Rules Enforcement)
# ---------------------------------------------------------------------------


async def register_for_event(
    db: AsyncSession,
    event_id: int,
    registration_data: RegistrationCreate,
) -> Registration:
    """
    Register an employee for an existing corporate event.

    Enforces all three mandatory business rules:
    1. Non-existent event -> 404 Not Found.
    2. Duplicate registration (same email for same event) -> 409 Conflict.
    3. Event capacity limit reached -> 409 Conflict.
    """
    # Rule 1: Ensure target event exists
    event = await _fetch_event_or_404(db, event_id)

    # Rule 2: Prevent duplicate registration by the same employee email
    duplicate_stmt = select(Registration).where(
        Registration.event_id == event_id,
        Registration.employee_email == registration_data.employee_email,
    )
    duplicate_result = await db.execute(duplicate_stmt)
    if duplicate_result.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Employee '{registration_data.employee_email}' is already "
                f"registered for event ID {event_id}."
            ),
        )

    # Rule 3: Enforce maximum event capacity
    count_stmt = select(func.count(Registration.id)).where(
        Registration.event_id == event_id
    )
    count_result = await db.execute(count_stmt)
    current_count = count_result.scalar_one()

    if current_count >= event.max_capacity:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Event '{event.title}' has reached its maximum capacity of "
                f"{event.max_capacity} attendees."
            ),
        )

    # Persist the new registration
    registration = Registration(
        event_id=event_id,
        employee_name=registration_data.employee_name,
        employee_email=registration_data.employee_email,
        department=registration_data.department,
    )
    db.add(registration)

    try:
        await db.commit()
    except IntegrityError:
        # Defensive guard against concurrent duplicate registration race conditions
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Employee '{registration_data.employee_email}' is already "
                f"registered for event ID {event_id}."
            ),
        )

    await db.refresh(registration)
    return registration


async def get_event_registrations(
    db: AsyncSession,
    event_id: int,
    skip: int = 0,
    limit: int = 100,
) -> list[Registration]:
    """
    Retrieve all registrations for a given event with pagination support.

    Raises:
        HTTPException (404 Not Found): If the event does not exist.
    """
    # Verify event exists before listing registrations
    await _fetch_event_or_404(db, event_id)

    stmt = (
        select(Registration)
        .where(Registration.event_id == event_id)
        .order_by(Registration.registered_at.asc(), Registration.id.asc())
        .offset(skip)
        .limit(limit)
    )
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def cancel_registration(db: AsyncSession, registration_id: int) -> None:
    """
    Cancel (delete) an existing event registration by its registration ID.

    Raises:
        HTTPException (404 Not Found): If the registration does not exist.
    """
    result = await db.execute(
        select(Registration).where(Registration.id == registration_id)
    )
    registration = result.scalar_one_or_none()
    if registration is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Registration with ID {registration_id} not found.",
        )

    await db.delete(registration)
    await db.commit()
