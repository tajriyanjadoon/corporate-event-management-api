# AI Usage Documentation

In accordance with Section 7 (**AI Usage Policy**) of the assignment brief, this document transparently records the AI tools, models, configuration, and prompts used as a development assistant for this project.

## Tools & Models Used
- **Tool**: Antigravity (Google DeepMind agentic coding assistant)
- **Model**: Gemini (Medium effort)
- **Environment**: Windows 11, Python 3.11.9, VS Code / local workspace

## Configuration
- Used standard workspace development tools with local Python 3.11 virtual environment (`.venv`) and Git CLI.
- All generated code was verified locally via `pytest -v` (13/13 passing tests) and live Uvicorn server inspection.

## Summary of Prompts Used
1. Provided the full Assignment #3 Corporate Event Management System (FastAPI) brief and PDF requirements, requesting a clean backend implementation following the Bookstore project architecture (`db.py`, `models.py`, `schemas.py`, `services.py`, `main.py`) along with bonus features (pagination, search/filtering, JWT authentication, async SQLAlchemy 2.0, pytest unit tests), an optional demo frontend, Git feature-branch workflow, and documentation.

## Chat History & Understanding
- The full conversation transcript is preserved locally and can be exported/attached alongside the submission.
- Every module (`db.py`, `models.py`, `schemas.py`, `auth.py`, `services.py`, `main.py`, `tests/test_api.py`, and `frontend/`) has been reviewed and structured with clear comments and docstrings so every line can be explained in detail during the project demo video.
