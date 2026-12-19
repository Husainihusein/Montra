"""Network rule on synthetic evidence (no database)."""

import pytest

from app.investigations.evidence import InterfaceSample
from app.investigations.rules import network
from investigation_factories import make_evidence, make_sample, make_samples


def observation(result, key):
    return next(o for o in result.observations if o.key == key)


def interfaces(eth0=(0, 0, 0, 0), wlan0=None):
    entries = [InterfaceSample("eth0", *eth0)]
    if wlan0 is not None:
        entries.append(InterfaceSample("wlan0", *wlan0))
    return tuple(entries)


def test_no_errors_or_drops_is_ok() -> None:
    result = network.errors_drops(make_evidence(make_samples(150)))

    assert (result.status, result.title) == ("ok", "No network errors or drops")
    assert [ref.name for ref in result.evidence_refs if ref.kind == "interface"] == ["eth0"]


@pytest.mark.parametrize(
    ("pattern", "status", "title_start"),
    [
        (lambda i: interfaces(eth0=(2, 0, 0, 0)), "critical", "Frequent network errors"),
        (lambda i: interfaces(eth0=(1, 0, 0, 0) if i == 70 else (0, 0, 0, 0)), "warning", "Network errors"),
        (lambda i: interfaces(eth0=(0, 0, 3, 0) if i % 2 else (0, 0, 0, 0)), "warning", "Frequent packet drops"),
        (lambda i: interfaces(eth0=(0, 0, 0, 1) if i == 10 else (0, 0, 0, 0)), "info", "Occasional packet drops"),
    ],
)
def test_error_and_drop_levels(pattern, status, title_start) -> None:
    result = network.errors_drops(make_evidence(make_samples(150, interfaces=pattern)))

    assert result.status == status
    assert result.title.startswith(title_start)
    assert result.title.endswith("eth0")


def test_errors_are_totalled_and_first_occurrence_cited() -> None:
    samples = make_samples(150, interfaces=lambda i: interfaces(eth0=(1, 1, 0, 0) if i in (40, 41) else (0, 0, 0, 0)))

    result = network.errors_drops(make_evidence(samples))

    assert observation(result, "interface.eth0.errors_total").value == 4
    first = next(ref for ref in result.evidence_refs if ref.note == "first errors")
    assert (first.snapshot_id, first.name) == (41, "eth0")


def test_worst_interface_is_named_and_every_interface_reported() -> None:
    samples = make_samples(150, interfaces=lambda i: interfaces(eth0=(0, 0, 0, 0), wlan0=(0, 0, 5, 0)))

    result = network.errors_drops(make_evidence(samples))

    assert result.title == "Frequent packet drops on wlan0"
    assert observation(result, "interface.eth0.drops_total").value == 0
    assert observation(result, "interface.wlan0.drops_total").value == 750


def test_unknown_counts_are_not_treated_as_zero() -> None:
    # First sample after the agent starts: interfaces listed, counts unknown.
    samples = make_samples(150, interfaces=lambda i: interfaces(eth0=(None, None, None, None)))

    result = network.errors_drops(make_evidence(samples))

    assert result.status == "unknown"
    assert observation(result, "interface.eth0.intervals").value == 0


def test_one_unknown_direction_makes_that_interval_unknown() -> None:
    samples = make_samples(150, interfaces=lambda i: interfaces(eth0=(0, None, 0, 0) if i < 100 else (0, 0, 0, 0)))

    result = network.errors_drops(make_evidence(samples))

    assert observation(result, "interface.eth0.intervals").value == 50
    assert result.status == "ok"


def test_not_reported_is_unknown_not_healthy() -> None:
    result = network.errors_drops(make_evidence([make_sample(i, old_agent=True) for i in range(150)]))

    assert result.status == "unknown"
    assert "unknown, not healthy" in result.summary


def test_reported_but_empty_is_unknown() -> None:
    result = network.errors_drops(make_evidence(make_samples(150, interfaces=())))

    assert result.status == "unknown"
    assert "no network interfaces" in result.summary


def test_too_few_reporting_samples_is_unknown() -> None:
    samples = [make_sample(i, old_agent=i < 145) for i in range(150)]  # 5 new-agent samples

    result = network.errors_drops(make_evidence(samples))

    assert result.status == "unknown"
    assert "at least 10 are needed" in result.summary
