"""HTTP API for investigations: create one, list recent ones, fetch one."""

import logging
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db
from app.investigations import service
from app.investigations.schemas import InvestigationRequest, InvestigationResponse, InvestigationSummary
from app.metrics import HostnameFilter

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/investigations", tags=["investigations"])

LIST_DEFAULT_LIMIT = 20
LIST_MAX_LIMIT = 100
# Tolerated clock difference between the requester and the server for window_end.
CLOCK_SKEW = timedelta(seconds=60)


def utc_now() -> datetime:
    """The current time (a dependency so tests can fix the clock)."""
    return datetime.now(timezone.utc)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_investigation(
    request: InvestigationRequest,
    db: Annotated[Session, Depends(get_db)],
    now: Annotated[datetime, Depends(utc_now)],
) -> InvestigationResponse:
    """Investigate a host's stored metrics over a time window and store the findings."""
    if request.window_end is not None and request.window_end > now + CLOCK_SKEW:
        # 422 like FastAPI's own validation errors (written as a number: the named constant
        # was renamed between Starlette versions).
        raise HTTPException(422, detail="window_end cannot be in the future.")
    try:
        return service.create_investigation(db, request, now)
    except service.HostNotFoundError:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, detail=f"No metric snapshots found for host {request.hostname!r}."
        )
    except SQLAlchemyError:
        # The investigation and its findings share one transaction, so an error before the
        # commit is rolled back and stores nothing. If the error came from the commit itself
        # (e.g. the connection dropped during COMMIT), PostgreSQL may already have applied
        # it, so a 500 here does not guarantee that nothing was stored.
        db.rollback()
        logger.exception("Could not create investigation for host %r", request.hostname)
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Could not create the investigation.")


@router.get("")
def list_investigations(
    db: Annotated[Session, Depends(get_db)],
    hostname: HostnameFilter = None,
    limit: Annotated[int, Query(ge=1, le=LIST_MAX_LIMIT, description="Number of most recent investigations.")] = LIST_DEFAULT_LIMIT,
) -> list[InvestigationSummary]:
    """Recent investigations, newest first (summaries without findings)."""
    return service.list_investigations(db, hostname, limit)


@router.get("/{investigation_id}")
def get_investigation(investigation_id: int, db: Annotated[Session, Depends(get_db)]) -> InvestigationResponse:
    """One investigation with all its findings, most severe first."""
    investigation = service.get_investigation(db, investigation_id)
    if investigation is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Investigation not found.")
    return investigation
