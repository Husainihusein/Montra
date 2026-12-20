"""Read-only HTTP API for a finding's guidance."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.guidance.resolve import RESOLVER
from app.guidance.responses import FindingGuidance
from app.investigations import service

router = APIRouter(prefix="/api/v1/investigations", tags=["guidance"])

# Ids are positive PostgreSQL BIGINTs. Other numbers cannot name a record (and a too-large one
# would fail in the query), so they get the same 404 as an id that does not exist.
MAX_ID = 2**63 - 1


@router.get("/{investigation_id}/findings/{finding_id}/guidance")
def get_finding_guidance(
    investigation_id: int, finding_id: int, db: Annotated[Session, Depends(get_db)]
) -> FindingGuidance:
    """Guided investigation for one finding: chosen from the stored finding alone, never stored."""
    if not 1 <= investigation_id <= MAX_ID:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Investigation not found.")
    if not 1 <= finding_id <= MAX_ID:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Finding not found in this investigation.")
    try:
        found = service.get_finding(db, investigation_id, finding_id)
    except service.InvestigationNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Investigation not found.")
    except service.FindingNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Finding not found in this investigation.")
    return RESOLVER.resolve(
        investigation_id=found.investigation.id,
        window_start=found.investigation.window_start,
        window_end=found.investigation.window_end,
        finding=found.finding,
        findings=found.findings,
    )
