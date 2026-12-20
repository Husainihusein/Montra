"""HTTP API: GET /api/v1/metrics/series (one host's metrics over a time window)."""

import logging
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db
from app.metric_series import service
from app.metric_series.catalog import SERIES_METRICS
from app.metric_series.schemas import MetricSeriesResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/metrics", tags=["metrics"])

MAX_METRICS = 8
MAX_WINDOW = timedelta(days=7)
MAX_POINTS_DEFAULT = 500
MAX_POINTS_MIN = 10
MAX_POINTS_MAX = 2000
# Tolerated clock difference between the requester and the server for `end` (as for
# investigations). A later `end` would report a gap after the last sample that hasn't happened.
CLOCK_SKEW = timedelta(seconds=60)

LOAD_FAILED = "Could not load the metric series."


def utc_now() -> datetime:
    """The current time (a dependency so tests can fix the clock)."""
    return datetime.now(timezone.utc)


def get_series_db(db: Annotated[Session, Depends(get_db)]) -> Session:
    """The request's session, reading in one REPEATABLE READ, READ ONLY transaction.

    A bucketed series takes several queries; REPEATABLE READ lets them all see the same data
    even while agents keep inserting snapshots, and READ ONLY makes PostgreSQL refuse any write.
    """
    try:
        db.connection(execution_options={"isolation_level": "REPEATABLE READ", "postgresql_readonly": True})
    except SQLAlchemyError:
        logger.exception("Could not open a read-only database connection for a metric series")
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, detail=LOAD_FAILED)
    return db


def _invalid(message: str) -> HTTPException:
    # 422 like FastAPI's own validation errors (written as a number: the named constant was
    # renamed between Starlette versions).
    return HTTPException(422, detail=message)


def _validate_metrics(names: list[str]) -> tuple:
    if len(names) > MAX_METRICS:
        raise _invalid(f"At most {MAX_METRICS} metrics per request.")
    seen = set()
    for name in names:
        if name not in SERIES_METRICS:
            raise _invalid(f"Unknown metric {name!r}. Supported: {', '.join(SERIES_METRICS)}.")
        if name in seen:
            raise _invalid(f"Metric {name!r} is requested more than once.")
        seen.add(name)
    return tuple(SERIES_METRICS[name] for name in names)


def _validate_window(start: datetime, end: datetime, now: datetime) -> None:
    for label, value in (("start", start), ("end", end)):
        if value.tzinfo is None:
            raise _invalid(f"{label} must include a timezone, e.g. 2026-12-19T03:00:00Z")
    if start >= end:
        raise _invalid("start must be before end.")
    if end - start > MAX_WINDOW:
        raise _invalid("The window can be at most 7 days.")
    if end > now + CLOCK_SKEW:
        raise _invalid("end cannot be in the future.")


@router.get("/series")
def get_metric_series(
    db: Annotated[Session, Depends(get_series_db)],
    now: Annotated[datetime, Depends(utc_now)],
    hostname: Annotated[str, Query(min_length=1, max_length=255, description="The host to read.")],
    metric: Annotated[
        list[str],
        Query(description=f"A metric to include; repeat for more (1 to {MAX_METRICS}).", min_length=1),
    ],
    start: Annotated[datetime, Query(description="Window start (inclusive), with a timezone.")],
    end: Annotated[datetime, Query(description="Window end (exclusive), with a timezone.")],
    max_points: Annotated[
        int,
        Query(ge=MAX_POINTS_MIN, le=MAX_POINTS_MAX, description="Most points to return; larger windows are bucketed."),
    ] = MAX_POINTS_DEFAULT,
) -> MetricSeriesResponse:
    """One host's metrics over [start, end): the actual snapshots when they fit in max_points,
    otherwise fixed-length buckets with avg/min/max. Gaps in reporting are listed, and missing
    values are null, never 0."""
    metrics = _validate_metrics(metric)
    _validate_window(start, end, now)
    request = service.SeriesRequest(hostname, metrics, start, end, max_points)
    try:
        return service.load_series(db, request)
    except service.HostNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"No metric snapshots found for host {hostname!r}.")
    except SQLAlchemyError:
        logger.exception("Could not load metric series for host %r", hostname)
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, detail=LOAD_FAILED)
