# Montra Architecture

This document records the architectural decisions made so far. Anything
marked **Planned** has not been implemented.

## Overview

```text
┌──────────────────────┐
│ Monitoring agent     │  Python + psutil, one per Linux machine
└──────────┬───────────┘
           │ HTTP POST /api/v1/metrics (JSON, every ~6 s)
┌──────────▼───────────┐        HTTP JSON /api/v1/... (see below)
│ Backend API          │◄──────────────────────────────────┐
│ (modular monolith)   │                                    │
│ FastAPI + SQLAlchemy │                                    │
└──────────┬───────────┘                         ┌──────────┴───────────┐
           │ SQL (psycopg 3)                     │ Frontend dashboard   │
┌──────────▼───────────┐                         │ React + Vite         │
│ PostgreSQL 18        │                         └──────────────────────┘
│ (Docker Compose)     │
└──────────────────────┘
```

The frontend reads metrics (`/metrics/latest`, `/history`, `/series`),
thresholds, investigations, guidance and lessons; the agent only posts snapshots.

The backend is the central component: the agent and the frontend talk only to
it, and only it talks to the database. This is a three-tier architecture
(presentation: React; application: FastAPI; data: PostgreSQL), with a separate
collection agent on each monitored machine.

How metrics become findings, and findings get guidance:

```text
agent snapshot ──POST /api/v1/metrics──► metric_snapshots row
                                              │
POST /api/v1/investigations ──► evidence (one host, one window) ──► 13 pure rules
                                              │
                         investigations + investigation_findings rows (immutable)
                                              │
GET …/findings/{id}/guidance ──► guide for the finding's rule ──► first matching variant
                                 ──► resolved with the finding's measurements and lessons
```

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
`app/thresholds.py` the second. `app/metric_series/`, `app/investigations/`,
`app/learning/` and `app/guidance/` are packages with the same layering.
`app/main.py` creates the application and includes the routers. Database setup
lives in `app/database.py` and the SQLAlchemy tables in `app/models.py`.

Module dependencies point one way:

| Module | Depends on | Never depends on |
|---|---|---|
| `thresholds` | nothing | every other module |
| `metrics`, `metric_series` | database, models (`metric_series` also thresholds) | investigations, learning, guidance |
| `investigations` | database, models, metrics (window query), thresholds | learning, guidance |
| `learning` | the status vocabulary from `investigations.schemas` only | investigation results, guidance, the database |
| `guidance` | investigations (stored findings), learning (lessons, commands, terms), database (reads the stored investigation) | metrics; it never re-runs rules or writes |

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
  the basis for investigation windows; charts use the metric series API
  below, which follows the same window rules.
  A time window (rather than "the last N rows") means an agent outage shows
  up as missing data instead of silently pulling in older samples. Both
  times must be timezone-aware, so nothing depends on the database
  session's timezone.
- **Thresholds** (`app/thresholds.py`) are the single source of truth for
  health limits (CPU 75/90 %, memory 80/90 %, disk 80/90 %; a value exactly
  on a limit counts as reaching it). `GET /api/v1/thresholds` serves them to
  the dashboard, and the disk space rule judges usage with the same `status_for()`,
  so the dashboard and investigation results always agree. They are defined
  in code, not the database, and need no database connection.
- Sessions come from the `get_db()` dependency: one session per request,
  always closed. The engine is created on first use, so the app imports
  without `DATABASE_URL` (tests need no database).
- The database URL comes only from the `DATABASE_URL` environment variable.

## Metric series API: Implemented

`GET /api/v1/metrics/series` (`app/metric_series/`) returns one host's
metrics over a window, for evidence charts and any other chart. It is
read-only and does not depend on the investigations package.

```text
GET /api/v1/metrics/series?hostname=web-01&metric=cpu_iowait_percent&metric=disk_iops
    &start=2026-12-19T10:00:00Z&end=2026-12-19T10:15:00Z[&max_points=500]
```

- **Metrics:** an allowlist (`catalog.py`) named after `metric_snapshots`
  columns, so names match an evidence reference's `metric`. Derived
  `disk_iops` and `disk_mb_s` are per-snapshot read + write sums; SQL `a + b`
  is NULL when either side is, so a missing source never gives half a value.
  Cumulative byte counters, text columns and per-interface JSONB are not
  offered.
- **Window:** `[start, end)` like investigations; both need a timezone; at
  most 7 days; `end` no later than now + 60 s (a later end would report a
  trailing gap that hasn't happened). Responses are UTC with microseconds.
- **Raw or bucketed.** When `expected_samples ≤ max_points` the raw query
  reads up to `max_points + 1` rows; if they fit, the response is the actual
  snapshots, each with `snapshot_id` (JavaScript dates drop microseconds, so
  the id is what matches a finding's peak snapshot). Otherwise the window is
  split into fixed buckets: the smallest of 10 s, 15 s, 20 s, 30 s, 1, 2, 3,
  5, 10, 15, 20, 30 min, 1, 2, 3, 4, 6, 8, 12, 24 h giving at most
  `max_points` buckets (24 h → 180 s, 480 buckets; 7 days → 30 min). Buckets
  keep avg, min and max, so spikes survive; values are never decimated or
  interpolated.
- **Bucket SQL:** `generate_series(start, end, step) AS g(bucket_start)`
  lists every bucket; snapshots grouped by `date_bin(step, timestamp, start)`
  are LEFT JOINed onto it, so empty buckets appear with `samples = 0`,
  counts 0 and null values. A snapshot exactly on a boundary belongs to the
  later bucket; the last bucket ends at `end`. Steps are built with
  `make_interval(secs => n)`: a Python `timedelta` of 86 400 s is sent as
  `1 day`, which shifts by an hour across a DST change in `timestamptz`
  arithmetic.
- **Missing data, never filled in:** no snapshots → `gaps` (and empty
  buckets); a snapshot without the metric → `null`, with `available`
  counting the non-null values; a host that never reported → `404`.
  `samples` is every stored snapshot in the window in both modes, and
  `expected_samples` is `max(1, floor(window / 6 s))`, the investigation
  formula. Coverage (`samples / expected_samples`) is left to the client.
- **Gaps** follow `EvidenceBundle.gaps` exactly (parity-tested): more than
  3 × 6 s apart, edges included, an empty window is one whole-window gap
  however short. Bucketed mode gets exact gap edges from a `lag()` query
  rather than bucket edges. At most 500 are listed (the largest, ties by
  earlier start, returned in time order); `gap_count` and
  `total_gap_seconds` cover all of them.
- **Consistency:** the request reads in a `REPEATABLE READ, READ ONLY`
  transaction, so its several queries see the same data while agents
  insert, and PostgreSQL refuses any write.
- **Indexes:** every query filters `hostname` and the time range, served by
  `ix_metric_snapshots_hostname_timestamp`; no new index or migration. Only
  the requested columns are read. Measured with `EXPLAIN (ANALYZE,
  BUFFERS)` on 300k rows (3 hosts × 7 days): a 15-minute raw window 0.6 ms
  and a 24-hour bucketed window 17 ms (both via the index); a 7-day window
  for one host is a third of the table, so PostgreSQL rightly scans it
  sequentially (165 ms). The gap query orders by timestamp alone (equal
  timestamps are 0 s apart in any order), which lets it read the index in
  order without sorting.
- **Frontend:** `getMetricSeries` and `useMetricSeries` (60 s stale time,
  not infinite: a late snapshot can still land in a past window, because
  timestamps come from the agent's clock). Investigation pages use it for
  evidence charts; see [Investigation visualisation](#investigation-visualisation-implemented).
- **Tests:** pure rules, compiled SQL and the endpoint need no database.
  `tests/integration/` runs the SQL on PostgreSQL when
  `MONTRA_TEST_DATABASE_URL` is set, only after four checks identify a
  dedicated test database (name ends in `_test`, not `DATABASE_URL`'s
  target, server-reported name, marker table), each test rolled back.

## Investigation engine: Implemented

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
- **Rules** (all version 1 except `memory.swap`, version 2): evidence coverage; CPU utilisation, load per logical CPU,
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
  Lesson text and read-only Linux commands live outside the engine, in the
  [learning layer](#learning-layer-implemented); named devices and interfaces in
  the references let guidance show the exact command to run.
- **Reproducible.** Each investigation stores `ENGINE_VERSION`, each finding
  its `rule_version`, and `evidence_summary` holds the limits used.
- A rule that raises an exception is logged and reported as `unknown`; the
  rest of the investigation still completes.

## Learning layer: Implemented

`app/learning/` holds 14 lessons (`content/`), one per concept behind the rules
(for example load average, memory, iowait and disk, network errors), served by
`GET /api/v1/lessons` and `GET /api/v1/lessons/{key}`.

- A lesson has a concept, why it matters, how Montra measures it, status
  guidance for each status, terms, read-only commands with example output and
  how to read it, environment notes (Linux, containers, WSL2, virtual machines)
  and related lessons.
- **Read-only commands only.** Every command template is checked against the
  allowlist in `safety.py` when lessons load, so an unsafe command can never be
  served: allowlisted programs with argument rules, no redirection, chaining,
  substitution, variables or `sudo`, pipes only into `grep`, `head`, `tail` and
  `sort`. Placeholders (`{device}`, `{mount}`, `{interface}`) are whole
  arguments, and values for them are validated before the UI inserts them.
- **Versions.** Lessons are versioned 1..N. The latest is served by default and
  older versions stay available with `?version=N`, so a correction never
  silently rewrites what an earlier version said.
- Every rule's `lesson_key` and every lesson reference resolve; the tests check
  both.

## Guided Investigation: Implemented

`app/guidance/` turns a stored finding into five stages (Understand, Learn,
Investigate, Interpret, Resolve), served by
`GET /api/v1/investigations/{id}/findings/{finding_id}/guidance`. The full
design, safety model and content rules are in
[guided-investigation.md](guided-investigation.md).

- **Deterministic.** Content is pre-written per rule (`content/`), chosen by the
  first variant whose condition (status and rule check outcomes) matches the
  stored finding, and filled only with the finding's own measurements. The
  same finding always gets the same response. No AI and no generated text.
- **Separate from the engine and the lessons.** Guidance never changes a
  finding and never re-runs a rule; it refers to lessons, commands and terms by
  id. A guide covers specific rule versions; a finding from another version
  gets the lesson's status guidance instead.
- **Safe.** Copyable commands are only read-only lesson commands. Runtime
  changes appear as non-copyable examples (only `renice` is allowed), and
  disruptive actions are prose only. Montra has no endpoint that executes
  anything.
- **Validated at import.** The content model, references to lessons, commands
  and terms, and action safety are checked when the module loads; tests run a
  scenario through the real rules for every variant of every rule.

## Database (data tier): Implemented

- PostgreSQL 18 in Docker Compose, data in the `montra_pgdata` volume,
  published on `127.0.0.1:5433` only (not reachable from other machines).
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

- React + TypeScript + Vite in `frontend/`: the dashboard (`/`), the
  investigation history and investigation pages (`/investigations`,
  `/investigations/:id`) with Guided Investigation, and lesson pages
  (`/learn/:key`). `/learn` itself is a placeholder; unknown paths show a
  not-found page. Investigation and lesson pages are loaded on first visit.
- Guided Investigation UI (`components/guidance/`): collapsible stages,
  command cards (copy button only for read-only lesson commands, placeholders
  filled from the finding or marked as examples) and action cards (examples
  never copyable). Only two preferences are stored in `localStorage`: expand
  all, and whether Technical evidence is open.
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
  In Docker, Nginx does the same (see Containers below).
- **Planned:** a hosts endpoint for multi-host selection.

## Containers (local Docker Compose): Implemented

`compose.yaml` runs three services for one machine; every port is published on
`127.0.0.1` only.

| Service | Image | Host port | Notes |
|---|---|---|---|
| `postgres` | `postgres:18` | 5433 | Data in the `montra_pgdata` volume |
| `backend` | built from `backend/Dockerfile` (`python:3.14-slim`) | 8001 → 8000 | Uvicorn as a non-root user; starts once PostgreSQL is healthy; `DATABASE_URL` from `.env` points at `postgres:5432` |
| `frontend` | built from `frontend/Dockerfile` | 8080 | Starts once the backend is healthy |

- **Frontend image:** two stages. `node:24-slim` runs `npm ci` and `npm run build`
  with `frontend/` as the only build context; the final stage,
  `nginxinc/nginx-unprivileged:stable-alpine` (non-root, port 8080), holds only
  `dist/` and `nginx.conf`: no Node, source code or environment files.
- **Same origin through Nginx.** The browser talks only to the frontend;
  `location /api/` forwards requests to `backend:8000` on the Compose network
  with path and query unchanged, as Vite's proxy does in development. The
  frontend code and the backend stay unchanged: no build-time API URL, no CORS.
- **Backend looked up per request.** Nginx resolves `backend` through Docker's
  DNS (`127.0.0.11`) when requests arrive, not once at startup, so it starts
  while the backend is down (API calls get `502`) and follows the backend to a
  new address when its container is recreated. The `Host` header keeps the
  browser's port and Nginx's own redirects are relative, so redirects stay
  correct whatever host port is published.
- **Routing and caching.** Unknown paths fall back to `index.html` for React
  Router; `/assets/` (content-hashed names) is cached for a year and a missing
  asset is a real `404`; `index.html` is always revalidated.
- **Secrets** come from `.env` at run time; `.env` and `.env.*` are excluded
  from both build contexts and ignored by Git.
- **Migrations** are run by hand: `docker compose exec backend alembic upgrade head`.
- **The agent is not containerised.** It measures the machine it runs on, so it
  stays a host process. In a container it would see the container's filesystem,
  network and hostname (a new random hostname, and so a new "host" in Montra, at
  every recreation), and report host CPU and memory while ignoring container
  limits. Seeing the host would need host networking, host namespaces and a
  read-only mount of `/`, which removes most isolation. With Docker Desktop on
  WSL2 even that shows Docker's own virtual machine, not the user's distro. The
  agent reaches the backend container through its published port:
  `MONTRA_METRICS_URL=http://127.0.0.1:8001/api/v1/metrics`.

## Investigation visualisation: Implemented

Each health finding on `/investigations/:id` shows how the measurements it
cites changed over time, in a section titled **How the measurements
changed**, between *What Montra measured* and *How Montra decided*. It reads
stored metrics through the [metric series API](#metric-series-api-implemented)
and never changes them: no backend change, migration or new dependency.

### Responsibilities

Pure modules (`frontend/src/lib/`) decide what to draw; components draw it;
only one component fetches.

| Piece | Role |
|---|---|
| `evidence-charts.ts` | Which metrics a finding charts, its cited snapshots, the three ranges and their windows, the request (`max_points` 1000), snapshot lookup by id, grouping into charts, the URL helper `rangeSearch`, the fallback gap limit, the sample-count difference |
| `series-chart-data.ts` | API response → chart rows: raw or bucket rows plus "break" rows in gaps, missing-value reasons, isolated values, the largest value |
| `series-format.ts` | Values and y axes by the unit the API reports (%, GB, MB/s, IOPS, none), time ticks by span, durations |
| `EvidenceCharts` (`components/investigations/charts/evidence-charts.tsx`) | The container and the only part that fetches: calls `useMetricSeries`, picks the state, orders and groups metrics, finds the cited snapshot, passes plain data down |
| `MetricSeriesChart` | Presentational: one chart (one unit, at most three lines), caption, legend, marker, gaps, tooltip |
| `ChartRangeControl` | Presentational: the range links |
| `SeriesDataTable` | The chart's text alternative, built only when opened |
| `chart-states.tsx` | `ChartSkeleton`, `ChartError` (Retry optional), `ChartNotice` |
| `series-style.ts` | Each line's colour and dash pattern; the shared missing-value wording |

`FindingDetail` stays presentational: it takes an optional `charts` node and
renders the section only when given one. `InvestigationView` builds
`<EvidenceCharts>` for the selected finding, reading `?range=` with
`parseChartRange` and building range links with `rangeSearch`.

### Which metrics a finding charts

- `chartableMetrics` takes the `metric` of every `series` and `snapshot`
  evidence reference, in order, without repeats, at most 8 (the API's
  limit). A snapshot reference counts even without a series reference for
  its metric: the disk I/O finding cites its peak on the derived
  `disk_iops`, which then gets a line.
- Only metrics the series API offers (`isSeriesMetric`) are charted.
  Per-interface network counters (`network_interfaces`) and unknown names
  are left out. A finding with nothing to chart makes no request and shows a
  note: per-interface counters can't be charted yet, or (unknown findings,
  which record no references) no measurements were recorded.
- Metrics are drawn in the finding's order (the hook sorts them for its
  cache key, so the response is alphabetical) and grouped by unit, one y axis
  per chart, never two. A unit with more than three metrics is split into
  further charts (`chartGroups`), so the three series colours never repeat;
  no rule cites more than three today. Charts of one finding share a Recharts
  `syncId`, so their tooltips move together.
- **Cited snapshots are matched by `snapshot_id` only.** `locateSnapshot`
  returns *found* (with the stored value, possibly null), *missing* or
  *bucketed*; a snapshot's timestamp is never used to place a marker, only to
  centre the snapshot range. Found: a ring, a label with the stored value
  (e.g. `#1315 · 9.98 IOPS`) and a dashed time line; found without a value:
  the time line only; missing: a note that it isn't in this range (e.g. a
  peak outside the investigation window); bucketed: never marked, and the
  note offers *Show around snapshot #N*.

### Drawing the series

- **Raw:** one row per snapshot; lines are straight between points, so they
  never overshoot a measured value.
- **Bucketed:** the bucket average is a line at the bucket's midpoint, and
  lowest to highest is a faint band (a Recharts range `Area`). The tooltip and
  table show each bucket's average, range and "N of M expected snapshots"
  (`max(1, floor(bucket length / 6 s))`, so a shorter last bucket expects
  fewer).
- **Missing values are never filled in.** A null breaks the line and reads
  "Not recorded"; an empty bucket breaks it and reads "No snapshots". A
  value with no neighbouring value is drawn as a dot, since a line needs two
  points. An empty range shows "No snapshots in this range" across the plot,
  so an empty axis never reads as zero. The caption says when only some
  snapshots recorded a metric ("recorded in 378 of 436 snapshots").
- **Gaps come from the API's `gaps`**, the same rules as the investigation
  engine, never guessed from intervals. Each is hatched and labelled "No
  data" when wide enough, and a break row inside it stops the line. In
  bucketed data a break is added only for gaps at least one bucket long (a
  gap that long can fall across two non-empty buckets); shorter gaps stay
  shaded and show in bucket counts. The x axis always spans the whole
  requested window, so edge gaps show as shaded space.
- **Truncated gap lists:** the API lists at most 500 gaps. When
  `gaps_truncated` is set on raw data, lines also break wherever snapshots
  are further apart than the investigation's own `gap_factor` (from its
  stored `limits`, default 3) × the expected interval, and the caption says
  only the longest are shaded.

### Ranges, URL and caching

| `?range=` | Window |
|---|---|
| *(absent)* | The investigation window, its stored strings passed through unchanged (microseconds included) |
| `context` | One window length added on each side, never past page-load time and never ending before the investigation does; the investigation window is shaded inside it |
| `snapshot` | ±5 minutes around the first cited snapshot with a time (about 100 snapshots, so raw); offered only when there is one |

- Range choices are links, like finding and category choices: each is a
  history entry and Back returns to the previous range. `rangeSearch` keeps
  `?category=` and `?finding=`; finding and category links build a fresh
  query string, so they clear the range and each finding opens on its own
  window. An unknown range, or one the finding doesn't offer, means the
  investigation window.
- Page-load time is captured once, so windows and query keys don't change on
  re-render. Query keys, the 60 s stale time and the sorted metric list are
  A4's: revisiting a finding or range is served from the cache.
- `useMetricSeries` takes an optional `retry`; evidence charts pass
  `retryUnlessClientError`: 4xx answers are final (no retry, no Retry
  button), network and server errors are retried twice and then offer Retry.
  The app-wide rule is unchanged.
- While a new range loads, the hook keeps the previous range's data as a
  placeholder; the container shows a skeleton instead, so a previous range
  is never shown under the new one.
- In the investigation window, a note reports when the window now holds a
  different number of snapshots than the investigation used (snapshots that
  arrived after it ran). A 404 says the host's stored metrics are no longer
  available; a chart error never hides the rest of the finding.

### Accessibility, theme and layout

- Identity never rests on colour alone: each line slot has a colour and a dash
  pattern (solid, dashed, dotted) named in the legend, and line-end labels
  on wider screens. The marker is a ring with a text label.
- Each chart is a `<figure>` whose caption gives the metrics, unit, range,
  resolution, snapshot and gap counts, coverage and what happened to the cited
  snapshot. Legend entries are toggle buttons (`aria-pressed`) and one line
  always stays visible. The tooltip works with the mouse and, through
  Recharts' accessibility layer, the arrow keys; it finds its row by index and
  keeps `filterNull` off, so it still shows in gaps and empty buckets.
- "Show data table" lists every snapshot or bucket and every listed gap, with
  the same "Not recorded" / "No snapshots" wording.
- Series colours: `--chart-1` blue, `--chart-2` orange, `--chart-3` aqua,
  stepped for light and dark and validated as a set with the dataviz palette
  validator on the chart surface (all pairs: colour-blind ΔE ≥ 12.6, normal
  vision ≥ 19.4). Light orange and aqua are below 3:1 on white, which is why
  every chart also has labels, a caption and a table. Text uses text colours,
  never series colours; gaps use hatching and the window band a flat tint.
- Charts are `h-48`, `h-60` from `lg`. Below Tailwind's `sm` breakpoint the
  legend alone names lines, so the plot keeps the full width. A marker near
  either edge puts its label on the inner side. The range links wrap.

### Tests and verification

- **Unit (lib):** `evidence-charts.test.ts` (34), `series-chart-data.test.ts`
  (23), `series-format.test.ts` (26), `chart-palette.test.ts` (16, recomputes
  the validator's colour checks from `index.css`), `query-client.test.ts` (9).
- **Components:** `metric-series-chart.test.tsx` (31: line breaks at gaps,
  hatching, nulls, isolated dots, marker found / missing / same timestamp
  but different id / bucketed, bands, caption, legend, narrow layout, data
  table, keyboard tooltip including visibility in gaps), `chart-states`
  (4), `chart-range-control` (1).
- **Container:** `evidence-charts.test.tsx` (21: exact request, states,
  retries per error type, ranges, placeholder never shown, zoom link and
  Back from the cache, metric order).
- **Page:** `investigation-page.test.tsx` "Measurement charts" (8). The API
  mock answers `/api/v1/metrics/series` from `test/series-fixture.ts`: real
  responses recorded for the fixture investigation's four windows, hostname
  replaced; any other request gets a 400, so tests never get invented data.
  Edge cases use the builders in `test/series-fixtures.ts`.
- Key tests were checked by breaking the code they guard (matching by
  timestamp, nulls as 0, bucket break rule, retry rule, placeholder data,
  tooltip visibility) and confirming they fail.
- The page was checked in a headless browser against local data, desktop and
  mobile, light and dark: raw, bucketed (a 1-hour investigation with
  context), zoom by snapshot id, a real reporting gap with missing values,
  finding navigation, tooltips, the data table, console errors and overflow.

## Communication between components

| From | To | Protocol | Status |
|------|----|----------|--------|
| Monitoring agent | Backend | HTTP, JSON (`POST /api/v1/metrics`) | Implemented |
| Frontend | Backend | HTTP, JSON (`GET /api/v1/metrics/...` including `/series`, `/thresholds`) | Implemented |
| Frontend | Backend | HTTP, JSON (`POST`/`GET /api/v1/investigations`, `GET …/findings/{id}/guidance`, `GET /api/v1/lessons/...`) | Implemented |
| Backend | Database | PostgreSQL protocol (SQLAlchemy, psycopg 3) | Implemented |

## Not yet in scope

Authentication, alerts and notifications, server registration, data
retention, a production deployment (TLS, hosting beyond one machine, automatic
migrations), and continuous deployment. Continuous integration exists: GitHub
Actions runs the backend, agent and frontend checks and validates the Compose
file on every push to `main`.

## Architecture assessment

The implementation matches the intended architecture: a modular monolith
(one FastAPI process, feature modules with one-way dependencies), three tiers
(React, FastAPI, PostgreSQL), a Linux-first Python agent, a deterministic
investigation engine whose pure core has no database access, and read-only
guidance that never executes anything.

Known architectural debt and limitations, none of which blocks local use:

- **Security for deployment.** No authentication: `POST /api/v1/metrics`
  accepts any snapshot from anyone who can reach the backend. Safe only while
  the backend listens on localhost (Uvicorn's default). Compose publishes
  PostgreSQL, the backend and the frontend on `127.0.0.1` only.
- **Agent.** The backend URL defaults to `http://127.0.0.1:8000/api/v1/metrics`
  and can be changed with `MONTRA_METRICS_URL`; without authentication the
  agent should still only send to a backend on its own machine. Failed sends
  are dropped, with no retry or buffer.
- **Hosts.** Hosts are identified by the hostname string in each snapshot. The
  `servers` table exists but is unused, and there is no hosts endpoint, so the
  dashboard shows only the most recently reporting host.
- **Data growth.** No retention: snapshots accumulate (about 14,400 per host
  per day). Queries stay fast through the host/time index, but storage grows
  without bound.
- **Frontend delivery.** The production build is served by Nginx in Docker
  (local use only), and the main JavaScript bundle is about 850 kB minified
  (262 kB gzipped); Vite warns above 500 kB.
- **Duplicated contracts.** Frontend API types are written by hand to mirror
  the backend models; recorded real responses in the tests keep them aligned,
  but there is no generated client.
- **Guidance content as code.** Guidance and lessons are Python modules, so
  content changes need a code change and review. This is deliberate (content is
  validated at import), but large files such as `guidance/content/disk.py`
  are harder to edit than structured data files would be.
- **Guide history.** Guides are not kept per version: an old finding is
  explained with the current guidance text. Lessons, by contrast, keep old
  versions.
