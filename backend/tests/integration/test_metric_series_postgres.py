"""Metric series against a real PostgreSQL server (opt-in; see tests/integration/conftest.py).

These check what compiled-SQL tests cannot: date_bin and generate_series produce the same
bucket starts, empty buckets survive the LEFT JOIN, boundaries fall on the right side, the gap
SQL agrees with EvidenceBundle, and day-long buckets stay 24 h across a DST change.
"""

from collections.abc import Iterator
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, insert, select, text
from sqlalchemy.exc import InternalError
from sqlalchemy.orm import Session

from app.investigations.evidence import build_evidence
from app.main import app
from app.metric_series.router import get_series_db, utc_now
from app.models import MetricSnapshotRecord
from app.thresholds import INVESTIGATION_LIMITS

pytestmark = pytest.mark.postgres

HOST = "pytest-a4-web"
START = datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc)
NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
URL = "/api/v1/metrics/series"


def at(seconds: float) -> datetime:
    return START + timedelta(seconds=seconds)


def snapshot(timestamp: datetime, hostname: str = HOST, **overrides: object) -> MetricSnapshotRecord:
    values = dict(
        timestamp=timestamp, hostname=hostname, os="Linux", cpu_usage_percent=10.0, logical_cores=4,
        memory_total_gb=8.0, memory_used_gb=2.0, memory_available_gb=6.0, memory_usage_percent=25.0,
        disk_path="/", disk_total_gb=100.0, disk_used_gb=10.0, disk_free_gb=90.0, disk_usage_percent=10.0,
        network_bytes_sent=1, network_bytes_received=1, disk_read_iops=5.0, disk_write_iops=1.0,
    )
    values.update(overrides)
    return MetricSnapshotRecord(**values)


def store(session: Session, *records: MetricSnapshotRecord) -> list[MetricSnapshotRecord]:
    session.add_all(records)
    session.flush()  # inside the test's transaction, rolled back afterwards
    return list(records)


@pytest.fixture
def client(pg_session: Session) -> Iterator[TestClient]:
    app.dependency_overrides[get_series_db] = lambda: pg_session
    app.dependency_overrides[utc_now] = lambda: NOW
    yield TestClient(app)
    app.dependency_overrides.pop(get_series_db, None)
    app.dependency_overrides.pop(utc_now, None)


def iso(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def get(client: TestClient, start: datetime, end: datetime, metrics=("cpu_usage_percent",), **extra) -> dict:
    response = client.get(URL, params={"hostname": HOST, "metric": list(metrics), "start": iso(start),
                                       "end": iso(end), **extra})
    assert response.status_code == 200, response.text
    return response.json()


def evidence_gaps(session: Session, start: datetime, end: datetime) -> list[tuple[str, str]]:
    """EvidenceBundle.gaps for the same stored rows, as the investigation engine sees them."""
    from app.metrics import snapshots_in_window_query

    rows = session.scalars(snapshots_in_window_query(HOST, start, end)).all()
    bundle = build_evidence(rows, HOST, start, end, INVESTIGATION_LIMITS)
    return [(iso(gap.start.astimezone(timezone.utc)), iso(gap.end.astimezone(timezone.utc))) for gap in bundle.gaps]


def listed_gaps(body: dict) -> list[tuple[str, str]]:
    return [(gap["start"], gap["end"]) for gap in body["gaps"]]


# --- Raw ----------------------------------------------------------------------------


def test_raw_series_uses_the_half_open_window_and_keeps_microseconds(client: TestClient, pg_session: Session) -> None:
    _, first, second, _ = store(
        pg_session,
        snapshot(at(-0.000001)),
        snapshot(at(0), cpu_usage_percent=42.5),
        snapshot(at(6.412817), cpu_usage_percent=43.0, disk_write_iops=None),
        snapshot(at(60)),
    )

    body = get(client, START, at(60), metrics=["cpu_usage_percent", "disk_iops"])

    assert body["resolution"] == "raw"
    assert [p["snapshot_id"] for p in body["points"]] == [first.id, second.id]
    assert body["points"][1]["timestamp"] == "2026-12-19T10:00:06.412817Z"
    assert body["points"][0]["values"] == {"cpu_usage_percent": 42.5, "disk_iops": 6.0}
    # A missing source makes the derived value null, not the other source alone.
    assert body["points"][1]["values"]["disk_iops"] is None
    assert body["samples"] == 2
    assert body["metrics"][1]["available"] == 1


def test_raw_gaps_match_evidence_bundle(client: TestClient, pg_session: Session) -> None:
    store(pg_session, *(snapshot(at(s)) for s in (25, 31, 37, 60, 66, 66, 84, 102.000001)))
    end = at(150)

    body = get(client, START, end)

    assert body["resolution"] == "raw"
    assert listed_gaps(body) == evidence_gaps(pg_session, START, end)
    assert body["gap_count"] == len(body["gaps"]) >= 3


def test_window_given_in_another_offset_selects_the_same_instants(client: TestClient, pg_session: Session) -> None:
    store(pg_session, snapshot(at(0)), snapshot(at(6)))
    singapore = timezone(timedelta(hours=8))
    response = client.get(URL, params={"hostname": HOST, "metric": "cpu_usage_percent",
                                       "start": START.astimezone(singapore).isoformat(), "end": iso(at(12))})

    assert response.status_code == 200
    assert response.json()["samples"] == 2


def test_raw_overflow_falls_back_to_buckets(client: TestClient, pg_session: Session) -> None:
    # 60 s expects 10 samples (fits max_points=10), but the agent sent one per second.
    store(pg_session, *(snapshot(at(s)) for s in range(60)))

    body = get(client, START, at(60), max_points=10)

    assert body["resolution"] == "bucketed"
    assert body["bucket_seconds"] == 10
    assert [p["samples"] for p in body["points"]] == [10] * 6
    assert body["samples"] == 60


# --- Bucketed -----------------------------------------------------------------------


def test_every_bucket_is_returned_and_boundaries_fall_in_the_later_bucket(client: TestClient, pg_session: Session) -> None:
    # 24 h + 30 s: 481 buckets of 180 s, the last one 30 s long.
    end = START + timedelta(hours=24, seconds=30)
    store(
        pg_session,
        snapshot(at(0), cpu_usage_percent=10.0),
        snapshot(at(179.999999), cpu_usage_percent=30.0, disk_read_iops=None),
        snapshot(at(180), cpu_usage_percent=50.0),  # exactly on a boundary: second bucket
        snapshot(end - timedelta(microseconds=1), cpu_usage_percent=70.0),
    )

    body = get(client, START, end, metrics=["cpu_usage_percent", "disk_iops"])

    assert body["resolution"] == "bucketed"
    assert body["bucket_seconds"] == 180
    points = body["points"]
    assert len(points) == 481
    assert points[0]["start"] == iso(START)
    assert points[-1]["start"] == iso(START + timedelta(hours=24))
    assert points[-1]["end"] == iso(end)  # cut off at the window end
    assert all(b["start"] == a["end"] for a, b in zip(points, points[1:]))

    first, second, third = points[0], points[1], points[2]
    assert first["samples"] == 2
    assert first["values"]["cpu_usage_percent"] == {"avg": 20.0, "min": 10.0, "max": 30.0, "count": 2}
    # One snapshot lacked read IOPS: excluded from disk_iops, still counted in samples.
    assert first["values"]["disk_iops"] == {"avg": 6.0, "min": 6.0, "max": 6.0, "count": 1}
    assert second["samples"] == 1
    assert second["values"]["cpu_usage_percent"]["avg"] == 50.0
    assert third == {
        "start": iso(at(360)), "end": iso(at(540)), "samples": 0,
        "values": {"cpu_usage_percent": {"avg": None, "min": None, "max": None, "count": 0},
                   "disk_iops": {"avg": None, "min": None, "max": None, "count": 0}},
    }
    assert points[-1]["samples"] == 1


def test_bucketed_samples_equal_every_stored_snapshot_in_the_window(client: TestClient, pg_session: Session) -> None:
    end = START + timedelta(hours=6)
    # load_1 is nullable (older agents); every seventh snapshot lacks it.
    store(pg_session, *(snapshot(at(s), load_1=None if s % 7 == 0 else 1.0)
                        for s in range(0, 6 * 3600, 37)))
    store(pg_session, snapshot(end), snapshot(at(-1)), snapshot(at(5), hostname="pytest-a4-other"))

    body = get(client, START, end, metrics=["load_1"])
    stored = pg_session.scalar(
        select(func.count()).select_from(MetricSnapshotRecord).where(
            MetricSnapshotRecord.hostname == HOST,
            MetricSnapshotRecord.timestamp >= START, MetricSnapshotRecord.timestamp < end)
    )

    assert body["resolution"] == "bucketed"
    assert body["samples"] == stored == sum(p["samples"] for p in body["points"])
    assert body["metrics"][0]["available"] == sum(p["values"]["load_1"]["count"] for p in body["points"])
    assert body["metrics"][0]["available"] < body["samples"]


def test_bucketed_gaps_match_evidence_bundle(client: TestClient, pg_session: Session) -> None:
    end = START + timedelta(hours=2)
    times = [s for s in range(300, 7000, 6) if not 1800 <= s < 2400] + [3000.000001, 3018.000001, 3036.000002]
    times += [5000, 5000, 5000, 5040, 5040]  # equal timestamps, around a gap
    store(pg_session, *(snapshot(at(s)) for s in times))

    body = get(client, START, end)

    assert body["resolution"] == "bucketed"
    assert listed_gaps(body) == evidence_gaps(pg_session, START, end)
    assert body["gap_count"] == len(body["gaps"])


def test_empty_window_for_a_known_host_is_one_gap_and_unknown_host_is_404(client: TestClient, pg_session: Session) -> None:
    store(pg_session, snapshot(START - timedelta(days=2)))

    body = get(client, START, at(10))
    assert body["samples"] == 0
    assert listed_gaps(body) == [(iso(START), iso(at(10)))] == evidence_gaps(pg_session, START, at(10))

    bucketed = get(client, START, START + timedelta(hours=24))
    assert bucketed["resolution"] == "bucketed"
    assert all(p["samples"] == 0 for p in bucketed["points"])
    assert listed_gaps(bucketed) == [(iso(START), iso(START + timedelta(hours=24)))]

    response = client.get(URL, params={"hostname": "pytest-a4-nobody", "metric": "load_1",
                                       "start": iso(START), "end": iso(at(10))})
    assert response.status_code == 404


def test_day_buckets_stay_24_hours_across_a_dst_change(client: TestClient, pg_session: Session) -> None:
    # New York leaves daylight saving on 2026-11-01. With the session in that zone, adding
    # "1 day" would shift by 25 hours; make_interval(secs => 86400) must not.
    pg_session.execute(text("SET LOCAL TIME ZONE 'America/New_York'"))
    start = datetime(2026, 10, 29, 12, 0, tzinfo=timezone.utc)
    end = start + timedelta(days=7)
    store(pg_session, *(snapshot(start + timedelta(hours=h)) for h in range(0, 7 * 24, 5)))

    body = get(client, start, end, max_points=10)

    assert body["bucket_seconds"] == 86400
    starts = [datetime.fromisoformat(p["start"]) for p in body["points"]]
    assert starts == [start + timedelta(days=d) for d in range(7)]
    assert body["samples"] == sum(p["samples"] for p in body["points"]) == len(range(0, 7 * 24, 5))


# --- Transaction mode -----------------------------------------------------------------


def test_series_session_is_repeatable_read_and_refuses_writes(pg_engine: Engine) -> None:
    with Session(pg_engine) as session:
        get_series_db(session)

        assert session.execute(text("SHOW transaction_isolation")).scalar_one() == "repeatable read"
        assert session.execute(text("SHOW transaction_read_only")).scalar_one() == "on"
        with pytest.raises(InternalError, match="read-only transaction"):
            session.execute(insert(MetricSnapshotRecord).values(
                timestamp=START, hostname="pytest-a4-readonly", os="x", cpu_usage_percent=0, logical_cores=1,
                memory_total_gb=1, memory_used_gb=0, memory_available_gb=1, memory_usage_percent=0, disk_path="/",
                disk_total_gb=1, disk_used_gb=0, disk_free_gb=1, disk_usage_percent=0,
                network_bytes_sent=0, network_bytes_received=0,
            ))
        session.rollback()
