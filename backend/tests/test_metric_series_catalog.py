"""Tests for the metric series catalog (which metrics can be requested, and how)."""

from sqlalchemy.dialects import postgresql

from app.investigations.engine import run_rules
from app.metric_series.catalog import SERIES_METRICS
from app.models import MetricSnapshotRecord
from investigation_factories import make_evidence, make_samples


def sql(expression) -> str:
    return str(expression.compile(dialect=postgresql.dialect()))


def test_every_stored_metric_names_a_real_column() -> None:
    columns = set(MetricSnapshotRecord.__table__.columns.keys())
    for metric in SERIES_METRICS.values():
        assert set(metric.sources) <= columns, metric.name
        if not metric.derived:
            assert metric.name in columns


def test_derived_metrics_sum_both_sources_per_snapshot() -> None:
    iops = SERIES_METRICS["disk_iops"]
    throughput = SERIES_METRICS["disk_mb_s"]

    assert iops.derived and throughput.derived
    # SQL `a + b` is NULL when either side is NULL: a snapshot missing one source has no value.
    assert sql(iops.expression()) == "metric_snapshots.disk_read_iops + metric_snapshots.disk_write_iops"
    assert sql(throughput.expression()) == "metric_snapshots.disk_read_mb_s + metric_snapshots.disk_write_mb_s"


def test_stored_metric_reads_its_column() -> None:
    metric = SERIES_METRICS["cpu_usage_percent"]

    assert not metric.derived
    assert metric.unit == "%"
    assert sql(metric.expression()) == "metric_snapshots.cpu_usage_percent"


def test_counters_and_text_columns_are_not_offered() -> None:
    for name in ("network_bytes_sent", "network_bytes_received", "elapsed_seconds",
                 "network_interfaces", "hostname", "os", "disk_path", "disk_device", "id", "timestamp"):
        assert name not in SERIES_METRICS


def _series_metrics_cited(samples) -> set[str]:
    findings = run_rules(make_evidence(samples))
    return {ref.metric for f in findings for ref in f.evidence_refs if ref.kind == "series" and ref.metric}


def test_every_series_an_investigation_cites_can_be_charted() -> None:
    # Healthy evidence plus heavy iowait with busy disks (which brings in the correlation
    # rule's derived disk_iops series).
    cited = _series_metrics_cited(make_samples(150)) | _series_metrics_cited(
        make_samples(150, cpu_iowait_percent=lambda i: 30.0 if i % 2 else 2.0,
                     disk_read_iops=lambda i: 900.0 if i % 2 else 10.0)
    )

    assert "disk_iops" in cited
    assert cited <= set(SERIES_METRICS)
