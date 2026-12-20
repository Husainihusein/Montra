"""Run and store investigations. The only investigation code that touches the database."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.investigations.engine import (
    ENGINE_VERSION,
    overall_status,
    run_rules,
    sort_findings,
    status_counts,
)
from app.investigations.evidence import build_evidence
from app.investigations.schemas import (
    Finding,
    InvestigationRequest,
    InvestigationResponse,
    InvestigationSummary,
    StatusCounts,
    StoredFinding,
)
from app.metrics import snapshots_in_window_query
from app.models import InvestigationFindingRecord, InvestigationRecord, MetricSnapshotRecord
from app.thresholds import INVESTIGATION_LIMITS

FINDING_COLUMNS = (
    "rule_id", "rule_version", "category", "status", "title", "summary",
    "observations", "reasoning", "evidence_refs", "lesson_key",
)


class HostNotFoundError(Exception):
    """The host has never reported a snapshot (most likely a typo)."""


class InvestigationNotFoundError(Exception):
    """No investigation has this id."""


class FindingNotFoundError(Exception):
    """The investigation has no finding with this id (it may belong to another investigation)."""


def host_has_snapshots(db: Session, hostname: str) -> bool:
    statement = select(MetricSnapshotRecord.id).where(MetricSnapshotRecord.hostname == hostname).limit(1)
    return db.scalar(statement) is not None


def finding_to_record(finding: Finding) -> InvestigationFindingRecord:
    data = finding.model_dump(mode="json")  # datetimes become ISO text for JSONB
    return InvestigationFindingRecord(**{column: data[column] for column in FINDING_COLUMNS})


def to_summary(record: InvestigationRecord) -> InvestigationSummary:
    return InvestigationSummary(
        id=record.id,
        hostname=record.hostname,
        scope=record.scope,
        status=record.status,
        overall_status=record.overall_status,
        window_start=record.window_start.astimezone(timezone.utc),
        window_end=record.window_end.astimezone(timezone.utc),
        requested_at=record.requested_at.astimezone(timezone.utc),
        completed_at=record.completed_at.astimezone(timezone.utc) if record.completed_at else None,
        engine_version=record.engine_version,
        status_counts=StatusCounts(**record.status_counts),
    )


def to_stored_finding(record: InvestigationFindingRecord) -> StoredFinding:
    return StoredFinding(id=record.id, **{column: getattr(record, column) for column in FINDING_COLUMNS})


def to_response(record: InvestigationRecord) -> InvestigationResponse:
    findings = sort_findings([to_stored_finding(finding) for finding in record.findings])
    return InvestigationResponse(
        **to_summary(record).model_dump(), evidence_summary=record.evidence_summary, findings=findings
    )


def create_investigation(db: Session, request: InvestigationRequest, now: datetime) -> InvestigationResponse:
    """Investigate one host's stored history and store the result.

    The investigation and all of its findings are written in a single transaction: one
    commit at the end, so they are stored together or not at all.

    - HostNotFoundError is raised before anything is added, so nothing is written.
    - A failure before the commit is rolled back by the caller, so nothing is stored.
    - A failure during the commit leaves the outcome uncertain: the database may have
      applied the commit even though the client saw an error.
    - A failure after this returns (e.g. while sending the response) happens after the
      commit, so the investigation is stored although the client sees an error.

    Clients must therefore treat a 5xx answer as "may have been created", not as a failure
    that stored nothing.
    """
    window_end = request.window_end or now
    window_start = window_end - timedelta(minutes=request.window_minutes)
    if not host_has_snapshots(db, request.hostname):
        raise HostNotFoundError(request.hostname)

    rows = db.scalars(snapshots_in_window_query(request.hostname, window_start, window_end)).all()
    evidence = build_evidence(rows, request.hostname, window_start, window_end, INVESTIGATION_LIMITS)
    findings = run_rules(evidence, request.scope)

    record = InvestigationRecord(
        hostname=request.hostname,
        scope=request.scope,
        status="completed",
        overall_status=overall_status(findings),
        window_start=window_start,
        window_end=window_end,
        requested_at=now,
        completed_at=datetime.now(timezone.utc),
        engine_version=ENGINE_VERSION,
        status_counts=status_counts(findings).model_dump(),
        evidence_summary=evidence.summary(),
        findings=[finding_to_record(finding) for finding in findings],
    )
    db.add(record)
    # flush sends the INSERTs (inside the still-open transaction) so the ids are known;
    # the response is built before commit, so no reload is needed afterwards.
    db.flush()
    response = to_response(record)
    db.commit()
    return response


def list_investigations(db: Session, hostname: str | None, limit: int) -> list[InvestigationSummary]:
    statement = select(InvestigationRecord)
    if hostname is not None:
        statement = statement.where(InvestigationRecord.hostname == hostname)
    statement = statement.order_by(InvestigationRecord.requested_at.desc(), InvestigationRecord.id.desc()).limit(limit)
    return [to_summary(record) for record in db.scalars(statement).all()]


def get_investigation(db: Session, investigation_id: int) -> InvestigationResponse | None:
    statement = (
        select(InvestigationRecord)
        .options(selectinload(InvestigationRecord.findings))
        .where(InvestigationRecord.id == investigation_id)
    )
    record = db.scalars(statement).first()
    return None if record is None else to_response(record)


@dataclass(frozen=True)
class FindingInInvestigation:
    """A stored finding together with the investigation it belongs to and its siblings."""

    investigation: InvestigationSummary
    finding: StoredFinding
    findings: list[StoredFinding]


def get_finding(db: Session, investigation_id: int, finding_id: int) -> FindingInInvestigation:
    """A finding by its id, only if it belongs to that investigation.

    Read-only: one SELECT of the investigation and its findings. A finding id that exists but
    belongs to another investigation is treated exactly like one that does not exist.
    Raises InvestigationNotFoundError or FindingNotFoundError.
    """
    statement = (
        select(InvestigationRecord)
        .options(selectinload(InvestigationRecord.findings))
        .where(InvestigationRecord.id == investigation_id)
    )
    record = db.scalars(statement).first()
    if record is None:
        raise InvestigationNotFoundError(investigation_id)
    findings = sort_findings([to_stored_finding(finding) for finding in record.findings])
    finding = next((finding for finding in findings if finding.id == finding_id), None)
    if finding is None:
        raise FindingNotFoundError(finding_id)
    return FindingInInvestigation(investigation=to_summary(record), finding=finding, findings=findings)
