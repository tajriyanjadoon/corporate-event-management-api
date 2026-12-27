"""
Pytest fixtures for asynchronous FastAPI integration and unit tests.

Provides an isolated in-memory async SQLite database per test function,
an `httpx.AsyncClient` bound to the FastAPI ASGI app, and a helper fixture
that returns valid JWT Authorization headers for protected endpoint tests.
"""

from collections.abc import AsyncGenerator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from db import Base, get_db
from main import app

# Dedicated in-memory async SQLite URL for fast, isolated test execution
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Create a fresh in-memory database schema for each test case."""
    test_engine = create_async_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
    )
    test_session_factory = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )

    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with test_session_factory() as session:
        yield session

    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await test_engine.dispose()


@pytest.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Provide an async HTTP client with FastAPI's `get_db` overridden."""

    async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac

    app.dependency_overrides.clear()


@pytest.fixture
async def auth_headers(client: AsyncClient) -> dict[str, str]:
    """Register a test employee, log in, and return Bearer token headers."""
    await client.post(
        "/auth/register",
        json={
            "full_name": "Sara Malik",
            "email": "sara.malik@acmecorp.com",
            "password": "TestPassword123!",
        },
    )
    login_response = await client.post(
        "/auth/login",
        data={
            "username": "sara.malik@acmecorp.com",
            "password": "TestPassword123!",
        },
    )
    token = login_response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
