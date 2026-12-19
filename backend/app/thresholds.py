"""Thresholds module: the single source of truth for Montra's health limits.

The dashboard loads THRESHOLDS from GET /api/v1/thresholds instead of keeping its own copy,
and the investigation engine judges usage with the same status_for(). INVESTIGATION_LIMITS
holds the extra limits only the investigation rules need. Keeping every number here means
the dashboard and investigation results can never disagree.
"""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, model_validator

router = APIRouter(prefix="/api/v1/thresholds", tags=["thresholds"])

ThresholdMetric = Literal["cpu", "memory", "disk"]
Status = Literal["ok", "warning", "critical"]


class Threshold(BaseModel):
    """Values (usually percentages) at which a metric becomes a warning, then critical."""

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


class InvestigationLimits(BaseModel):
    """Limits used by the investigation rules, on top of THRESHOLDS.

    These are common starting points, not universal truths: a database server and a build
    machine behave differently. Every investigation stores the limits it used, so a result
    can be explained even after these values change.
    """

    model_config = ConfigDict(frozen=True)

    # --- Evidence ---
    # How often the agent is expected to report: 5 s sleep + 1 s CPU measurement. Coverage is
    # measured against this, never against the observed gaps (an outage would stretch those).
    # Change it here if the agent's interval changes; each investigation records the value.
    expected_interval_seconds: float = Field(gt=0)
    # A gap between samples longer than this many expected intervals counts as missing data.
    gap_factor: float = Field(gt=1)
    # A metric is only evaluated with at least this many values...
    min_samples: int = Field(ge=2)
    # ...covering at least this share of the samples expected in the window.
    min_coverage: float = Field(gt=0, le=1)
    # "Sustained" means at least this share of the available samples meet a condition.
    sustained_fraction: float = Field(gt=0, le=1)

    # --- CPU ---
    load_per_core: Threshold
    iowait_percent: Threshold
    steal_percent: Threshold
    # System time above this share of (user + system) time means kernel-heavy work.
    kernel_heavy_share: float = Field(gt=0, lt=1)

    # --- Memory ---
    # Swap-in above this rate (MB/s) counts as active swapping in a sample.
    swap_active_mb_s: float = Field(gt=0)
    # Swapping in at least this share of samples is a warning...
    swap_active_fraction: float = Field(gt=0, le=1)
    # ...and an average swap-in rate at or above this (MB/s) is critical.
    swap_in_critical_mb_s: float = Field(gt=0)

    # --- Disk ---
    inodes_percent: Threshold
    # Heuristics for "notable" I/O. Without the device's capacity Montra can't call I/O too
    # high, so these only describe activity and feed the iowait correlation.
    disk_notable_mb_s: float = Field(gt=0)
    disk_notable_iops: float = Field(gt=0)
    # Disk growth (GB/hour) is only reported for windows at least this long; shorter windows
    # are too noisy to project from.
    disk_growth_min_window_minutes: int = Field(ge=1)

    # --- Correlation ---
    # Correlating two metrics needs at least this many samples with both values.
    min_paired_samples: int = Field(ge=3)
    # A correlation coefficient at or above this counts as "moves together".
    correlation_strong: float = Field(gt=0, le=1)

    # --- Network ---
    # Errors or drops in at least this share of sample intervals count as frequent.
    network_frequent_fraction: float = Field(gt=0, le=1)


INVESTIGATION_LIMITS = InvestigationLimits(
    expected_interval_seconds=6.0,
    gap_factor=3.0,
    min_samples=10,
    min_coverage=0.5,
    sustained_fraction=0.8,
    load_per_core=Threshold(warning=1.0, critical=2.0),
    iowait_percent=Threshold(warning=10, critical=25),
    steal_percent=Threshold(warning=5, critical=10),
    kernel_heavy_share=0.5,
    swap_active_mb_s=0.1,
    swap_active_fraction=0.25,
    swap_in_critical_mb_s=1.0,
    inodes_percent=Threshold(warning=80, critical=90),
    disk_notable_mb_s=50.0,
    disk_notable_iops=300.0,
    disk_growth_min_window_minutes=30,
    min_paired_samples=10,
    correlation_strong=0.5,
    network_frequent_fraction=0.25,
)
