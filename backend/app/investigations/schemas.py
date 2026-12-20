"""Pydantic models for investigations: rule results, findings and the HTTP API.

Findings are designed for the learning experience. Every field a learner (or, later, an
explanation layer) needs is structured rather than baked into prose:

- observations: what Montra measured, each with a stable key, the metric it came from,
  how it was aggregated, its value and unit;
- reasoning: every condition the rule checked, with the measured value, the threshold, the
  comparison and whether it passed (None when it could not be checked);
- evidence_refs: where the evidence lives (a metric series over a time range, a specific
  snapshot, a named device or interface, a time window such as a reporting gap);
- lesson_key: which lesson explains the finding and the read-only Linux commands to run.
  Lessons live outside the engine (Phase 3); subjects in evidence_refs (device "sdd",
  interface "eth0") let a lesson fill in commands such as `iostat -x 1 sdd`.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

# Ordered from most to least severe; unknown is listed last because it is not a judgement.
Status = Literal["critical", "warning", "info", "ok", "unknown"]
STATUS_ORDER: tuple[Status, ...] = ("critical", "warning", "info", "ok", "unknown")

Category = Literal["evidence", "cpu", "memory", "disk", "network"]
CATEGORY_ORDER: tuple[Category, ...] = ("evidence", "cpu", "memory", "disk", "network")

Scope = Literal["all", "cpu", "memory", "disk", "network"]

# Phase 2 investigations run synchronously and are stored only once complete. Phase 4
# (on-demand agent diagnostics) will add states such as "pending" and "collecting".
InvestigationState = Literal["completed"]

Aggregation = Literal[
    "latest", "mean", "p95", "max", "min", "fraction", "total", "rate", "count", "value", "correlation"
]
Operator = Literal[">=", ">", "<=", "<", "=="]


class Observation(BaseModel):
    """One measured fact, e.g. the 95th percentile of CPU usage over the window."""

    # Stable identifier, e.g. "cpu_usage_percent.p95" or "interface.eth0.drops_total".
    key: str
    # The stored metric it was derived from (a metric_snapshots column), when there is one.
    metric: str | None = None
    label: str
    value: float | int | str | None
    unit: str | None = None
    aggregation: Aggregation = "value"


class Check(BaseModel):
    """One condition a rule evaluated: the "why" behind a finding."""

    id: str
    description: str
    metric: str | None = None
    operator: Operator | None = None
    value: float | int | None = None
    threshold: float | int | None = None
    # True/False when evaluated; None when it could not be evaluated (missing evidence).
    passed: bool | None


class EvidenceRef(BaseModel):
    """Where a finding's evidence lives, so it can be charted, cited or inspected."""

    kind: Literal["series", "snapshot", "device", "interface", "window"]
    metric: str | None = None
    snapshot_id: int | None = None
    timestamp: datetime | None = None
    start: datetime | None = None
    end: datetime | None = None
    # A named subject: the block device ("sdd"), interface ("eth0") or mount path ("/").
    name: str | None = None
    path: str | None = None
    value: float | int | None = None
    note: str | None = None


class RuleResult(BaseModel):
    """What a rule returns. The engine adds the rule's identity to make a Finding."""

    status: Status
    title: str = Field(max_length=200)
    summary: str
    observations: list[Observation] = []
    reasoning: list[Check] = []
    evidence_refs: list[EvidenceRef] = []


class Finding(RuleResult):
    rule_id: str = Field(max_length=64)
    rule_version: int = Field(ge=1)
    category: Category
    lesson_key: str = Field(max_length=64)


class StoredFinding(Finding):
    """A finding as stored and served: the engine's Finding plus its database id, which
    addresses it in other endpoints (e.g. its guidance)."""

    id: int


class StatusCounts(BaseModel):
    critical: int = 0
    warning: int = 0
    info: int = 0
    ok: int = 0
    unknown: int = 0


# --- HTTP API -------------------------------------------------------------------

WINDOW_MINUTES_MIN = 5
WINDOW_MINUTES_MAX = 1440  # 24 hours


class InvestigationRequest(BaseModel):
    hostname: str = Field(min_length=1, max_length=255)
    scope: Scope = "all"
    window_minutes: int = Field(default=15, ge=WINDOW_MINUTES_MIN, le=WINDOW_MINUTES_MAX)
    # End of the window; defaults to now. Lets a learner investigate the past ("what
    # happened at 03:00?"). Must include a timezone so nothing depends on server settings.
    window_end: datetime | None = None

    @field_validator("window_end")
    @classmethod
    def require_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("window_end must include a timezone, e.g. 2026-12-19T03:00:00Z")
        return value


class InvestigationSummary(BaseModel):
    id: int
    hostname: str
    scope: Scope
    status: InvestigationState
    # Worst status among the health findings. "unknown" when none could be evaluated.
    # status_counts always shows how many findings were unknown.
    overall_status: Status
    window_start: datetime
    window_end: datetime
    requested_at: datetime
    completed_at: datetime | None
    engine_version: str
    status_counts: StatusCounts


class InvestigationResponse(InvestigationSummary):
    evidence_summary: dict
    findings: list[StoredFinding]
