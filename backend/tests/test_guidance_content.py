"""The real guidance content against the real rules and lessons.

Scenarios run each guided rule on generated evidence, so every check id a guide selects on and
every observation key it shows must be something the rule actually emits; a rule change that
renames them fails here instead of silently changing which guidance a learner sees.
"""

import re

import pytest

from app.guidance.registry import GUIDES
from app.guidance.schemas import ContentModel, FindingGuide
from app.investigations.evidence import InterfaceSample
from app.investigations.rules import ALL_RULES
from app.investigations.rules.common import RuleSpec
from app.investigations.schemas import Finding
from app.learning.registry import LESSONS
from investigation_factories import make_evidence, make_sample, make_samples

RULES = {rule.rule_id: rule for rule in ALL_RULES}


def every_other_sample(count: int):
    """Samples 12 s apart instead of 6: no gaps, but the agent's interval has drifted."""
    return [make_sample(index * 2) for index in range(count)]


def spikes(peak: float, base: float, every: int = 20):
    return lambda index: peak if index % every == 0 else base


OLD_AGENT = make_evidence(make_samples(150, old_agent=True))
TOO_FEW = make_evidence(make_samples(5))

# rule id -> (scenario name, evidence, expected status, expected variant id)
SCENARIOS = {
    "cpu.load": [
        ("cpu contention", make_evidence(make_samples(150, load_1=12.0, cpu_usage_percent=95.0)), "warning", "cpu-contention"),
        ("far above capacity, busy CPUs", make_evidence(make_samples(150, load_1=20.0, cpu_usage_percent=95.0)), "critical", "cpu-contention"),
        ("high load, CPUs not busy", make_evidence(make_samples(150, load_1=12.0, cpu_usage_percent=20.0)), "warning", "waiting-not-computing"),
        ("far above capacity, CPUs not busy", make_evidence(make_samples(150, load_1=20.0, cpu_usage_percent=20.0)), "critical", "waiting-not-computing"),
        # cpu_usage_percent is required when stored; missing values only arise defensively.
        ("high load, CPU usage not evaluable", make_evidence(make_samples(150, load_1=12.0, cpu_usage_percent=None)), "warning", "high-load"),
        ("within capacity", make_evidence(make_samples(150)), "ok", "within-capacity"),
        ("CPU count not reported", make_evidence(make_samples(150, logical_cores=0)), "unknown", "core-count-missing"),
        ("too few samples", make_evidence(make_samples(5)), "unknown", "not-enough-data"),
        ("older agent without load", OLD_AGENT, "unknown", "not-enough-data"),
    ],
    "evidence.coverage": [
        ("a third of the samples", make_evidence(make_samples(50)), "warning", "sparse-evidence"),
        ("no samples at all", make_evidence([]), "warning", "sparse-evidence"),
        ("a two-minute gap", make_evidence(make_samples(60) + make_samples(70, start=80)), "info", "reporting-gaps"),
        ("older agent without newer metrics", OLD_AGENT, "info", "metrics-missing"),
        ("agent reporting every 12 s", make_evidence(every_other_sample(75)), "info", "metrics-missing"),
        ("complete", make_evidence(make_samples(150)), "ok", "complete"),
    ],
    "cpu.utilisation": [
        ("saturated", make_evidence(make_samples(150, cpu_usage_percent=95.0)), "critical", "sustained-high"),
        ("sustained high", make_evidence(make_samples(150, cpu_usage_percent=80.0)), "warning", "sustained-high"),
        ("brief spikes", make_evidence(make_samples(150, cpu_usage_percent=spikes(95.0, 20.0))), "info", "brief-spikes"),
        ("normal", make_evidence(make_samples(150)), "ok", "normal"),
        ("too few samples", TOO_FEW, "unknown", "not-enough-data"),
    ],
    "cpu.iowait": [
        ("severe", make_evidence(make_samples(150, cpu_iowait_percent=30.0)), "critical", "high-iowait"),
        ("high", make_evidence(make_samples(150, cpu_iowait_percent=12.0)), "warning", "high-iowait"),
        ("bursts", make_evidence(make_samples(150, cpu_iowait_percent=spikes(20.0, 1.0, every=10))), "info", "iowait-bursts"),
        ("low", make_evidence(make_samples(150)), "ok", "low-iowait"),
        ("older agent", OLD_AGENT, "unknown", "not-enough-data"),
        ("too few samples", TOO_FEW, "unknown", "not-enough-data"),
    ],
    "cpu.time_split": [
        ("kernel-heavy", make_evidence(make_samples(150, cpu_usage_percent=90.0, cpu_user_percent=30.0, cpu_system_percent=50.0)), "info", "kernel-heavy"),
        ("application-heavy", make_evidence(make_samples(150, cpu_usage_percent=90.0, cpu_user_percent=75.0, cpu_system_percent=10.0)), "info", "application-heavy"),
        ("not busy", make_evidence(make_samples(150)), "ok", "not-busy"),
        ("older agent", OLD_AGENT, "unknown", "not-enough-data"),
        ("system time missing", make_evidence(make_samples(150, cpu_system_percent=None)), "unknown", "not-enough-data"),
    ],
    "cpu.steal": [
        ("heavy steal", make_evidence(make_samples(150, cpu_steal_percent=15.0)), "critical", "hypervisor-steal"),
        ("steal", make_evidence(make_samples(150, cpu_steal_percent=6.0)), "warning", "hypervisor-steal"),
        ("no steal", make_evidence(make_samples(150)), "ok", "no-steal"),
        ("older agent", OLD_AGENT, "unknown", "not-enough-data"),
    ],
    # Unknown only so far: their other statuses fall back to the lesson (see below).
    "memory.pressure": [
        ("too few samples", TOO_FEW, "unknown", "not-enough-data"),
    ],
    "memory.swap": [
        ("swap activity missing", make_evidence(make_samples(150, swap_in_mb_s=None)), "unknown", "activity-missing"),
        ("swap usage missing", make_evidence(make_samples(150, swap_used_gb=None)), "unknown", "usage-missing"),
        ("older agent", OLD_AGENT, "unknown", "not-enough-data"),
    ],
    "disk.space": [
        ("too few samples", TOO_FEW, "unknown", "not-enough-data"),
    ],
    "disk.inodes": [
        ("filesystem without inode counts", make_evidence(make_samples(
            150, disk_inodes_total=None, disk_inodes_used=None, disk_inodes_usage_percent=None,
        )), "unknown", "not-enough-data"),
        ("older agent", OLD_AGENT, "unknown", "not-enough-data"),
    ],
    "disk.io_activity": [
        ("no block device found", make_evidence(make_samples(
            150, disk_device=None, disk_read_mb_s=None, disk_write_mb_s=None, disk_read_iops=None, disk_write_iops=None,
        )), "unknown", "not-enough-data"),
    ],
    "disk.iowait_correlation": [
        ("iowait raised, no disk I/O", make_evidence(make_samples(
            150, cpu_iowait_percent=15.0, disk_read_iops=None, disk_write_iops=None, disk_read_mb_s=None, disk_write_mb_s=None,
        )), "unknown", "too-few-pairs"),
        ("older agent", OLD_AGENT, "unknown", "not-enough-data"),
    ],
    "network.errors_drops": [
        ("only loopback or container links", make_evidence(make_samples(150, interfaces=())), "unknown", "no-interface-measured"),
        ("no complete interval yet", make_evidence(make_samples(
            150, interfaces=(InterfaceSample("eth0", None, None, None, None),),
        )), "unknown", "no-interface-measured"),
        ("older agent", OLD_AGENT, "unknown", "not-enough-data"),
    ],
}

# Findings whose rule has guidance for other statuses only: they keep the lesson's guidance.
LESSON_FALLBACKS = [
    ("memory.pressure", make_evidence(make_samples(150)), "ok"),
    ("memory.pressure", make_evidence(make_samples(150, memory_usage_percent=85.0)), "warning"),
    ("memory.swap", make_evidence(make_samples(150)), "ok"),
    ("memory.swap", make_evidence(make_samples(150, swap_total_gb=0.0)), "info"),
    ("disk.space", make_evidence(make_samples(150, disk_usage_percent=95.0)), "critical"),
    ("disk.inodes", make_evidence(make_samples(150)), "ok"),
    ("disk.io_activity", make_evidence(make_samples(150)), "ok"),
    ("disk.iowait_correlation", make_evidence(make_samples(150)), "ok"),
    ("network.errors_drops", make_evidence(make_samples(150)), "ok"),
]


def run(rule: RuleSpec, evidence) -> Finding:
    result = rule.evaluate(evidence)
    return Finding(rule_id=rule.rule_id, rule_version=rule.version, category=rule.category,
                   lesson_key=rule.lesson_key, **result.model_dump())


def scenario_findings(rule_id: str) -> list[tuple[str, Finding, str, str]]:
    return [(name, run(RULES[rule_id], evidence), status, variant) for name, evidence, status, variant in SCENARIOS[rule_id]]


def texts(model: ContentModel):
    """Every prose string in a piece of content, recursively."""
    for name, value in model:
        for item in value if isinstance(value, list) else [value]:
            if isinstance(item, ContentModel):
                yield from texts(item)
            elif isinstance(item, str) and name not in {"id", "lesson", "command", "term", "example_command"}:
                yield item


def guide_for(rule_id: str) -> FindingGuide:
    return GUIDES.get(rule_id, RULES[rule_id].version)


def test_every_guided_rule_has_scenarios() -> None:
    assert set(GUIDES.rule_ids()) == set(SCENARIOS)


@pytest.mark.parametrize("rule_id", sorted(SCENARIOS))
def test_guides_cover_the_current_rule_version(rule_id) -> None:
    assert guide_for(rule_id) is not None, f"no guidance for {rule_id} v{RULES[rule_id].version}"


@pytest.mark.parametrize(
    ("rule_id", "name"), [(rule_id, scenario[0]) for rule_id, scenarios in SCENARIOS.items() for scenario in scenarios]
)
def test_each_scenario_selects_the_expected_variant(rule_id, name) -> None:
    _, finding, status, expected = next(item for item in scenario_findings(rule_id) if item[0] == name)

    assert finding.status == status
    match = GUIDES.for_finding(finding)
    assert match is not None
    assert match.variant.id == expected
    # Measurements shown as confirmed must exist in this very finding.
    observed = {observation.key for observation in finding.observations}
    assert set(match.variant.understand.measured) <= observed


@pytest.mark.parametrize("rule_id", sorted(SCENARIOS))
def test_every_variant_is_exercised(rule_id) -> None:
    exercised = {variant for _, _, _, variant in SCENARIOS[rule_id]}

    assert exercised == {variant.id for variant in guide_for(rule_id).variants}


@pytest.mark.parametrize("rule_id", sorted(SCENARIOS))
def test_selection_uses_only_checks_the_rule_emits(rule_id) -> None:
    emitted = {check.id for _, finding, _, _ in scenario_findings(rule_id) for check in finding.reasoning}
    referenced = {check_id for variant in guide_for(rule_id).variants for check_id in variant.when.checks}

    assert referenced <= emitted


@pytest.mark.parametrize("rule_id", sorted(SCENARIOS))
def test_declared_statuses_match_what_the_rule_reports(rule_id) -> None:
    reported = {finding.status for _, finding, _, _ in scenario_findings(rule_id)}

    assert reported == set(guide_for(rule_id).statuses)


def test_guidance_points_to_lessons_instead_of_copying_them() -> None:
    """No long passage of lesson text reappears in guidance; it is referenced by id instead."""
    lesson_text = " ".join(text for lesson in LESSONS.ordered() for text in texts_of_lesson(lesson))
    for rule_id in GUIDES.rule_ids():
        for text in texts(guide_for(rule_id)):
            for sentence in re.split(r"(?<=[.:;])\s+", text):
                if len(sentence) >= 60:
                    assert sentence not in lesson_text, f"{rule_id} copies lesson text: {sentence!r}"


def texts_of_lesson(lesson):
    yield from lesson.concept
    yield from lesson.why_it_matters
    yield from lesson.how_montra_measures
    yield from lesson.status_guidance.values()
    for command in lesson.commands:
        yield command.purpose
        yield command.healthy_looks_like
        yield from command.look_for
        yield from (field.meaning for field in command.output_fields)
        yield from (field.look_for for field in command.output_fields if field.look_for)
    yield from (term.definition for term in lesson.terms)


def test_hypotheses_are_worded_as_possibilities() -> None:
    """Interpretations never claim certainty they do not have."""
    certain = re.compile(r"\b(definitely|certainly|always means|proves|is caused by|root cause)\b", re.IGNORECASE)
    for rule_id in GUIDES.rule_ids():
        for text in texts(guide_for(rule_id)):
            assert not certain.search(text), f"{rule_id}: {text!r}"


def test_actions_are_conditional_and_never_change_things_from_a_metric_alone() -> None:
    for rule_id in GUIDES.rule_ids():
        for variant in guide_for(rule_id).variants:
            if variant.resolve is None:
                continue
            for action in variant.resolve.actions:
                assert action.when.strip(), f"{rule_id}/{variant.id}/{action.id} has no condition"
                if action.kind == "disruptive":
                    assert action.example_command is None


@pytest.mark.parametrize(("rule_id", "evidence", "status"), LESSON_FALLBACKS, ids=[f"{r} {s}" for r, _, s in LESSON_FALLBACKS])
def test_statuses_without_guidance_fall_back_to_the_lesson(rule_id, evidence, status) -> None:
    finding = run(RULES[rule_id], evidence)

    assert finding.status == status
    assert status not in guide_for(rule_id).statuses
    assert GUIDES.for_finding(finding) is None


@pytest.mark.parametrize("rule_id", sorted(SCENARIOS))
def test_every_status_falls_back_when_no_condition_matches(rule_id) -> None:
    """A finding whose checks match no specific variant gets its status's fallback variant."""
    guide = guide_for(rule_id)
    template = scenario_findings(rule_id)[0][1]
    for status in guide.statuses:
        bare = template.model_copy(update={"status": status, "reasoning": []})
        fallback = next(variant for variant in guide.variants if status in variant.when.statuses and variant.when.is_fallback)

        assert GUIDES.for_finding(bare).variant.id == fallback.id


def test_unknown_guidance_is_only_about_the_evidence() -> None:
    """Unknown findings never present a measurement or a change to the machine."""
    for rule_id in GUIDES.rule_ids():
        for variant in guide_for(rule_id).variants:
            if "unknown" not in variant.when.statuses:
                continue
            assert variant.understand.measured == []
            assert all(action.kind == "advice" for action in variant.resolve.actions)
            assert "not a" in " ".join(variant.understand.meaning), f"{rule_id}/{variant.id} must say it is not a result"


def test_every_command_step_has_readings_and_every_rule_points_to_evidence_when_unknown() -> None:
    for rule_id in GUIDES.rule_ids():
        guide = guide_for(rule_id)
        for variant in guide.variants:
            for step in variant.investigate:
                assert step.readings
            if "unknown" in variant.when.statuses:
                assert "evidence-coverage" in variant.learn.lessons
