# Montra

Montra is a Linux-first infrastructure monitoring platform. Its goal is to give
visibility into Linux machines through a web dashboard.

## Objectives

These are long-term goals. **None of them is implemented yet.**

- Server registration and management
- CPU, RAM, disk and network monitoring
- Historical performance metrics
- Server health monitoring
- Alerts and notifications

## Current status

**Milestone: Backend Foundation**

Implemented:

- PostgreSQL 18 database defined in Docker Compose (not yet used by the backend)
- Minimal FastAPI application with two endpoints (`/` and `/health`)
- Automated tests for both endpoints

Planned (not implemented):

- Database integration in the backend
- Monitoring features listed under [Objectives](#objectives)
- Monitoring agent for Linux machines
- React frontend

## Technology stack

| Area | Technology | Status |
|------|------------|--------|
| Backend | Python 3, FastAPI, Uvicorn | In use |
| Database | PostgreSQL 18 (Docker Compose) | Running, not yet connected to the backend |
| Testing | pytest | In use |
| Frontend | React, TypeScript, Vite | Planned |
| Tooling | Git, Docker Compose, Postman | Postman planned for a later milestone |

## Project structure

```text
montra/
├── backend/
│   ├── app/
│   │   ├── __init__.py      # Marks app/ as a Python package
│   │   └── main.py          # FastAPI application and endpoints
│   ├── tests/
│   │   └── test_main.py     # Endpoint tests
│   ├── requirements.txt     # Python dependencies
│   └── .gitignore           # Ignores virtual env and Python caches
├── docs/
│   └── architecture.md      # Architecture decisions
├── README.md
├── compose.yaml             # PostgreSQL service
├── .env                     # Local secrets (not committed)
├── .env.example             # Template for .env
└── .gitignore
```

## Prerequisites

- Linux (or WSL2)
- Python 3.10 or newer, with the `venv` module
- Docker with Docker Compose (only needed for the database)

## Local backend setup

Run these commands from the `backend/` directory:

```bash
cd backend

# Create an isolated Python environment in backend/.venv
python3 -m venv .venv

# Activate it (your prompt will show "(.venv)")
source .venv/bin/activate

# Install the dependencies into the virtual environment
pip install -r requirements.txt
```

Run `deactivate` to leave the virtual environment.

## Running the development server

With the virtual environment active, from `backend/`:

```bash
uvicorn app.main:app --reload
```

The API is served at <http://127.0.0.1:8000>. `--reload` restarts the server
when code changes. Use it for development only.

FastAPI also generates interactive API documentation:

- Swagger UI: <http://127.0.0.1:8000/docs>
- ReDoc: <http://127.0.0.1:8000/redoc>

## API endpoints

| Method | Path | Description | Example response |
|--------|------|-------------|------------------|
| GET | `/` | Application information | `{"application": "Montra", "status": "running", "version": "0.1.0"}` |
| GET | `/health` | API liveness check | `{"status": "ok"}` |

`/health` only confirms that the API process is responding. It does not check
the database yet.

## Running tests

With the virtual environment active, from `backend/`:

```bash
python -m pytest
```

Use `python -m pytest` rather than plain `pytest`: it adds the current
directory (`backend/`) to Python's import path, so the tests can import the
`app` package.

## Database

The PostgreSQL service is defined in `compose.yaml`. To set it up:

```bash
cp .env.example .env   # then set a real password in .env
docker compose up -d
```

It listens on `localhost:5433`. The backend does not connect to it yet.
