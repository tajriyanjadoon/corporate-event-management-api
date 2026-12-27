"""
Comprehensive unit and integration tests for Acme Corp's Event Management API.

Covers:
1. Authentication (register, duplicate email 409, login, invalid credentials 401, /auth/me)
2. Event CRUD (POST 201, GET list 200, GET by ID 200/404, PUT 200/404/409, DELETE 204/404)
3. Auth protection on write routes (POST/PUT/DELETE /events -> 401 without token)
4. Public read access (GET /events and GET /events/{id} -> 200 without token)
5. Pydantic validation errors (empty title, invalid date, capacity <= 0, bad email -> 422)
6. Event Registrations & Business Rules:
   - Successful registration (201) and listing (200)
   - Registering for non-existent event (404)
   - Duplicate registration with same email / different casing (409)
   - Capacity limit enforcement (409)
   - Cancellation (204) freeing up a spot for a new attendee
   - Cancelling non-existent registration (404)
7. Bonus features: Pagination (`skip`, `limit`), Title Search (`title`), and Date Filter (`date`)
"""

import pytest
from httpx import AsyncClient


SAMPLE_EVENT = {
    "title": "Python Backend Workshop",
    "description": "Hands-on FastAPI and SQLAlchemy 2.0 training for Acme Corp engineers.",
    "event_date": "2026-11-20",
    "location": "Training Room A, Floor 3",
    "max_capacity": 2,
}


# ---------------------------------------------------------------------------
# 1. Authentication Tests
# ---------------------------------------------------------------------------


async def test_register_login_and_me(client: AsyncClient) -> None:
    """Users can register, log in to obtain a JWT, and view their profile."""
    reg_res = await client.post(
        "/auth/register",
        json={
            "full_name": "Usman Tariq",
            "email": "Usman.Tariq@AcmeCorp.com",
            "password": "Password123!",
        },
    )
    assert reg_res.status_code == 201
    reg_data = reg_res.json()
    assert reg_data["email"] == "usman.tariq@acmecorp.com"
    assert "hashed_password" not in reg_data

    # Duplicate email should return 409 Conflict
    dup_res = await client.post(
        "/auth/register",
        json={
            "full_name": "Usman Duplicate",
            "email": "usman.tariq@acmecorp.com",
            "password": "Password123!",
        },
    )
    assert dup_res.status_code == 409

    # Login with valid credentials
    login_res = await client.post(
        "/auth/login",
        data={
            "username": "usman.tariq@acmecorp.com",
            "password": "Password123!",
        },
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]
    assert login_res.json()["token_type"] == "bearer"

    # Access /auth/me with valid token
    me_res = await client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_res.status_code == 200
    assert me_res.json()["full_name"] == "Usman Tariq"


async def test_login_invalid_credentials_and_bad_token(client: AsyncClient) -> None:
    """Invalid credentials or malformed JWT tokens return 401 Unauthorized."""
    bad_login = await client.post(
        "/auth/login",
        data={"username": "nobody@acmecorp.com", "password": "wrong"},
    )
    assert bad_login.status_code == 401

    bad_token_res = await client.get(
        "/auth/me",
        headers={"Authorization": "Bearer invalid.jwt.token"},
    )
    assert bad_token_res.status_code == 401


# ---------------------------------------------------------------------------
# 2. Event CRUD & Authorization Tests
# ---------------------------------------------------------------------------


async def test_protected_event_routes_require_auth(client: AsyncClient) -> None:
    """Creating, updating, and deleting events without JWT returns 401."""
    assert (await client.post("/events", json=SAMPLE_EVENT)).status_code == 401
    assert (await client.put("/events/1", json={"title": "Updated"})).status_code == 401
    assert (await client.delete("/events/1")).status_code == 401


async def test_event_crud_lifecycle(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    """Test full create, public read, update, and delete lifecycle for events."""
    # Create event (authenticated) -> 201 Created
    create_res = await client.post("/events", json=SAMPLE_EVENT, headers=auth_headers)
    assert create_res.status_code == 201
    event = create_res.json()
    event_id = event["id"]
    assert event["title"] == SAMPLE_EVENT["title"]
    assert event["registered_count"] == 0
    assert event["available_spots"] == 2

    # Retrieve all events (public, no auth headers needed) -> 200 OK
    list_res = await client.get("/events")
    assert list_res.status_code == 200
    assert len(list_res.json()) == 1

    # Retrieve single event (public) -> 200 OK
    get_res = await client.get(f"/events/{event_id}")
    assert get_res.status_code == 200
    assert get_res.json()["location"] == SAMPLE_EVENT["location"]

    # Update event (authenticated) -> 200 OK
    update_res = await client.put(
        f"/events/{event_id}",
        json={"title": "Advanced Python Workshop", "max_capacity": 10},
        headers=auth_headers,
    )
    assert update_res.status_code == 200
    assert update_res.json()["title"] == "Advanced Python Workshop"
    assert update_res.json()["max_capacity"] == 10
    assert update_res.json()["available_spots"] == 10

    # Delete event (authenticated) -> 204 No Content
    del_res = await client.delete(f"/events/{event_id}", headers=auth_headers)
    assert del_res.status_code == 204

    # Subsequent retrieval returns 404 Not Found
    missing_res = await client.get(f"/events/{event_id}")
    assert missing_res.status_code == 404


async def test_event_not_found_errors(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    """Operating on a non-existent event ID returns 404 Not Found."""
    assert (await client.get("/events/9999")).status_code == 404
    assert (
        await client.put("/events/9999", json={"title": "Ghost"}, headers=auth_headers)
    ).status_code == 404
    assert (await client.delete("/events/9999", headers=auth_headers)).status_code == 404


# ---------------------------------------------------------------------------
# 3. Pydantic Validation Tests (422 Unprocessable Entity)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "invalid_payload",
    [
        {**SAMPLE_EVENT, "title": "   "},  # Blank title
        {**SAMPLE_EVENT, "event_date": "not-a-date"},  # Invalid date
        {**SAMPLE_EVENT, "max_capacity": 0},  # Zero capacity
        {**SAMPLE_EVENT, "max_capacity": -5},  # Negative capacity
        {"title": "Incomplete Event"},  # Missing required fields
    ],
)
async def test_event_validation_errors(
    client: AsyncClient,
    auth_headers: dict[str, str],
    invalid_payload: dict,
) -> None:
    """Invalid event payloads are rejected with 422 Unprocessable Entity."""
    res = await client.post("/events", json=invalid_payload, headers=auth_headers)
    assert res.status_code == 422


async def test_registration_validation_errors(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    """Invalid registration payloads (bad email, blank name) return 422."""
    created = await client.post("/events", json=SAMPLE_EVENT, headers=auth_headers)
    event_id = created.json()["id"]

    bad_email = await client.post(
        f"/events/{event_id}/registrations",
        json={"employee_name": "Ali", "employee_email": "not-an-email"},
    )
    assert bad_email.status_code == 422

    blank_name = await client.post(
        f"/events/{event_id}/registrations",
        json={"employee_name": "   ", "employee_email": "ali@acmecorp.com"},
    )
    assert blank_name.status_code == 422


# ---------------------------------------------------------------------------
# 4. Event Registration & Business Rules Tests
# ---------------------------------------------------------------------------


async def test_registration_business_rules(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    """
    Verify all mandatory registration business rules:
    - Cannot register for non-existent event (404)
    - Cannot register same employee twice (409)
    - Cannot exceed event maximum capacity (409)
    - Cancelling a registration frees up a spot (204 -> subsequent 201)
    """
    # Rule: Registering for a non-existent event -> 404 Not Found
    missing_event_res = await client.post(
        "/events/999/registrations",
        json={
            "employee_name": "Zainab Noor",
            "employee_email": "zainab@acmecorp.com",
        },
    )
    assert missing_event_res.status_code == 404

    # Create an event with max_capacity = 2
    created = await client.post("/events", json=SAMPLE_EVENT, headers=auth_headers)
    event_id = created.json()["id"]

    # First attendee registers successfully -> 201 Created
    reg1 = await client.post(
        f"/events/{event_id}/registrations",
        json={
            "employee_name": "Zainab Noor",
            "employee_email": "zainab@acmecorp.com",
            "department": "Engineering",
        },
    )
    assert reg1.status_code == 201
    reg1_id = reg1.json()["id"]

    # Rule: Duplicate registration (case-insensitive email) -> 409 Conflict
    dup_reg = await client.post(
        f"/events/{event_id}/registrations",
        json={
            "employee_name": "Zainab Noor",
            "employee_email": "ZAINAB@acmecorp.com",
        },
    )
    assert dup_reg.status_code == 409

    # Second attendee fills the event to capacity -> 201 Created
    reg2 = await client.post(
        f"/events/{event_id}/registrations",
        json={
            "employee_name": "Hamza Raza",
            "employee_email": "hamza@acmecorp.com",
            "department": "Product",
        },
    )
    assert reg2.status_code == 201

    # Rule: Third attendee exceeds max_capacity (2) -> 409 Conflict
    over_cap = await client.post(
        f"/events/{event_id}/registrations",
        json={
            "employee_name": "Hina Shah",
            "employee_email": "hina@acmecorp.com",
        },
    )
    assert over_cap.status_code == 409

    # Shrinking max_capacity below current registration count (2) -> 409 Conflict
    shrink_res = await client.put(
        f"/events/{event_id}",
        json={"max_capacity": 1},
        headers=auth_headers,
    )
    assert shrink_res.status_code == 409

    # View all registrations for the event -> 200 OK (2 attendees)
    list_regs = await client.get(f"/events/{event_id}/registrations")
    assert list_regs.status_code == 200
    assert len(list_regs.json()) == 2

    # Cancel first registration -> 204 No Content
    cancel_res = await client.delete(f"/registrations/{reg1_id}")
    assert cancel_res.status_code == 204

    # Cancelling again returns 404 Not Found
    assert (await client.delete(f"/registrations/{reg1_id}")).status_code == 404

    # Now third attendee can successfully take the freed spot -> 201 Created
    reg3 = await client.post(
        f"/events/{event_id}/registrations",
        json={
            "employee_name": "Hina Shah",
            "employee_email": "hina@acmecorp.com",
        },
    )
    assert reg3.status_code == 201


# ---------------------------------------------------------------------------
# 5. Bonus Features: Pagination, Search by Title, and Filter by Date
# ---------------------------------------------------------------------------


async def test_pagination_search_and_date_filter(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    """Verify `skip`, `limit`, `title`, and `date` query parameters on GET /events."""
    events_to_seed = [
        {
            "title": "Python Async Deep Dive",
            "description": "Async SQLAlchemy patterns.",
            "event_date": "2026-11-20",
            "location": "Room 101",
            "max_capacity": 30,
        },
        {
            "title": "Annual Product Launch",
            "description": "Unveiling Acme Cloud 2.0.",
            "event_date": "2026-11-25",
            "location": "Main Hall",
            "max_capacity": 200,
        },
        {
            "title": "Python Testing with Pytest",
            "description": "Writing clean unit tests.",
            "event_date": "2026-12-01",
            "location": "Room 202",
            "max_capacity": 25,
        },
    ]
    for payload in events_to_seed:
        res = await client.post("/events", json=payload, headers=auth_headers)
        assert res.status_code == 201

    # Pagination: skip=0&limit=2 returns first 2 events
    page1 = await client.get("/events?skip=0&limit=2")
    assert page1.status_code == 200
    assert len(page1.json()) == 2

    # Pagination: skip=2&limit=2 returns the remaining 1 event
    page2 = await client.get("/events?skip=2&limit=2")
    assert page2.status_code == 200
    assert len(page2.json()) == 1

    # Search by title (case-insensitive substring match)
    search_res = await client.get("/events?title=python")
    assert search_res.status_code == 200
    titles = [item["title"] for item in search_res.json()]
    assert len(titles) == 2
    assert all("Python" in t for t in titles)

    # Filter by exact date
    date_res = await client.get("/events?date=2026-11-20")
    assert date_res.status_code == 200
    assert len(date_res.json()) == 1
    assert date_res.json()[0]["title"] == "Python Async Deep Dive"
