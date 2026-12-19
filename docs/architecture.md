# Montra Architecture

This document records the architectural decisions made so far. Anything
marked **Planned** has not been implemented.

## Overview

```text
┌──────────────────────┐
│ Monitoring agent     │  Python + psutil, one per Linux machine
└──────────┬───────────┘
           │ HTTP POST /api/v1/metrics (JSON, every ~6 s)
┌──────────▼───────────┐        HTTP GET /api/v1/metrics/latest|history
│ Backend API          │◄──────────────────────────────────┐
│ FastAPI + SQLAlchemy │                                    │
└──────────┬───────────┘                         ┌──────────┴───────────┐
           │ SQL (psycopg 3)                     │ Frontend dashboard   │
┌──────────▼───────────┐                         │ React + Vite         │
│ PostgreSQL 18        │                         └──────────────────────┘
│ (Docker Compose)     │
└──────────────────────┘
```

The backend is the central component: the agent and the frontend talk only to
it, and only it talks to the database.

## Modular monolith

Montra's backend is a single deployable application: one codebase, one
process, one database. Inside it, code is organized into modules by feature
area. Each module owns its own logic, and the boundaries between modules are
kept clear.

Why this approach:

- One application is simpler to develop, test, deploy and debug than several
  services.
- Clear module boundaries keep the code maintainable as it grows.
- A well-separated module could be extracted into its own service later, if
  that is ever needed.

**Current state:** `app/metrics.py` is the first feature module (its Pydantic
models, conversion functions and endpoints, on one `APIRouter`), and
`app/thresholds.py` the second. `app/main.py` creates the application and
includes the routers. Database setup lives in
`app/database.py` and the SQLAlchemy tables in `app/models.py`.

## Monitoring agent: Implemented

- Runs on each monitored Linux machine (`agent/system_info.py`).
- Collects CPU, memory, disk (`/`) and network counters with `psutil`, and
  calculates network throughput from consecutive readings using
  `time.monotonic()`.
- Every ~6 seconds (1 s CPU measurement + 5 s interval) it prints a report and
  POSTs the snapshot as JSON (`agent/api_client.py`, standard-library `urllib`).
- Timestamps are UTC, ISO 8601 with offset (`2026-12-18T03:43:42+00:00`).
- **Investigation metrics** (`agent/linux_metrics.py`) are collected alongside
  the basics. Each snapshot keeps its raw cumulative counters (internal, never
  sent), and the next snapshot turns them into rates with `rate_per_second()`;
  a first sample or a counter reset gives `None`. Each metric is wrapped in
  `safe_collect()`, so an unsupported metric (WSL, containers) becomes `None`
  fields with a single warning instead of stopping the snapshot.
  - **CPU:** one `cpu_times_percent(interval=1)` measurement gives both
    `usage_percent` (100 − idle − iowait, the same formula as
    `psutil.cpu_percent`) and the user/system/iowait/steal split, so the agent
    still waits only 1 s per snapshot. Load average (1/5/15 min) comes from
    `os.getloadavg()`.
  - **Memory:** swap total/used/% from `psutil.swap_memory()` (the percentage
    is `None` when no swap is configured). Swap-in/out rates come from
    `pswpin`/`pswpout` in `/proc/vmstat` times the real page size, read
    directly because psutil reports 0 when those counters are missing and
    assumes 4 KiB pages.
  - **Disk:** I/O rates and IOPS are measured for the block device holding
    `/` only (psutil's all-disk total also counts `ram*`/`loop*` and stacked
    devices). The device is found via `stat("/")` → `/sys/dev/block/MAJ:MIN`
    (which handles `/dev/root`), falling back to the mount table's device with
    symlinks resolved (LVM `/dev/mapper/*` → `dm-N`); the name is accepted only
    if it is a key of `disk_io_counters(perdisk=True)`, otherwise `None`
    (e.g. overlay in a container). Inodes come from `os.statvfs` like `df -i`;
    a filesystem reporting 0 inodes (btrfs) gives `None`.
  - **Network:** errors and drops per interface during each sample, from
    `net_io_counters(pernic=True)`. `lo` and `veth*` (container ends) are
    skipped; physical-looking interfaces are listed before bridges, capped
    at 16. An interface's first sample (or a counter reset) has `None`
    counts. Existing total throughput is unchanged.
- Failed sends are reported and skipped; the agent keeps running. There are no
  retries or buffering yet.
- Not yet decided: authentication.

## Backend (application tier): Implemented

- Exposes an HTTP API that returns JSON.
- Validates input with Pydantic. Timestamps without a timezone are treated as UTC.
- The investigation metrics added in Phase 1 are **optional** (default `None`),
  so agents that do not send them keep working. `None` always means "not
  available" and is never turned into `0`. They are range-checked:
  percentages 0–100; load, sizes, throughput and IOPS non-negative; inode
  and error/drop counts non-negative integers; at most 32 interfaces.
- `POST /api/v1/metrics` flattens the nested snapshot into one
  `metric_snapshots` row and commits it; database errors roll back and return
  a generic `500` (details only in the server log).
- `GET /api/v1/metrics/latest` and `/history` share one query (newest first,
  `timestamp DESC, id DESC`, optional `hostname` filter); history is returned
  oldest first for charts.
- `snapshots_in_window_query(hostname, start, end)` returns one host's
  snapshots in a half-open time range `[start, end)`, oldest first. It is
  not exposed as an endpoint yet; it is the basis for investigation windows.
  A time window (rather than "the last N rows") means an agent outage shows
  up as missing data instead of silently pulling in older samples. Both
  times must be timezone-aware, so nothing depends on the database
  session's timezone.
- **Thresholds** (`app/thresholds.py`) are the single source of truth for
  health limits (CPU 75/90 %, memory 80/90 %, disk 80/90 %; a value exactly
  on a limit counts as reaching it). `GET /api/v1/thresholds` serves them to
  the dashboard, and `status_for()` will be used by the investigation engine,
  so the dashboard and investigation results always agree. They are defined
  in code, not the database, and need no database connection.
- Sessions come from the `get_db()` dependency: one session per request,
  always closed. The engine is created on first use, so the app imports
  without `DATABASE_URL` (tests need no database).
- The database URL comes only from the `DATABASE_URL` environment variable.

## Investigation engine: Implemented (API only)

A deterministic, history-based analysis of one host over a time window, in
the `app/investigations/` package. No AI, no agent diagnostics and no
remediation: it only reads stored metrics.

```text
POST /api/v1/investigations
  → service: host exists? → snapshots_in_window_query (host/time index)
  → evidence.build_evidence: rows → Samples → EvidenceBundle
  → engine.run_rules: 13 pure rules → Findings (sorted, versioned)
  → one transaction: investigation + all findings (rollback on any failure)
```

- **Pure core.** `evidence.py`, `rules/` and `engine.py` never touch the
  database, so every rule is tested with hand-built samples. Rules never read
  each other's results; a correlation rule (iowait and disk I/O) reads both
  metrics from the evidence itself.
- **Coverage against the expected interval.** The agent's expected interval
  (6 s) is configured in `INVESTIGATION_LIMITS` and recorded with each
  investigation. Coverage is samples received ÷ samples expected, so an
  outage or sparse reporting can never look like complete data; observed
  intervals are only used to find gaps (including before the first and after
  the last sample).
- **Unknown is never healthy.** A metric needs at least 10 values covering at
  least 50 % of the expected samples; otherwise its rule is `unknown`, with
  the exact reason in its reasoning. `overall_status` combines the health
  findings (the evidence-coverage finding is excluded) with the priority
  `critical` > `warning` > `info` > `unknown` > `ok`: any unknown health
  finding without a critical, warning or info one makes it `unknown`, only
  all-ok gives `ok`, and no health findings gives `unknown` (engine 1.2.0;
  earlier engines reported `ok` for a mix of ok and unknown, and stored
  investigations keep the value they were created with). `status_counts`
  always shows how many findings were unknown.
- **Statuses:** `critical` > `warning` > `info` (notable, not a problem) >
  `ok`, plus `unknown`.
- **Rules (v1):** evidence coverage; CPU utilisation, load per logical CPU,
  iowait, user/system split, steal; memory pressure (usage is already
  measured from *available* memory, so cache is never counted; critical only
  with active swap-in) and swap; disk space, inodes, I/O activity (never a
  warning alone: device capacity is unknown) and iowait correlation (a
  *likely* bottleneck, never a confirmed cause; too few paired samples or
  constant values give unknown or an unevaluated check); per-interface
  network errors and drops.
- **Built for learning.** Each finding has structured `observations` (stable
  key, metric, aggregation, value, unit), `reasoning` (each check with value,
  operator, threshold and passed / failed / not evaluated), `evidence_refs`
  (series, peak snapshot, device, interface, time window) and a `lesson_key`.
  Lesson text and read-only Linux commands live outside the engine (Phase 3);
  named devices and interfaces in the references let lessons show the exact
  command to run.
- **Reproducible.** Each investigation stores `ENGINE_VERSION`, each finding
  its `rule_version`, and `evidence_summary` holds the limits used.
- A rule that raises an exception is logged and reported as `unknown`; the
  rest of the investigation still completes.

## Database (data tier): Implemented

- PostgreSQL 18 in Docker Compose, data in the `montra_pgdata` volume,
  listening on `localhost:5433`.
- Schema managed by Alembic (`backend/alembic/`):
  - `0001` creates `servers` (not yet used by the API).
  - `0002` creates `metric_snapshots`: one row per snapshot, `timestamp` is
    `TIMESTAMP WITH TIME ZONE`, byte counters are `BIGINT`.
  - `0003` adds the index `ix_metric_snapshots_hostname_timestamp` on
    `(hostname, timestamp)`. Every history query filters by host and orders
    by time; PostgreSQL scans the index backwards for `ORDER BY timestamp
    DESC`, so one ascending index serves both directions. The index is also
    declared on the model so `alembic --autogenerate` does not try to drop it.
  - `0004` adds 21 **nullable** columns for investigation evidence: load
    average and CPU time breakdown, swap usage and activity, disk device,
    I/O rates and inodes, and `network_interfaces` (JSONB). Nullable columns
    without defaults are a metadata-only change in PostgreSQL 11+ (no table
    rewrite); existing rows read as `NULL`. Per-interface data is JSONB
    because it is a variable-length list that is always read with its
    snapshot; `none_as_null` keeps Python `None` as SQL `NULL`.
- The `servers` table existed before Alembic was introduced. Such a database
  is marked with `alembic stamp 0001` (no schema change) and then upgraded
  normally; a fresh database runs all migrations.
  - `0005` creates `investigations` and `investigation_findings` (foreign
    key with `ON DELETE CASCADE`, one finding per rule per investigation).
    Enum-like columns are plain strings validated by the API, so later phases
    can add values without a migration. Existing tables are untouched.
- **Planned:** linking snapshots to `servers`.

## Frontend (presentation tier): Implemented

- React + TypeScript + Vite in `frontend/`; a single dashboard page.
- Layers: `api/` (typed fetch client) → `hooks/` (TanStack Query polling:
  off / 5 / 10 / 30 s) → `components/` (display only). Components never call
  `fetch` directly.
- UI: Tailwind CSS v4 and shadcn/ui (Radix primitives), Lucide icons, Inter
  (bundled locally). Charts use Recharts through one reusable
  `TimeSeriesChart`; panels share one `Panel` frame.
- **Theme:** semantic CSS variables in `src/index.css` (`:root` = light,
  `.dark` = dark), exposed to Tailwind with `@theme inline`. A
  `ThemeProvider` stores light / dark / system in `localStorage` and toggles
  `.dark` on `<html>`; an inline script in `index.html` applies it before the
  first paint. Series colours come from a validated colourblind-safe palette,
  stepped separately for light and dark; status colours (ok / warning /
  critical) are reserved for state and always paired with an icon and label.
- Health thresholds are loaded from `GET /api/v1/thresholds`; the frontend
  keeps no copy of the numbers. If that request fails, the dashboard still
  shows live metrics but hides ok / warning / critical labels behind an alert
  with a retry button, and retries automatically every 10 s.
- The dashboard shows the most recently reporting host; history requests are
  filtered by that hostname so charts never mix machines. Gaps in reporting
  break the chart lines instead of bridging them.
- In development, Vite proxies `/api` to the backend, so no CORS is needed.
  **Planned:** a production setup (same-origin hosting or backend CORS) and a
  hosts endpoint for multi-host selection.

## Communication between components

| From | To | Protocol | Status |
|------|----|----------|--------|
| Monitoring agent | Backend | HTTP, JSON (`POST /api/v1/metrics`) | Implemented |
| Frontend | Backend | HTTP, JSON (`GET /api/v1/metrics/...`) | Implemented |
| Backend | Database | PostgreSQL protocol (SQLAlchemy, psycopg 3) | Implemented |

## Not yet in scope

Authentication, alerts and notifications, server registration, data
retention, and containerizing the backend and frontend.
