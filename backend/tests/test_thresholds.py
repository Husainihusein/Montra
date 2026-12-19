import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import app
from app.thresholds import Threshold, status_for

client = TestClient(app)


@pytest.mark.parametrize(
    ("metric", "percent", "expected"),
    [
        ("cpu", 74.9, "ok"),
        ("cpu", 75, "warning"),
        ("cpu", 89.9, "warning"),
        ("cpu", 90, "critical"),
        ("memory", 79.9, "ok"),
        ("memory", 80, "warning"),
        ("memory", 90, "critical"),
        ("disk", 0, "ok"),
        ("disk", 95, "critical"),
        ("disk", 100, "critical"),
    ],
)
def test_status_for(metric: str, percent: float, expected: str) -> None:
    assert status_for(metric, percent) == expected  # type: ignore[arg-type]


@pytest.mark.parametrize(("warning", "critical"), [(90, 90), (95, 90), (-1, 50), (50, 101)])
def test_threshold_rejects_invalid_limits(warning: float, critical: float) -> None:
    with pytest.raises(ValidationError):
        Threshold(warning=warning, critical=critical)


def test_get_thresholds_returns_all_limits() -> None:
    response = client.get("/api/v1/thresholds")

    assert response.status_code == 200
    assert response.json() == {
        "cpu": {"warning": 75.0, "critical": 90.0},
        "memory": {"warning": 80.0, "critical": 90.0},
        "disk": {"warning": 80.0, "critical": 90.0},
    }



def test_investigation_limits_are_valid_and_record_the_agent_interval() -> None:
    from app.thresholds import INVESTIGATION_LIMITS

    # 5 s agent sleep + 1 s CPU measurement.
    assert INVESTIGATION_LIMITS.expected_interval_seconds == 6.0
    assert INVESTIGATION_LIMITS.load_per_core.warning < INVESTIGATION_LIMITS.load_per_core.critical
    # Serialisable, because every investigation stores the limits it used.
    assert INVESTIGATION_LIMITS.model_dump()["iowait_percent"] == {"warning": 10.0, "critical": 25.0}


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("expected_interval_seconds", 0),
        ("gap_factor", 1),
        ("min_samples", 1),
        ("min_coverage", 1.5),
        ("sustained_fraction", 0),
        ("min_paired_samples", 2),
    ],
)
def test_investigation_limits_reject_invalid_values(field: str, value: float) -> None:
    from app.thresholds import INVESTIGATION_LIMITS, InvestigationLimits

    values = INVESTIGATION_LIMITS.model_dump()
    values[field] = value

    with pytest.raises(ValidationError):
        InvestigationLimits(**values)


def test_dashboard_thresholds_endpoint_is_unchanged_by_investigation_limits() -> None:
    assert set(client.get("/api/v1/thresholds").json()) == {"cpu", "memory", "disk"}
