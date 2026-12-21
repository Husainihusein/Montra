# Montra

Montra is a Linux-first monitoring and investigation platform. A small Python agent
reports a machine's CPU, memory, disk and network metrics to a FastAPI backend, which
stores them in PostgreSQL and serves a React dashboard. On request, a deterministic
investigation engine analyses a time window of stored metrics and explains what it found,
and Guided Investigation turns each finding into step-by-step, evidence-based guidance
with read-only Linux commands and lessons.

Montra **never runs commands or changes the monitored machine**. It shows what it
measured, what that could mean, and what a person could check or do next.

## Objectives

- Show the health of a Linux machine at a glance, with history.
- Explain problems from stored evidence, with every conclusion traceable to the
  measurements and rule conditions behind it.
- Teach: help someone new to Linux operations understand a finding, check it on the
  machine with safe commands, and decide what to do.

## MVP capabilities

| Area | What works today |
|---|---|
| **Monitoring agent** | One snapshot about every 6 s: CPU usage and time breakdown (user, system, iowait, steal), load average, memory and swap (usage and activity), disk space, inodes and I/O for `/`, network throughput and per-interface errors and drops. Unavailable metrics are sent as `null`, never `0`. |
| **Dashboard** (`/`) | Stat tiles, CPU / memory / network / disk charts and recent samples for the most recently reporting host; time range (last 100 / 300 / 1000 samples) and refresh interval; light and dark theme; loading, empty and backend-unreachable states. |
| **Investigations** (`/investigations`) | Start an investigation for a host, scope (all, CPU, memory, disk, network) and window (5 min to 24 h); history of past investigations. |
| **Investigation results** (`/investigations/:id`) | Overall status and evidence quality, findings by category, each with measurements, rule conditions, evidence references and charts of the measurements over the window. |
| **Guided Investigation** | Per-finding guidance in five stages: Understand, Learn, Investigate, Interpret, Resolve. See [docs/guided-investigation.md](docs/guided-investigation.md). |
| **Lessons** (`/learn/:key`) | 14 lessons covering the concepts behind every rule, with terms, read-only commands and how to read their output. |

## Supported environment

- **Monitored machines:** Linux. Developed and verified on WSL2 (kernel 6.x). Physical
  machines, virtual machines and containers are supported with the limitations listed
  under [Known limitations](#known-limitations).
- **Montra itself:** runs locally for one user, in one of two ways: PostgreSQL, the
  backend and the frontend all in Docker Compose (see
  [Running Montra with Docker Compose](#running-montra-with-docker-compose)), or the
  backend and frontend as development processes with only PostgreSQL in Docker. The agent
  always runs directly on the monitored machine. There is no production deployment,
  authentication or multi-user support yet.

## Technology stack

Versions are the ones installed and tested in this repository.

| Area | Technology |
|------|------------|
| Agent | Python 3.14, psutil 7.2, standard-library `urllib` |
| Backend | Python 3.14, FastAPI 0.168, Uvicorn 0.57, Pydantic 2.14, SQLAlchemy 2.1, Alembic 1.20, psycopg 3.3 |
| Database | PostgreSQL 18 (Docker Compose) |
| Containers | Docker Compose: backend on `python:3.14-slim`; frontend built with Node 24 and served by Nginx (`nginxinc/nginx-unprivileged:stable-alpine`) |
| Frontend | React 19.3, TypeScript 6.0, Vite 8.4, React Router 8.5, Tailwind CSS 4.3, shadcn/ui (Radix), Recharts 3.8, TanStack Query 5, Lucide |
| Testing | pytest 9 (backend), unittest (agent), Vitest 5 + React Testing Library (frontend), ESLint 10 |

`backend/requirements.txt` and `frontend/package.json` hold the version ranges; the agent
needs only `psutil`. Older Python versions have not been tested.

## Architecture in brief

```text
 Linux machine                Montra backend (one process)               Browser
┌──────────────┐   POST     ┌──────────────────────────────┐   JSON   ┌────────────────┐
│ agent        │  snapshot  │ FastAPI modular monolith     │  /api/*  │ React + Vite   │
│ (psutil)     ├───────────►│  metrics, metric_series,     │◄────────►│  dashboard     │
└──────────────┘  every ~6s │  thresholds                  │          │  investigations│
                            │  investigations (13 rules)   │          │  guidance      │
                            │  guidance (five stages)      │          │  lessons       │
                            │  learning (lessons, safety)  │          └────────────────┘
                            └──────────────┬───────────────┘
                                           │ SQL (psycopg 3)
                                  ┌────────▼────────┐
                                  │ PostgreSQL 18   │
                                  │ (Docker volume) │
                                  └─────────────────┘
```

Metrics become findings, and findings get guidance, like this:

1. The agent stores a snapshot every ~6 s (`POST /api/v1/metrics`).
2. An investigation reads one host's snapshots in a time window, runs 13 deterministic
   rules and stores the findings (status, measurements, rule conditions, evidence).
3. When a finding is opened, the guidance module picks a pre-written variant from the
   stored finding alone (rule, status and rule conditions) and fills it with that
   finding's measurements, lessons and read-only commands. Nothing is generated.

See [docs/architecture.md](docs/architecture.md) for the full architecture and
[docs/guided-investigation.md](docs/guided-investigation.md) for the guidance design.

## Project structure

```text
montra/
├── agent/
│   ├── system_info.py        # Collects snapshots and runs the monitoring loop
│   ├── api_client.py         # Sends snapshots to the backend (HTTP POST)
│   ├── linux_metrics.py      # Investigation metrics, rate helpers, per-metric fault isolation
│   └── test_*.py             # unittest tests
├── backend/
│   ├── app/
│   │   ├── main.py           # FastAPI application, GET / and GET /health, routers
│   │   ├── metrics.py        # Metrics API: POST a snapshot, GET latest / history
│   │   ├── metric_series/    # GET series: one host's metrics over a window (raw or bucketed)
│   │   ├── thresholds.py     # Health thresholds and investigation limits (single source of truth)
│   │   ├── investigations/   # Evidence, 13 rules, engine, storage and API
│   │   ├── learning/         # Lessons (content/), command safety allowlist, lessons API
│   │   ├── guidance/         # Guided Investigation: content/, model, selection, resolver, API
│   │   ├── models.py         # SQLAlchemy tables
│   │   └── database.py       # DATABASE_URL, engine, sessions, get_db()
│   ├── alembic/              # Database migrations (0001–0005)
│   ├── tests/                # pytest tests (no database needed)
│   │   └── integration/      # opt-in tests against a dedicated PostgreSQL test database
│   ├── Dockerfile            # Backend image (Uvicorn, non-root)
│   └── requirements.txt
├── frontend/                 # React app; see frontend/README.md
│   ├── src/
│   │   ├── api/              # Typed API client, one function per endpoint
│   │   ├── hooks/            # TanStack Query hooks
│   │   ├── lib/              # Formatting, status, chart and evidence helpers
│   │   └── components/       # dashboard, investigations, guidance, learn, theme, ui
│   ├── vite.config.ts        # Includes the /api dev proxy to the backend
│   ├── Dockerfile            # Two-stage image: Node build, then Nginx serving dist/
│   └── nginx.conf            # Serves the app and proxies /api/ to the backend container
├── docs/
│   ├── architecture.md       # Architecture and decisions
│   └── guided-investigation.md  # Guided Investigation design and content rules
├── compose.yaml              # PostgreSQL, backend and frontend services
├── .env.example              # Template for .env (POSTGRES_PASSWORD, DATABASE_URL)
└── README.md
```

## Prerequisites

- Linux or WSL2
- Python 3 with the `venv` module (developed and tested with Python 3.14)
- Node.js 22.12 or newer (Vitest requires it; Vite alone needs 20.19+), with npm
- Docker with Docker Compose, for PostgreSQL (or for the whole stack)

## Running Montra with Docker Compose

Runs PostgreSQL, the backend and the frontend as containers. Only the agent runs outside
Docker (see [3. Agent](#3-agent) below).

```bash
cp .env.example .env                        # then replace change_me with a strong password
docker compose up -d --build                # build the images and start all three services
docker compose ps                           # wait until every service is "healthy"
docker compose exec backend alembic upgrade head   # create or update the tables
```

`.env` holds two settings and is ignored by Git:

- `POSTGRES_PASSWORD`: the database password, applied only when the `montra_pgdata` volume
  is first created.
- `DATABASE_URL`: how the backend container reaches PostgreSQL, through the Compose
  network (`postgres:5432`). The example reuses `${POSTGRES_PASSWORD}`, so the two match.
  A password containing characters such as `@ : / ? # %` must be URL-encoded here.

Compose refuses to start if either is missing. Neither is built into an image.

| URL | What |
|---|---|
| <http://localhost:8080/> | The application (dashboard, investigations, lessons) |
| <http://127.0.0.1:8001/docs> | Interactive API documentation (backend container) |
| `localhost:5433` | PostgreSQL, for `psql` or database tools |

Every port is published on `127.0.0.1` only. The frontend container is Nginx serving the
production build: it answers the app's routes (`/investigations/42`, `/learn/swap`) with
`index.html` and forwards `/api/...` to the backend container unchanged, so the browser
only talks to `localhost:8080` and the backend needs no CORS configuration, exactly as with
Vite's development proxy.

Everyday commands:

```bash
docker compose up -d --build    # rebuild after changing backend or frontend code
docker compose logs -f backend  # follow one service's log (postgres, backend, frontend)
docker compose down             # stop and remove the containers; data stays in the volume
```

**The agent** runs on the host, not in Docker (it measures the machine it runs on). Set
it up as in [3. Agent](#3-agent) below, then point it at the backend container's port:

```bash
cd agent && source .venv/bin/activate
MONTRA_METRICS_URL=http://127.0.0.1:8001/api/v1/metrics python system_info.py
```

## Running Montra locally for development

Start the pieces in this order, each in its own terminal. Code changes take effect
immediately (Uvicorn `--reload`, Vite hot reload), with no image rebuild.

### 1. Environment and database

```bash
cp .env.example .env            # then replace change_me with a strong password
docker compose up -d postgres   # PostgreSQL 18 on localhost:5433, data in the montra_pgdata volume
docker compose ps               # wait until the service is "healthy"
```

`.env` is ignored by Git. Compose refuses to start if `POSTGRES_PASSWORD` or
`DATABASE_URL` is missing. The `DATABASE_URL` in `.env` is the backend container's
(`postgres:5432`); a backend running on the host connects through `localhost:5433`
instead, as shown next.

### 2. Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# The backend and Alembic read the connection only from DATABASE_URL.
# Use the password from .env; it is never stored in code or config files.
export DATABASE_URL='postgresql+psycopg://montra:<password>@localhost:5433/montra'

alembic upgrade head            # create or update the tables
uvicorn app.main:app --reload   # http://127.0.0.1:8000, interactive docs at /docs
```

A database whose `servers` table existed before Alembic was introduced is first marked
as being at revision `0001` with `alembic stamp 0001`; see `docs/architecture.md`.

### 3. Agent

```bash
cd agent
python3 -m venv .venv
source .venv/bin/activate
pip install psutil
python system_info.py           # Ctrl+C to stop
```

The agent sends snapshots to `http://127.0.0.1:8000/api/v1/metrics`, the local backend,
and prints the address when it starts. Set `MONTRA_METRICS_URL` to send elsewhere, for
example to the Docker backend:

```bash
MONTRA_METRICS_URL=http://127.0.0.1:8001/api/v1/metrics python system_info.py
```

The value must be an `http://` or `https://` URL; anything else stops the agent at start-up
with an error naming the variable. The agent runs as an ordinary user on the machine it
monitors: it needs no root, no special permissions and no Docker access.

### 4. Frontend

```bash
cd frontend
npm install
npm run dev                     # http://localhost:5173
```

In development Vite forwards `/api/...` to the backend on port 8000, so the backend needs
no CORS configuration.

### 5. Open the application

| URL | What |
|---|---|
| <http://localhost:5173/> | Dashboard |
| <http://localhost:5173/investigations> | Start and browse investigations |
| <http://localhost:5173/learn/load-average> | A lesson (every finding links to its lessons) |
| <http://127.0.0.1:8000/docs> | Interactive API documentation |

The dashboard needs a few snapshots before charts appear. An investigation needs enough
history for its window: with less than half the expected snapshots, findings are
`unknown` rather than healthy.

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

`backend/tests/integration/` checks the metric series SQL on a real server. Without
`MONTRA_TEST_DATABASE_URL` these tests are skipped. They only ever run against a
**dedicated test database**, never Montra's own: the run stops unless the database name
ends in `_test`, it differs from `DATABASE_URL`'s host/port/database, the server confirms
a `_test` name, and the marker table below exists. Every test is rolled back, so even the
test database keeps no rows. Set it up once:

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
| GET | `/api/v1/investigations/{id}/findings/{finding_id}/guidance` | Guided Investigation for one stored finding (five stages), or the lesson's status guidance when the finding has no guide; `404` if either is missing |
| GET | `/api/v1/lessons` | Every lesson's latest version, in learning order |
| GET | `/api/v1/lessons/{key}?version=` | One lesson, latest version by default; older versions stay available with `?version=N`; `404` if missing |

Timestamps are ISO 8601 in UTC. Metric series example (encode `+` in an offset as `%2B`,
or use `Z`):

```bash
curl -s 'http://127.0.0.1:8000/api/v1/metrics/series?hostname=web-01&metric=cpu_usage_percent&metric=disk_iops&start=2026-12-19T10:00:00Z&end=2026-12-19T10:15:00Z'
```

## Operations

- **Collection interval:** each snapshot takes a 1 s CPU measurement, then the agent
  waits 5 s (`COLLECTION_INTERVAL`), so about one snapshot every 6 s. Investigations
  expect this 6 s interval (`INVESTIGATION_LIMITS`) and measure coverage against it.
- **Agent connection:** the agent POSTs each snapshot with a 5 s timeout. A failed send is
  printed (`[Backend] Could not reach backend: ...`) and that snapshot is dropped: there
  is no retry or local buffer, so a backend outage becomes a gap in the history, which
  investigations report as missing evidence. The agent keeps running and resumes sending
  when the backend is back. Rates (throughput, swap and disk I/O, network errors) need two
  readings, so the first snapshot after the agent starts has `null` rates.
- **Data retention:** none yet. Snapshots and investigations are kept until deleted by
  hand; nothing expires automatically. At one snapshot every 6 s that is about 14,400
  rows per host per day.
- **Persistence:** PostgreSQL data lives in the named Docker volume `montra_pgdata`, which
  survives `docker compose down` and container recreation. `docker compose down -v`
  **deletes the volume and all stored data**.
- **Investigations are stored results.** An investigation never changes after it is
  created; guidance is resolved from the stored finding each time it is opened, so it
  reflects the current guidance content.

### Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| `docker compose up` fails with `POSTGRES_PASSWORD must be set in .env` or `DATABASE_URL must be set in .env` | Create `.env` from `.env.example` and set a password; an older `.env` may lack `DATABASE_URL`. |
| Port 8080 or 8001 already in use | Stop what uses it, or change the host port (the first number) in `compose.yaml`. |
| The app on port 8080 shows "Backend unreachable" | The backend container is not running or not healthy yet: check `docker compose ps` and `docker compose logs backend`. Nginx answers API calls with `502` until the backend is back. |
| Code changes do not appear on port 8080 or 8001 | The containers run the code they were built from: `docker compose up -d --build`. |
| Backend container keeps restarting, or its log shows `password authentication failed` | `DATABASE_URL` in `.env` does not match the database password, or the password needs URL-encoding there. |
| Port 5433 already in use | Another PostgreSQL or container uses it: stop it, or change the host port in `compose.yaml` and in `DATABASE_URL`. |
| Backend error `DATABASE_URL is not set` | Export `DATABASE_URL` in the backend's terminal before `alembic` or `uvicorn`. |
| `password authentication failed` | `DATABASE_URL`'s password differs from `.env`. The password is only applied when the volume is first created: changing `.env` later does not change it. |
| API returns `500` and the log mentions a missing table or column | Run `alembic upgrade head`. |
| Agent prints `Could not reach backend` | Check the address it printed at start-up: the local backend is on port 8000 (the default), the Docker backend on 8001 (`MONTRA_METRICS_URL=http://127.0.0.1:8001/api/v1/metrics`). |
| Agent prints that a metric is unavailable | That metric is not provided in this environment (common in containers and WSL2); it is sent as `null` and its findings become `unknown`. |
| Dashboard on port 5173 shows "Backend unreachable" | The local backend is not running, or Vite's proxy cannot reach `127.0.0.1:8000`. |
| Dashboard shows "No metrics yet" | The agent has not sent a snapshot yet. |
| Investigation findings are mostly `unknown` | The window has too few snapshots: run the agent longer, or choose a shorter window. |

## Known limitations

- **Local, single-user, no authentication.** `POST /api/v1/metrics` accepts snapshots from
  anyone who can reach it. Keep the backend bound to `127.0.0.1` (Uvicorn's default) and
  do not expose it to a network. Compose publishes PostgreSQL (`5433`), the backend
  (`8001`) and the frontend (`8080`) on `127.0.0.1` only, so other machines cannot reach
  them.
- **Local containers only.** The Docker setup is for running Montra on one machine: no
  TLS, no authentication, and migrations are run by hand
  (`docker compose exec backend alembic upgrade head`).
- **One host at a time in the UI.** The dashboard shows the most recently reporting host;
  investigations can target any host by name. There is no host list or registration.
- **Agent and backend on the same machine.** The agent can send to any address
  (`MONTRA_METRICS_URL`), but the backend has no authentication and listens on
  `127.0.0.1` only, so in practice it monitors the machine the backend runs on.
- **No data retention, alerts or notifications.**
- **What Montra measures:** disk metrics cover only the filesystem and block device holding
  `/`. Network errors and drops are per interface (excluding `lo` and `veth*`, at most
  16); network throughput is a total over all interfaces, loopback included, so local
  traffic counts as both sent and received. Montra does not measure network latency, packet
  loss on the path, or per-process resource use.
- **Environment:** in containers, many host metrics are unavailable or describe the
  container's view; on WSL2, the network card and disks are virtual, and `/mnt/c` is a
  `9p` filesystem whose waits are not counted as iowait on 6.x kernels.
- **Guidance coverage:** every status of every current rule has guidance. Findings stored
  by older rule versions (for example `memory.swap` v1) show the lesson's status guidance
  instead. When a finding names several interfaces, command cards show the marked
  example `eth0` instead of a real interface; on a machine where eth0 exists but is not
  the interface behind the guidance, the example can point to the wrong one (known
  improvement). The lessons index page (`/learn`) is a placeholder; lessons are reached from
  findings or by URL.
