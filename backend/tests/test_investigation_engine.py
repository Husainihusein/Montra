"""The investigation engine: rule selection, ordering, isolation and overall status."""

import pytest

from app.investigations import engine
from app.investigations.evidence import InterfaceSample
from app.investigations.rules import ALL_RULES
from app.investigations.rules.common import RuleSpec
from app.investigations.schemas import CATEGORY_ORDER, Finding, RuleResult
from investigation_factories import make_evidence, make_sample, make_samples


def finding(status: str, category: str = "cpu", rule_id: str = "x") -> Finding:
    return Finding(status=status, title="t", summary="s", rule_id=rule_id, rule_version=1, category=category, lesson_key="k")


# --- Registry ----------------------------------------------------------------------


def test_rule_ids_are_unique_and_every_rule_has_a_lesson() -> None:
    ids = [rule.rule_id for rule in ALL_RULES]

    assert len(ids) == len(set(ids)) == 13
    for rule in ALL_RULES:
        assert rule.lesson_key and rule.version >= 1
        assert rule.rule_id.startswith(rule.category + ".")


@pytest.mark.parametrize("scope", ["cpu", "memory", "disk", "network"])
def test_scope_selects_its_rules_plus_evidence(scope) -> None:
    categories = {rule.category for rule in engine.select_rules(scope)}

    assert categories == {"evidence", scope}


def test_all_scope_runs_every_rule() -> None:
    assert len(engine.select_rules("all")) == len(ALL_RULES)


# --- Running -----------------------------------------------------------------------


def test_healthy_host_gives_ok_overall() -> None:
    findings = engine.run_rules(make_evidence(make_samples(150)))

    assert engine.overall_status(findings) == "ok"
    assert engine.status_counts(findings).unknown == 0


def test_same_evidence_gives_identical_findings() -> None:
    evidence = make_evidence(make_samples(150, cpu_usage_percent=lambda i: float(i % 97)))

    first = [f.model_dump() for f in engine.run_rules(evidence)]
    second = [f.model_dump() for f in engine.run_rules(evidence)]

    assert first == second


def test_findings_are_sorted_by_severity_then_category() -> None:
    samples = make_samples(150, cpu_usage_percent=95.0, disk_usage_percent=lambda i: 85.0)

    findings = engine.run_rules(make_evidence(samples))
    keys = [(engine.STATUS_ORDER.index(f.status), CATEGORY_ORDER.index(f.category), f.rule_id) for f in findings]

    assert keys == sorted(keys)
    assert findings[0].rule_id == "cpu.utilisation"


def test_a_crashing_rule_becomes_unknown_and_others_still_run(caplog) -> None:
    def broken(evidence):
        raise ZeroDivisionError("bug")

    rules = (*ALL_RULES[:2], RuleSpec("cpu.broken", 1, "cpu", "lesson", broken))

    findings = engine.run_rules(make_evidence(make_samples(150)), rules=rules)

    broken_finding = next(f for f in findings if f.rule_id == "cpu.broken")
    assert broken_finding.status == "unknown"
    assert "internal error" in broken_finding.summary
    assert len(findings) == 3
    assert "cpu.broken failed" in caplog.text


# --- Overall status: unknown is never healthy ---------------------------------------


def test_no_samples_gives_unknown_overall() -> None:
    findings = engine.run_rules(make_evidence([]))

    assert engine.overall_status(findings) == "unknown"
    counts = engine.status_counts(findings)
    assert counts.unknown == len(findings) - 1  # every health finding
    assert counts.warning == 1  # evidence.coverage: "No samples in this window"


def test_all_health_findings_unknown_gives_unknown() -> None:
    assert engine.overall_status([finding("unknown"), finding("unknown", "disk"), finding("ok", "evidence")]) == "unknown"


def test_mixed_ok_and_unknown_gives_unknown() -> None:
    """Engine 1.2.0: a host is only ok when every health check was evaluated and passed."""
    findings = [finding("ok"), finding("unknown", "disk"), finding("unknown", "network")]

    assert engine.overall_status(findings) == "unknown"
    assert engine.status_counts(findings).unknown == 2


def test_a_single_unknown_among_many_ok_gives_unknown() -> None:
    findings = [finding("ok", category) for category in ("cpu", "memory", "disk", "network") for _ in range(5)]

    assert engine.overall_status([*findings, finding("unknown", "disk")]) == "unknown"


def test_evidence_warning_does_not_make_the_host_unhealthy() -> None:
    assert engine.overall_status([finding("ok"), finding("warning", "evidence")]) == "ok"


def test_evidence_finding_alone_gives_unknown() -> None:
    assert engine.overall_status([finding("ok", "evidence")]) == "unknown"


def test_no_findings_gives_unknown() -> None:
    assert engine.overall_status([]) == "unknown"


@pytest.mark.parametrize(
    ("statuses", "expected"),
    [
        # Only all-ok gives ok.
        (["ok"], "ok"),
        (["ok", "ok", "ok"], "ok"),
        # Without critical, warning or info, any unknown gives unknown.
        (["unknown"], "unknown"),
        (["unknown", "ok"], "unknown"),
        (["ok", "unknown", "ok"], "unknown"),
        # critical > warning > info > unknown.
        (["ok", "info"], "info"),
        (["info", "unknown", "ok"], "info"),
        (["unknown", "warning"], "warning"),
        (["info", "warning", "unknown"], "warning"),
        (["critical", "ok"], "critical"),
        (["unknown", "info", "warning", "critical", "ok"], "critical"),
    ],
)
def test_overall_priority(statuses, expected) -> None:
    assert engine.overall_status([finding(s) for s in statuses]) == expected
    # Order of findings never matters.
    assert engine.overall_status([finding(s) for s in reversed(statuses)]) == expected


def test_overall_priority_is_critical_warning_info_unknown_ok() -> None:
    assert engine.OVERALL_PRIORITY == ("critical", "warning", "info", "unknown", "ok")


def test_rules_keep_their_own_worst_helper() -> None:
    """Rules combining sub-results (network.errors) still use worst(), unchanged by 1.2.0."""
    from app.investigations.rules.common import worst

    assert worst(["ok", "unknown"]) == "ok"
    assert worst(["unknown"]) == "unknown"


def test_old_agent_data_gives_ok_with_many_unknowns() -> None:
    findings = engine.run_rules(make_evidence([make_sample(i, old_agent=True) for i in range(150)]))

    counts = engine.status_counts(findings)
    # CPU, memory and disk usage are still judged ok, but 8+ checks could not be evaluated, so
    # the host cannot be called healthy (engine 1.2.0; it was "ok" before).
    assert engine.overall_status(findings) == "unknown"
    assert counts.ok >= 3
    assert counts.unknown >= 8


# --- Structure for the learning experience (Phase 3) --------------------------------


SCENARIOS = {
    "healthy": make_samples(150),
    "stressed": make_samples(
        150, cpu_usage_percent=95.0, load_1=20.0, cpu_iowait_percent=30.0, memory_usage_percent=95.0,
        swap_in_mb_s=2.0, swap_used_gb=1.5, disk_usage_percent=95.0, disk_inodes_usage_percent=95.0,
        disk_read_iops=800.0, interfaces=(InterfaceSample("eth0", 1, 0, 2, 0),),
    ),
    "old agent": [make_sample(i, old_agent=True) for i in range(150)],
    "empty": [],
}


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_every_finding_is_structured_for_explanation(scenario) -> None:
    for f in engine.run_rules(make_evidence(SCENARIOS[scenario])):
        # Why: every finding records at least one check, and each check is explicit.
        assert f.reasoning, f.rule_id
        for c in f.reasoning:
            assert c.id and c.description
        # Where: every finding points at evidence (at least the window).
        assert f.evidence_refs, f.rule_id
        # What: evaluated findings carry observations with stable keys and labels.
        if f.status != "unknown":
            assert f.observations, f.rule_id
            for o in f.observations:
                assert o.key and o.label
        # It all serialises to JSON for storage.
        assert Finding.model_validate_json(f.model_dump_json()) == f


def test_stressed_host_findings() -> None:
    findings = {f.rule_id: f for f in engine.run_rules(make_evidence(SCENARIOS["stressed"]))}

    assert engine.overall_status(list(findings.values())) == "critical"
    assert findings["cpu.utilisation"].status == "critical"
    assert findings["memory.pressure"].status == "critical"
    assert findings["disk.iowait_correlation"].status == "warning"
    assert findings["network.errors_drops"].status == "critical"


def test_engine_and_rule_versions() -> None:
    """1.0.1 changed wording only; 1.1.0 changed memory.swap's behaviour (v2); 1.1.1 changed
    how memory.swap displays small amounts; 1.2.0 changed overall_status only. No other rule
    changed."""
    versions = {rule.rule_id: rule.version for rule in ALL_RULES}

    assert engine.ENGINE_VERSION == "1.2.0"
    assert versions.pop("memory.swap") == 2
    assert set(versions.values()) == {1}
