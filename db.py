"""
Database configuration and asynchronous SQLAlchemy 2.0 session management.

This module configures the async database engine, session factory, declarative
base class, and FastAPI dependency for injecting database sessions into routes.

Primary target database: PostgreSQL via `postgresql+asyncpg://...`.
If `DATABASE_URL` is not explicitly set in the environment, it falls back to a
local async SQLite database (`sqlite+aiosqlite:///./acme_events.db`) so the API
can be launched and verified immediately during local development.
"""

import os
from collections.abc import AsyncGenerator

from dotenv import load_dotenv
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

# Load environment variables from a local `.env` file if present
load_dotenv()

# Default to local async SQLite only when DATABASE_URL is not configured.
# For PostgreSQL, set DATABASE_URL in `.env`, e.g.:
# postgresql+asyncpg://postgres:postgres@localhost:5432/acme_events_db
DATABASE_URL: str = os.getenv(
    "DATABASE_URL",
    "sqlite+aiosqlite:///./acme_events.db",
)

# SQLite requires check_same_thread=False; PostgreSQL (asyncpg) does not accept it.
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

# Create the SQLAlchemy 2.0 asynchronous engine
engine = create_async_engine(
    DATABASE_URL,
    echo=False,
    future=True,
    connect_args=connect_args,
)

# Create an async session factory bound to the engine.
# expire_on_commit=False prevents lazy-load errors when accessing attributes
# on ORM objects after committing inside async routes.
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models in the application."""


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI dependency that yields an asynchronous database session.

    Ensures the session is cleanly closed after the request completes,
    even if an unhandled exception occurs.
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()


async def init_db() -> None:
    """
    Initialize database tables asynchronously.

    Imports models to ensure they are registered on `Base.metadata` before
    issuing `CREATE TABLE IF NOT EXISTS` statements.
    """
    # Import models inside init_db to avoid circular imports at module load time
    import models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
