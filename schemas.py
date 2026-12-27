"""
Pydantic v2 schemas for request validation and API response serialization.

Enforces strict input validation rules required by the assignment:
- Event titles, descriptions, and locations cannot be empty or whitespace-only.
- Event dates must be valid calendar dates (YYYY-MM-DD).
- Maximum attendee capacity must be strictly greater than zero.
- Registration emails must be valid email addresses and are normalized to lowercase.
"""

from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


# ---------------------------------------------------------------------------
# Authentication & User Schemas
# ---------------------------------------------------------------------------


class UserCreate(BaseModel):
    """Schema for registering a new employee user account."""

    full_name: str = Field(
        ...,
        min_length=2,
        max_length=120,
        description="Full name of the employee.",
        examples=["Ayesha Khan"],
    )
    email: EmailStr = Field(
        ...,
        description="Corporate email address of the employee.",
        examples=["ayesha.khan@acmecorp.com"],
    )
    password: str = Field(
        ...,
        min_length=6,
        max_length=128,
        description="Account password (minimum 6 characters).",
        examples=["SecurePass123!"],
    )

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str) -> str:
        """Strip whitespace and ensure full name is not blank."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Full name cannot be empty or whitespace.")
        return cleaned

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        """Normalize email address to lowercase for consistent uniqueness checks."""
        return str(value).strip().lower()


class UserResponse(BaseModel):
    """Schema returned for user profile endpoints (excludes hashed password)."""

    id: int
    full_name: str
    email: EmailStr
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class Token(BaseModel):
    """JWT access token response returned upon successful authentication."""

    access_token: str = Field(..., description="Signed JWT bearer token.")
    token_type: str = Field(default="bearer", description="Token authentication scheme.")


class TokenData(BaseModel):
    """Payload fields extracted from a decoded JWT token."""

    email: Optional[str] = None


# ---------------------------------------------------------------------------
# Event Schemas
# ---------------------------------------------------------------------------


class EventBase(BaseModel):
    """Shared fields and validation rules for corporate events."""

    title: str = Field(
        ...,
        min_length=1,
        max_length=200,
        description="Title of the corporate event.",
        examples=["Q4 Product Launch Summit"],
    )
    description: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="Detailed description of the event agenda and goals.",
        examples=["Company-wide showcase of Acme Corp's upcoming AI platform."],
    )
    event_date: date = Field(
        ...,
        description="Scheduled date of the event in ISO format (YYYY-MM-DD).",
        examples=["2026-11-20"],
    )
    location: str = Field(
        ...,
        min_length=1,
        max_length=255,
        description="Physical venue or virtual meeting location.",
        examples=["Main Auditorium, HQ Building B"],
    )
    max_capacity: int = Field(
        ...,
        gt=0,
        le=100000,
        description="Maximum number of attendees allowed (must be greater than 0).",
        examples=[150],
    )

    @field_validator("title", "description", "location")
    @classmethod
    def strip_and_validate_non_empty(cls, value: str) -> str:
        """Ensure required text fields are not empty or whitespace-only."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty or contain only whitespace.")
        return cleaned


class EventCreate(EventBase):
    """Schema for creating a new corporate event (`POST /events`)."""


class EventUpdate(BaseModel):
    """
    Schema for updating an existing corporate event (`PUT /events/{id}`).

    All fields are optional to allow either full replacement or partial updates,
    while enforcing the same validation constraints on any provided field.
    """

    title: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=200,
        description="Updated event title.",
    )
    description: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=2000,
        description="Updated event description.",
    )
    event_date: Optional[date] = Field(
        default=None,
        description="Updated event date (YYYY-MM-DD).",
    )
    location: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=255,
        description="Updated event location.",
    )
    max_capacity: Optional[int] = Field(
        default=None,
        gt=0,
        le=100000,
        description="Updated maximum capacity (must be greater than 0).",
    )

    @field_validator("title", "description", "location")
    @classmethod
    def strip_and_validate_optional_text(cls, value: Optional[str]) -> Optional[str]:
        """Validate optional text fields when provided."""
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty or contain only whitespace.")
        return cleaned


class EventResponse(EventBase):
    """Schema returned for event retrieval, creation, and update endpoints."""

    id: int = Field(..., description="Unique event identifier.")
    registered_count: int = Field(
        default=0,
        description="Current number of registered attendees.",
    )
    available_spots: int = Field(
        default=0,
        description="Remaining spots available before reaching maximum capacity.",
    )
    created_by: Optional[int] = Field(
        default=None,
        description="ID of the employee who created the event.",
    )
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# Registration Schemas
# ---------------------------------------------------------------------------


class RegistrationCreate(BaseModel):
    """Schema for registering an attendee for an event (`POST /events/{id}/registrations`)."""

    employee_name: str = Field(
        ...,
        min_length=1,
        max_length=120,
        description="Full name of the employee registering for the event.",
        examples=["Bilal Ahmed"],
    )
    employee_email: EmailStr = Field(
        ...,
        description="Corporate email address of the attendee.",
        examples=["bilal.ahmed@acmecorp.com"],
    )
    department: Optional[str] = Field(
        default=None,
        max_length=100,
        description="Optional department name (e.g., Engineering, Marketing).",
        examples=["Engineering"],
    )

    @field_validator("employee_name")
    @classmethod
    def validate_employee_name(cls, value: str) -> str:
        """Ensure attendee name is not blank."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Employee name cannot be empty or whitespace.")
        return cleaned

    @field_validator("employee_email")
    @classmethod
    def normalize_employee_email(cls, value: EmailStr) -> str:
        """Normalize attendee email to lowercase to prevent case-based duplicates."""
        return str(value).strip().lower()

    @field_validator("department")
    @classmethod
    def clean_department(cls, value: Optional[str]) -> Optional[str]:
        """Strip whitespace from optional department name."""
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class RegistrationResponse(BaseModel):
    """Schema returned for event registration records."""

    id: int = Field(..., description="Unique registration identifier.")
    event_id: int = Field(..., description="ID of the associated event.")
    employee_name: str
    employee_email: EmailStr
    department: Optional[str] = None
    registered_at: datetime

    model_config = ConfigDict(from_attributes=True)
