"""HTTP API for investigations. The database session is mocked (see conftest.py)."""

from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import OperationalError

from app.investigations.engine import ENGINE_VERSION
from app.investigations.router import utc_now
from app.main import app
from app.models import InvestigationRecord, MetricSnapshotRecord
from investigation_factories import WINDOW_START, make_sample, make_samples

client = TestClient(app)
URL = "/api/v1/investigations"
NOW = WINDOW_START + timedelta(minutes=15)

pytestmark = pytest.mark.usefixtures("db_session")


@pytest.fixture(autouse=True)
def fixed_clock():
    app.dependency_overrides[utc_now] = lambda: NOW
    yield
    app.dependency_overrides.pop(utc_now, None)


def to_row(sample) -> MetricSnapshotRecord:
    """A Sample as the database row snapshots_in_window_query would return."""
    values = asdict(sample)
    interfaces = values.pop("interfaces")
    values["id"] = values.pop("snapshot_id")
    values["network_interfaces"] = None if interfaces is None else list(interfaces)
    values.update(hostname="montra-dev", os="Linux", physical_cores=4, memory_used_gb=4.0,
                  network_bytes_sent=0, network_bytes_received=0)
    return MetricSnapshotRecord(**values)


def prepare(db_session: MagicMock, samples, host_exists: bool = True) -> None:
    """Make the mocked session answer like PostgreSQL would."""
    db_session.scalar.return_value = 1 if host_exists else None
    db_session.scalars.return_value.all.return_value = [to_row(s) for s in samples]

    def assign_ids():
        record = db_session.add.call_args.args[0]
        record.id = 7
        for index, finding in enumerate(record.findings, start=1):
            finding.id = index

    db_session.flush.side_effect = assign_ids


def post(**body):
    return client.post(URL, json={"hostname": "montra-dev", **body})


def window_sql(db_session: MagicMock) -> str:
    statement = db_session.scalars.call_args.args[0]
    return str(statement.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))


# --- POST: creating an investigation ------------------------------------------------


def test_create_returns_201_with_findings(db_session: MagicMock) -> None:
    prepare(db_session, make_samples(150))

    response = post()

    assert response.status_code == 201
    body = response.json()
    assert body["id"] == 7
    assert body["status"] == "completed"
    assert body["overall_status"] == "ok"
    assert body["engine_version"] == ENGINE_VERSION
    assert body["scope"] == "all"
    assert body["window_end"] == "2026-12-19T10:15:00Z"
    assert body["window_start"] == "2026-12-19T10:00:00Z"
    assert len(body["findings"]) == 13
    assert body["status_counts"] == {"critical": 0, "warning": 0, "info": 0, "ok": 13, "unknown": 0}
    assert body["evidence_summary"]["samples"] == 150
    assert body["evidence_summary"]["limits"]["expected_interval_seconds"] == 6.0


def test_investigation_and_findings_are_stored_in_one_transaction(db_session: MagicMock) -> None:
    prepare(db_session, make_samples(150))

    post()

    # One object added (findings attached to it), one commit, no rollback.
    db_session.add.assert_called_once()
    record = db_session.add.call_args.args[0]
    assert isinstance(record, InvestigationRecord)
    assert len(record.findings) == 13
    db_session.commit.assert_called_once()
    db_session.rollback.assert_not_called()


@pytest.mark.parametrize("failing_step", ["flush", "commit"])
def test_database_failure_rolls_back_everything_and_returns_500(db_session: MagicMock, failing_step) -> None:
    prepare(db_session, make_samples(150))
    getattr(db_session, failing_step).side_effect = OperationalError("INSERT ...", {}, Exception("connection lost"))

    response = post()

    assert response.status_code == 500
    assert response.json() == {"detail": "Could not create the investigation."}
    db_session.rollback.assert_called_once()
    if failing_step == "flush":
        db_session.commit.assert_not_called()


def test_failure_while_reading_evidence_returns_500(db_session: MagicMock) -> None:
    db_session.scalar.side_effect = OperationalError("SELECT", {}, Exception("down"))

    assert post().status_code == 500
    db_session.add.assert_not_called()


def test_unknown_host_is_404_and_nothing_is_stored(db_session: MagicMock) -> None:
    prepare(db_session, [], host_exists=False)

    response = post(hostname="typo-host")

    assert response.status_code == 404
    assert response.json() == {"detail": "No metric snapshots found for host 'typo-host'."}
    db_session.add.assert_not_called()


def test_known_host_without_samples_in_window_is_stored_as_unknown(db_session: MagicMock) -> None:
    prepare(db_session, [])

    body = post().json()

    assert body["overall_status"] == "unknown"
    assert body["status_counts"]["unknown"] == 12
    assert body["findings"][0]["rule_id"] == "evidence.coverage"


def test_window_end_and_minutes_define_the_queried_window(db_session: MagicMock) -> None:
    prepare(db_session, [])

    body = post(window_minutes=30, window_end="2026-12-19T09:00:00+08:00").json()

    assert body["window_start"] == "2026-12-19T00:30:00Z"
    assert body["window_end"] == "2026-12-19T01:00:00Z"
    sql = window_sql(db_session)
    assert "metric_snapshots.timestamp >= '2026-12-19 08:30:00+08:00'" in sql
    assert "metric_snapshots.timestamp < '2026-12-19 09:00:00+08:00'" in sql


def test_scope_limits_the_rules(db_session: MagicMock) -> None:
    prepare(db_session, make_samples(150))

    body = post(scope="memory").json()

    assert {f["category"] for f in body["findings"]} == {"evidence", "memory"}


def test_findings_are_sorted_most_severe_first(db_session: MagicMock) -> None:
    prepare(db_session, make_samples(150, cpu_usage_percent=95.0, disk_usage_percent=85.0))

    findings = post().json()["findings"]

    assert findings[0]["status"] == "critical"
    assert findings[0]["rule_id"] == "cpu.utilisation"
    assert findings[1]["rule_id"] == "disk.space"


def test_finding_structure_is_returned_in_full(db_session: MagicMock) -> None:
    prepare(db_session, make_samples(150))

    finding = next(f for f in post().json()["findings"] if f["rule_id"] == "disk.space")

    assert finding["lesson_key"] == "disk-space"
    assert finding["rule_version"] == 1
    assert {"key", "metric", "label", "value", "unit", "aggregation"} <= set(finding["observations"][0])
    assert {"id", "description", "operator", "value", "threshold", "passed"} <= set(finding["reasoning"][0])
    assert {"kind": "device", "name": "sdd", "path": "/"}.items() <= finding["evidence_refs"][1].items()


@pytest.mark.parametrize(
    "body",
    [
        {"window_minutes": 4},
        {"window_minutes": 1441},
        {"scope": "gpu"},
        {"hostname": ""},
        {"window_end": "2026-12-19T10:00:00"},  # no timezone
    ],
)
def test_invalid_requests_are_rejected(db_session: MagicMock, body) -> None:
    response = client.post(URL, json={"hostname": "montra-dev", **body})

    assert response.status_code == 422
    db_session.add.assert_not_called()


def test_window_end_in_the_future_is_rejected(db_session: MagicMock) -> None:
    response = post(window_end=(NOW + timedelta(minutes=5)).isoformat())

    assert response.status_code == 422
    assert response.json() == {"detail": "window_end cannot be in the future."}


def test_small_clock_skew_is_tolerated(db_session: MagicMock) -> None:
    prepare(db_session, [])

    assert post(window_end=(NOW + timedelta(seconds=30)).isoformat()).status_code == 201


# --- GET: reading investigations back -----------------------------------------------


def created_record(db_session: MagicMock, samples) -> InvestigationRecord:
    prepare(db_session, samples)
    post()
    record = db_session.add.call_args.args[0]
    db_session.reset_mock()
    return record


def test_get_returns_the_same_result_as_create(db_session: MagicMock) -> None:
    prepare(db_session, make_samples(150, memory_usage_percent=85.0))
    created = post().json()
    record = db_session.add.call_args.args[0]
    db_session.scalars.return_value.first.return_value = record

    response = client.get(f"{URL}/7")

    assert response.status_code == 200
    assert response.json() == created


def test_get_unknown_investigation_is_404(db_session: MagicMock) -> None:
    db_session.scalars.return_value.first.return_value = None

    assert client.get(f"{URL}/999").status_code == 404


def test_list_returns_summaries_newest_first(db_session: MagicMock) -> None:
    record = created_record(db_session, make_samples(150))
    db_session.scalars.return_value.all.return_value = [record]

    response = client.get(URL, params={"hostname": "montra-dev", "limit": 5})

    assert response.status_code == 200
    [summary] = response.json()
    assert summary["id"] == 7
    assert "findings" not in summary
    sql = window_sql(db_session)
    assert "investigations.hostname = 'montra-dev'" in sql
    assert " ".join(sql.split()).endswith("ORDER BY investigations.requested_at DESC, investigations.id DESC LIMIT 5")


@pytest.mark.parametrize("limit", [0, 101])
def test_list_rejects_invalid_limit(limit) -> None:
    assert client.get(URL, params={"limit": limit}).status_code == 422


# --- Engine 1.2.0: overall status, and older stored investigations ----------------------


def test_new_investigation_stores_unknown_for_mixed_ok_and_unknown(db_session: MagicMock) -> None:
    # An old agent: CPU, memory and disk usage are judged ok; newer metrics are missing.
    prepare(db_session, [make_sample(i, old_agent=True) for i in range(150)])

    body = post().json()
    record = db_session.add.call_args.args[0]

    assert body["engine_version"] == ENGINE_VERSION == "1.2.0"
    assert body["status_counts"]["ok"] >= 3 and body["status_counts"]["unknown"] >= 8
    assert body["overall_status"] == "unknown"
    assert (record.overall_status, record.engine_version) == ("unknown", "1.2.0")


def test_new_all_ok_investigation_stores_ok(db_session: MagicMock) -> None:
    prepare(db_session, make_samples(150))

    body = post().json()

    assert body["status_counts"]["unknown"] == 0
    assert body["overall_status"] == "ok"


def test_older_stored_investigation_keeps_its_stored_overall_status(db_session: MagicMock) -> None:
    """Records are served as stored: an engine 1.1.1 result of "ok" alongside unknown findings
    is not recomputed (or rewritten) under the 1.2.0 rule."""
    prepare(db_session, [make_sample(i, old_agent=True) for i in range(150)])
    post()
    record = db_session.add.call_args.args[0]
    record.engine_version, record.overall_status = "1.1.1", "ok"
    db_session.scalars.return_value.first.return_value = record
    db_session.reset_mock(return_value=False, side_effect=False)

    body = client.get(f"{URL}/7").json()

    assert (body["engine_version"], body["overall_status"]) == ("1.1.1", "ok")
    assert body["status_counts"]["unknown"] >= 8
    db_session.add.assert_not_called()
    db_session.commit.assert_not_called()
