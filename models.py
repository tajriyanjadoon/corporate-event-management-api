"""
SQLAlchemy 2.0 ORM database models for the Corporate Event Management System.

Defines three core tables:
- `users`: Authenticated Acme Corp employees who can create/manage events.
- `events`: Corporate events (product launches, workshops, conferences, etc.).
- `registrations`: Attendee registrations linked to events, with a composite
  unique constraint preventing duplicate registrations per event.
"""

from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from db import Base


def utc_now() -> datetime:
    """Return the current timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class User(Base):
    """
    Represents an authenticated employee account in Acme Corp's system.

    Users authenticate via JWT to perform protected event management operations
    (creating, updating, and deleting events).
    """

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    # Events created by this user
    events: Mapped[list["Event"]] = relationship(
        "Event",
        back_populates="creator",
    )


class Event(Base):
    """
    Represents a corporate event organized by Acme Corp.

    Tracks event metadata, scheduled date, physical/virtual location, and
    maximum attendee capacity. Deleting an event cascades to its registrations.
    """

    __tablename__ = "events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    event_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    location: Mapped[str] = mapped_column(String(255), nullable=False)
    max_capacity: Mapped[int] = mapped_column(Integer, nullable=False)

    created_by: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )

    # Relationships
    creator: Mapped[Optional["User"]] = relationship("User", back_populates="events")
    registrations: Mapped[list["Registration"]] = relationship(
        "Registration",
        back_populates="event",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class Registration(Base):
    """
    Represents an employee's registration for a specific corporate event.

    Enforces uniqueness on `(event_id, employee_email)` at the database level
    so an employee cannot register for the same event twice.
    """

    __tablename__ = "registrations"
    __table_args__ = (
        UniqueConstraint(
            "event_id",
            "employee_email",
            name="uq_event_employee_email",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    event_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("events.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    employee_name: Mapped[str] = mapped_column(String(120), nullable=False)
    employee_email: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    department: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    registered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    # Relationship back to the parent Event
    event: Mapped["Event"] = relationship("Event", back_populates="registrations")
