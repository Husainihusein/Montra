# Montra Architecture

This document records the architectural decisions made so far. Anything
marked **Planned** has not been implemented.

## Modular monolith

Montra's backend is a single deployable application: one codebase, one
process, one database. Inside it, code will be organized into modules by
feature area (for example servers, metrics, alerts). Each module owns its own
logic, and the boundaries between modules are kept clear.

Why this approach:

- One application is simpler to develop, test, deploy and debug than several
  services.
- Clear module boundaries keep the code maintainable as it grows.
- A well-separated module could be extracted into its own service later, if
  that is ever needed.

**Current state:** the backend is a single `app/main.py` file. Feature modules
will be introduced when there is a feature that needs one.

## Three-tier architecture

Montra is split into three tiers, each with one responsibility:

```text
┌──────────────────────┐
│ Presentation tier    │  React + TypeScript + Vite       (Planned)
│ Web dashboard        │
└──────────┬───────────┘
           │ HTTP / JSON
┌──────────▼───────────┐
│ Application tier     │  FastAPI + Uvicorn               (Implemented: minimal)
│ Backend API          │
└──────────┬───────────┘
           │ SQL
┌──────────▼───────────┐
│ Data tier            │  PostgreSQL 18 (Docker Compose)  (Running, not yet connected)
│ Database             │
└──────────────────────┘
```

### Frontend (presentation tier): Planned

- Displays servers, metrics and alerts to the user.
- Communicates only with the backend API. It never accesses the database
  directly.
- Contains no business rules.

### Backend (application tier): Implemented (minimal)

- Exposes an HTTP API that returns JSON.
- Contains the business logic (for example, deciding when a server is
  unhealthy or an alert should fire).
- Is the only component that reads from and writes to the database.

### Database (data tier): Running, not yet connected

- Stores data persistently in the `montra_pgdata` Docker volume.
- Will store data such as registered servers and historical metrics.
- Is reachable only through the backend.

## Monitoring agent: Planned

A monitoring agent will run on each monitored Linux machine. It will collect
system metrics (CPU, RAM, disk, network) and send them to the backend API.

Not yet decided: the agent's implementation language, how it authenticates,
how often it reports, and the exact data format.

## Communication between components

| From | To | Protocol | Status |
|------|----|----------|--------|
| Frontend | Backend | HTTP, JSON | Planned |
| Monitoring agent | Backend | HTTP, JSON | Planned |
| Backend | Database | PostgreSQL protocol (SQL) | Planned |

The backend is the central component: every other component talks to it, and
only it talks to the database.

## Current development scope

**Milestone: Backend Foundation**

- Minimal FastAPI application with `GET /` and `GET /health`.
- Automated endpoint tests using pytest and FastAPI's `TestClient`.
- PostgreSQL defined in Docker Compose but not used by the backend.

Out of scope for this milestone: database access, data models, migrations,
authentication, the monitoring agent, the frontend, and containerizing the
backend.
