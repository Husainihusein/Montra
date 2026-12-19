"""Thresholds module: the single source of truth for Montra's health limits.

The dashboard loads these values from GET /api/v1/thresholds instead of keeping its own
copy, and the investigation engine will judge severity with status_for(). Keeping the
numbers in one place means the dashboard and investigation results can never disagree.
"""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, model_validator

router = APIRouter(prefix="/api/v1/thresholds", tags=["thresholds"])

ThresholdMetric = Literal["cpu", "memory", "disk"]
Status = Literal["ok", "warning", "critical"]


class Threshold(BaseModel):
    """Usage percentages at which a metric becomes a warning, then critical."""

    model_config = ConfigDict(frozen=True)

    warning: float
    critical: float

    @model_validator(mode="after")
    def warning_below_critical(self) -> "Threshold":
        if not 0 <= self.warning < self.critical <= 100:
            raise ValueError("thresholds need 0 <= warning < critical <= 100")
        return self


class Thresholds(BaseModel):
    """All health thresholds, as served to the dashboard."""

    model_config = ConfigDict(frozen=True)

    cpu: Threshold
    memory: Threshold
    disk: Threshold


THRESHOLDS = Thresholds(
    cpu=Threshold(warning=75, critical=90),
    memory=Threshold(warning=80, critical=90),
    disk=Threshold(warning=80, critical=90),
)


def status_for(metric: ThresholdMetric, percent: float) -> Status:
    """Status for a usage percentage. A value exactly on a threshold counts as reaching it."""
    threshold: Threshold = getattr(THRESHOLDS, metric)
    if percent >= threshold.critical:
        return "critical"
    if percent >= threshold.warning:
        return "warning"
    return "ok"


@router.get("")
def get_thresholds() -> Thresholds:
    """Return the health thresholds the dashboard and investigations both use."""
    return THRESHOLDS
