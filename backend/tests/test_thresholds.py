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

