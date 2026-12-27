/**
 * Frontend client for Acme Corp's Corporate Event Management API.
 * Demonstrates full CRUD, JWT authentication, pagination, search/filtering,
 * attendee registration, and cancellation directly against FastAPI.
 */

const API_BASE = window.location.origin;
const PAGE_SIZE = 6;

let state = {
  token: localStorage.getItem("acme_jwt") || null,
  userEmail: localStorage.getItem("acme_user_email") || null,
  page: 0,
  activeEventId: null,
};

// ---------------------------------------------------------------------------
// Utility Helpers
// ---------------------------------------------------------------------------

function showToast(message, type = "success") {
  const toast = document.getElementById("toast");
  toast.textContent = message;
  toast.className = `toast ${type}`;
  setTimeout(() => toast.classList.add("hidden"), 3500);
}

async function apiRequest(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (state.token) {
    headers["Authorization"] = `Bearer ${state.token}`;
  }
  const response = await fetch(`${API_BASE}${path}`, { ...options, headers });

  if (response.status === 204) {
    return null;
  }

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = Array.isArray(data.detail)
      ? data.detail.map((d) => d.msg).join(", ")
      : data.detail || `Request failed (${response.status})`;
    throw new Error(detail);
  }
  return data;
}

function updateAuthUI() {
  const statusEl = document.getElementById("auth-status");
  if (state.token && state.userEmail) {
    statusEl.innerHTML = `
      <span>Signed in as <strong>${state.userEmail}</strong></span>
      <button class="btn btn-ghost btn-sm" id="logout-btn">Sign Out</button>
    `;
    document.getElementById("logout-btn").addEventListener("click", () => {
      state.token = null;
      state.userEmail = null;
      localStorage.removeItem("acme_jwt");
      localStorage.removeItem("acme_user_email");
      updateAuthUI();
      showToast("Signed out.");
    });
  } else {
    statusEl.innerHTML = `<span class="subtitle">Public View (Sign in to manage events)</span>`;
  }
}

// ---------------------------------------------------------------------------
// Authentication Handlers
// ---------------------------------------------------------------------------

document.querySelectorAll("[data-auth-tab]").forEach((tab) => {
  tab.addEventListener("click", () => {
    document.querySelectorAll("[data-auth-tab]").forEach((t) => t.classList.remove("active"));
    tab.classList.add("active");
    const mode = tab.dataset.authTab;
    document.getElementById("login-form").classList.toggle("hidden", mode !== "login");
    document.getElementById("register-form").classList.toggle("hidden", mode !== "register");
  });
});

document.getElementById("register-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await apiRequest("/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        full_name: document.getElementById("reg-name").value,
        email: document.getElementById("reg-email").value,
        password: document.getElementById("reg-password").value,
      }),
    });
    showToast("Account created! You can now sign in.");
    e.target.reset();
    document.querySelector('[data-auth-tab="login"]').click();
  } catch (err) {
    showToast(err.message, "error");
  }
});

document.getElementById("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const email = document.getElementById("login-email").value;
  const password = document.getElementById("login-password").value;
  try {
    const formData = new URLSearchParams({ username: email, password });
    const data = await apiRequest("/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: formData,
    });
    state.token = data.access_token;
    state.userEmail = email;
    localStorage.setItem("acme_jwt", state.token);
    localStorage.setItem("acme_user_email", email);
    updateAuthUI();
    showToast("Signed in successfully!");
    e.target.reset();
  } catch (err) {
    showToast(err.message, "error");
  }
});

// ---------------------------------------------------------------------------
// Events CRUD, Search, Filtering & Pagination
// ---------------------------------------------------------------------------

async function loadEvents() {
  const params = new URLSearchParams({
    skip: String(state.page * PAGE_SIZE),
    limit: String(PAGE_SIZE),
  });
  const title = document.getElementById("search-title").value.trim();
  const eventDate = document.getElementById("filter-date").value;
  if (title) params.set("title", title);
  if (eventDate) params.set("date", eventDate);

  try {
    const events = await apiRequest(`/events?${params.toString()}`);
    renderEvents(events);
    document.getElementById("page-indicator").textContent = `Page ${state.page + 1}`;
    document.getElementById("prev-page-btn").disabled = state.page === 0;
    document.getElementById("next-page-btn").disabled = events.length < PAGE_SIZE;
  } catch (err) {
    showToast(err.message, "error");
  }
}

function renderEvents(events) {
  const grid = document.getElementById("events-grid");
  if (!events.length) {
    grid.innerHTML = `<div class="card"><p class="hint">No events found matching your criteria.</p></div>`;
    return;
  }

  grid.innerHTML = events
    .map((ev) => {
      const pct = Math.min(100, Math.round((ev.registered_count / ev.max_capacity) * 100));
      const isFull = ev.available_spots === 0;
      return `
        <article class="card event-card">
          <div>
            <div class="card-header">
              <h3>${escapeHtml(ev.title)}</h3>
              <span class="badge ${isFull ? "full" : ""}">
                ${isFull ? "Full" : `${ev.available_spots} spots left`}
              </span>
            </div>
            <p class="hint">${escapeHtml(ev.description)}</p>
            <div class="event-meta">
              <span>Date: <strong>${ev.event_date}</strong></span>
              <span>Location: <strong>${escapeHtml(ev.location)}</strong></span>
            </div>
          </div>

          <div>
            <div class="event-meta" style="justify-content: space-between; margin-bottom: 4px;">
              <span>Capacity</span>
              <span>${ev.registered_count} / ${ev.max_capacity}</span>
            </div>
            <div class="capacity-bar">
              <div class="capacity-fill ${isFull ? "full" : ""}" style="width: ${pct}%"></div>
            </div>
          </div>

          <div class="event-actions">
            <button class="btn btn-primary btn-sm" onclick="openRegistrations(${ev.id}, '${escapeAttr(ev.title)}')">
              Registrations
            </button>
            <button class="btn btn-ghost btn-sm" onclick='startEditEvent(${JSON.stringify(ev)})'>
              Edit
            </button>
            <button class="btn btn-danger btn-sm" onclick="removeEvent(${ev.id})">
              Delete
            </button>
          </div>
        </article>
      `;
    })
    .join("");
}

function escapeHtml(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function escapeAttr(str) {
  return escapeHtml(str).replace(/'/g, "&#39;");
}

document.getElementById("event-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const id = document.getElementById("event-id").value;
  const payload = {
    title: document.getElementById("event-title").value,
    description: document.getElementById("event-description").value,
    event_date: document.getElementById("event-date").value,
    location: document.getElementById("event-location").value,
    max_capacity: Number(document.getElementById("event-capacity").value),
  };

  try {
    if (id) {
      await apiRequest(`/events/${id}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      showToast("Event updated!");
    } else {
      await apiRequest("/events", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      showToast("Event created!");
    }
    resetEventForm();
    await loadEvents();
  } catch (err) {
    showToast(err.message, "error");
  }
});

window.startEditEvent = function (ev) {
  document.getElementById("event-id").value = ev.id;
  document.getElementById("event-title").value = ev.title;
  document.getElementById("event-description").value = ev.description;
  document.getElementById("event-date").value = ev.event_date;
  document.getElementById("event-location").value = ev.location;
  document.getElementById("event-capacity").value = ev.max_capacity;
  document.getElementById("event-form-title").textContent = `Edit Event #${ev.id}`;
  document.getElementById("event-submit-btn").textContent = "Save Changes";
  document.getElementById("cancel-edit-btn").classList.remove("hidden");
  window.scrollTo({ top: 0, behavior: "smooth" });
};

function resetEventForm() {
  document.getElementById("event-form").reset();
  document.getElementById("event-id").value = "";
  document.getElementById("event-form-title").textContent = "Create Event";
  document.getElementById("event-submit-btn").textContent = "Create Event";
  document.getElementById("cancel-edit-btn").classList.add("hidden");
}

document.getElementById("cancel-edit-btn").addEventListener("click", resetEventForm);

window.removeEvent = async function (eventId) {
  if (!confirm("Delete this event and all its registrations?")) return;
  try {
    await apiRequest(`/events/${eventId}`, { method: "DELETE" });
    showToast("Event deleted.");
    await loadEvents();
  } catch (err) {
    showToast(err.message, "error");
  }
};

// Filters & pagination buttons
document.getElementById("apply-filters-btn").addEventListener("click", () => {
  state.page = 0;
  loadEvents();
});
document.getElementById("clear-filters-btn").addEventListener("click", () => {
  document.getElementById("search-title").value = "";
  document.getElementById("filter-date").value = "";
  state.page = 0;
  loadEvents();
});
document.getElementById("prev-page-btn").addEventListener("click", () => {
  if (state.page > 0) {
    state.page -= 1;
    loadEvents();
  }
});
document.getElementById("next-page-btn").addEventListener("click", () => {
  state.page += 1;
  loadEvents();
});

// ---------------------------------------------------------------------------
// Event Registrations Modal
// ---------------------------------------------------------------------------

window.openRegistrations = async function (eventId, title) {
  state.activeEventId = eventId;
  document.getElementById("modal-event-title").textContent = title;
  document.getElementById("reg-modal").classList.remove("hidden");
  await loadRegistrations(eventId);
};

async function loadRegistrations(eventId) {
  try {
    const [ev, regs] = await Promise.all([
      apiRequest(`/events/${eventId}`),
      apiRequest(`/events/${eventId}/registrations`),
    ]);
    document.getElementById("modal-event-meta").textContent =
      `${ev.registered_count} / ${ev.max_capacity} registered (${ev.available_spots} spots remaining)`;

    const listEl = document.getElementById("registrations-list");
    if (!regs.length) {
      listEl.innerHTML = `<p class="hint">No attendees registered yet.</p>`;
      return;
    }
    listEl.innerHTML = regs
      .map(
        (r) => `
          <div class="reg-item">
            <div>
              <strong>${escapeHtml(r.employee_name)}</strong>
              <div class="hint" style="margin: 0;">
                ${escapeHtml(r.employee_email)}${r.department ? ` · ${escapeHtml(r.department)}` : ""}
              </div>
            </div>
            <button class="btn btn-danger btn-sm" onclick="cancelReg(${r.id})">Cancel</button>
          </div>
        `
      )
      .join("");
  } catch (err) {
    showToast(err.message, "error");
  }
}

document.getElementById("attendee-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!state.activeEventId) return;
  try {
    await apiRequest(`/events/${state.activeEventId}/registrations`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        employee_name: document.getElementById("att-name").value,
        employee_email: document.getElementById("att-email").value,
        department: document.getElementById("att-dept").value || null,
      }),
    });
    showToast("Attendee registered!");
    e.target.reset();
    await loadRegistrations(state.activeEventId);
    await loadEvents();
  } catch (err) {
    showToast(err.message, "error");
  }
});

window.cancelReg = async function (regId) {
  try {
    await apiRequest(`/registrations/${regId}`, { method: "DELETE" });
    showToast("Registration cancelled.");
    await loadRegistrations(state.activeEventId);
    await loadEvents();
  } catch (err) {
    showToast(err.message, "error");
  }
};

function closeModal() {
  document.getElementById("reg-modal").classList.add("hidden");
  state.activeEventId = null;
}

document.getElementById("close-modal-btn").addEventListener("click", closeModal);
document.getElementById("modal-backdrop").addEventListener("click", closeModal);

// Initialize UI on page load
updateAuthUI();
loadEvents();
