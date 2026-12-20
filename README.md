# Montra

Montra is a Linux-first infrastructure monitoring platform. A small agent on
each Linux machine reports CPU, memory, disk and network metrics to a FastAPI
backend, which stores them in PostgreSQL and serves them to a web dashboard.

## Current status

Implemented:

- **Agent** (`agent/`): collects a snapshot every ~6 seconds with `psutil`,
  prints it, and sends it to the backend with UTC timestamps. Besides CPU,
  memory, disk and network usage it reports evidence for investigations:
  load average, CPU user/system/iowait/steal, swap usage and activity, disk
  I/O and inodes for `/`, and per-interface network errors and drops. A
  metric the system can't provide is sent as `null`, never `0`.
- **Backend** (`backend/`): FastAPI with SQLAlchemy 2.x and Alembic.
  Stores snapshots in PostgreSQL and serves the latest snapshot and history.
  A deterministic **investigation engine** analyses one host's stored history
  over a time window with CPU, memory, disk and network rules and stores the
  findings.
- **Database**: PostgreSQL 18 in Docker Compose, schema managed by Alembic
  migrations.
- **Frontend** (`frontend/`): React dashboard with live-updating stat tiles,
  charts and a light/dark theme. The **Investigations** page starts
  investigations and lists recent ones; each result page shows the stored
  overall status, evidence quality, and every finding's measurements, rule
  conditions (Yes / No / Not evaluated) and any evidence that was unavailable.

Planned (not implemented):

- Server registration and multi-host selection (needs a hosts endpoint)
- Time-range queries for long histories
- Alerts and notifications
- Authentication

## Technology stack

| Area | Technology |
|------|------------|
| Agent | Python 3, psutil, standard-library `urllib` |
| Backend | Python 3, FastAPI, Uvicorn, Pydantic, SQLAlchemy 2.x, Alembic, psycopg 3 |
| Database | PostgreSQL 18 (Docker Compose) |
| Frontend | React, TypeScript, Vite, Tailwind CSS v4, shadcn/ui, Recharts, Lucide, TanStack Query |
| Testing | pytest (backend), unittest (agent), Vitest + React Testing Library (frontend) |

## Project structure

```text
montra/
├── agent/
│   ├── system_info.py        # Collects snapshots and runs the monitoring loop
│   ├── api_client.py         # Sends snapshots to the backend (HTTP POST)
│   ├── linux_metrics.py      # Investigation metrics; rate helpers; per-metric fault isolation
│   └── test_*.py             # unittest tests
├── backend/
│   ├── app/
│   │   ├── main.py           # FastAPI application, GET / and GET /health
│   │   ├── metrics.py        # Metrics API: models, POST, GET latest/history
│   │   ├── metric_series/    # GET series: one host's metrics over a window (raw or bucketed)
│   │   ├── thresholds.py     # Health thresholds and investigation limits (single source of truth)
│   │   ├── investigations/   # Evidence, rules, engine, storage and API for investigations
│   │   ├── models.py         # SQLAlchemy tables (metric_snapshots, servers)
│   │   └── database.py       # DATABASE_URL, engine, sessions, get_db()
│   ├── alembic/              # Database migrations (0001–0005)
│   ├── alembic.ini
│   ├── tests/                # pytest tests (no database needed)
│   │   └── integration/      # opt-in tests against a dedicated PostgreSQL test database
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── api/              # Typed API client
│   │   ├── hooks/            # TanStack Query hooks (polling)
│   │   ├── lib/              # Formatting, thresholds, chart data
│   │   ├── components/       # Dashboard, investigations, layout, theme, shadcn/ui
│   │   └── index.css         # Tailwind + light/dark theme tokens
│   ├── package.json
│   └── vite.config.ts        # Includes the /api dev proxy to the backend
├── docs/
│   └── architecture.md       # Architecture decisions
├── compose.yaml              # PostgreSQL service
├── .env.example              # Template for .env (database password)
└── README.md
```

## Prerequisites

- Linux (or WSL2)
- Python 3.10 or newer, with the `venv` module
- Node.js 20 or newer, with npm
- Docker with Docker Compose (for the database)

## Running Montra locally

Start the pieces in this order, each in its own terminal.

### 1. Database

```bash
cp .env.example .env   # then set a real password in .env
docker compose up -d
```

PostgreSQL listens on `localhost:5433`.

### 2. Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# The backend and Alembic read the connection from DATABASE_URL (never from files).
export DATABASE_URL='postgresql+psycopg://montra:<password>@localhost:5433/montra'

alembic upgrade head            # create or update the tables
uvicorn app.main:app --reload   # http://127.0.0.1:8000, docs at /docs
```

A database whose `servers` table existed before Alembic was introduced is
first marked as being at revision `0001` with `alembic stamp 0001`; see
`docs/architecture.md`.

### 3. Agent

```bash
cd agent
python3 -m venv .venv
source .venv/bin/activate
pip install psutil
python system_info.py           # Ctrl+C to stop
```

### 4. Frontend

```bash
cd frontend
npm install
npm run dev                     # http://localhost:5173
```

In development Vite forwards `/api/...` to the backend on port 8000, so the
backend needs no CORS configuration.

## API endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/` | Application information |
| GET | `/health` | API liveness check (does not check the database) |
| POST | `/api/v1/metrics` | Store a snapshot from the agent → `202 {"status": "accepted", "hostname": ...}` |
| GET | `/api/v1/metrics/latest?hostname=` | Newest snapshot (optionally for one host); `404` if none |
| GET | `/api/v1/metrics/history?limit=&hostname=` | Newest `limit` snapshots (default 100, max 1000), oldest first |
| GET | `/api/v1/metrics/series?hostname=&metric=&metric=&start=&end=&max_points=` | One host's metrics over `[start, end)` (timezone required, at most 7 days, 1–8 metrics, `max_points` 10–2000, default 500): the actual snapshots when they fit, otherwise fixed-length buckets with avg/min/max; reporting gaps listed, missing values `null`; `404` for an unknown host |
| GET | `/api/v1/thresholds` | Health thresholds: `{"cpu": {"warning": 75, "critical": 90}, "memory": ..., "disk": ...}` |
| POST | `/api/v1/investigations` | Investigate a host: `{"hostname", "scope": "all"\|"cpu"\|"memory"\|"disk"\|"network", "window_minutes": 5–1440 (15), "window_end"?}` → `201` with findings; `404` for an unknown host |
| GET | `/api/v1/investigations?hostname=&limit=` | Recent investigations, newest first (summaries; default 20, max 100) |
| GET | `/api/v1/investigations/{id}` | One investigation with all findings, most severe first; `404` if missing |

Timestamps are ISO 8601 in UTC. Interactive documentation is at
<http://127.0.0.1:8000/docs>.

Metric series example (encode `+` in an offset as `%2B`, or use `Z`):

```bash
curl -s 'http://127.0.0.1:8000/api/v1/metrics/series?hostname=web-01&metric=cpu_usage_percent&metric=disk_iops&start=2026-12-19T10:00:00Z&end=2026-12-19T10:15:00Z'
```

## Running tests

```bash
# Backend (from backend/, venv active; no database needed)
python -m pytest

# Agent (from agent/, venv active; HTTP is mocked)
python -m unittest discover -v

# Frontend (from frontend/)
npm test            # Vitest + React Testing Library
npm run typecheck   # TypeScript
npm run lint        # ESLint
npm run build       # production build into frontend/dist
```

### Optional: PostgreSQL integration tests

`backend/tests/integration/` checks the metric series SQL on a real server.
Without `MONTRA_TEST_DATABASE_URL` these tests are skipped. They only ever run
against a **dedicated test database**, never Montra's own: the run stops
unless the database name ends in `_test`, it differs from `DATABASE_URL`'s
host/port/database, the server confirms a `_test` name, and the marker table
below exists. Every test is rolled back, so even the test database keeps no
rows. Set it up once:

```bash
docker compose exec postgres createdb -U montra montra_test
docker compose exec postgres psql -U montra -d montra_test \
  -c "CREATE TABLE montra_test_database_marker (purpose text NOT NULL DEFAULT 'pytest only');"
```

Then, from `backend/` (the tests apply the migrations to that database):

```bash
MONTRA_TEST_DATABASE_URL='postgresql+psycopg://montra:<password>@localhost:5433/montra_test' \
  python -m pytest -m postgres
```
