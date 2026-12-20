"""The real guidance content against the real rules and lessons.

Scenarios run each guided rule on generated evidence, so every check id a guide selects on and
every observation key it shows must be something the rule actually emits; a rule change that
renames them fails here instead of silently changing which guidance a learner sees.
"""

import re

import pytest

from app.guidance.registry import GUIDES
from app.guidance.schemas import ContentModel, FindingGuide
from app.investigations.rules import ALL_RULES
from app.investigations.rules.common import RuleSpec
from app.investigations.schemas import Finding
from app.learning.registry import LESSONS
from tests.investigation_factories import make_evidence, make_samples

RULES = {rule.rule_id: rule for rule in ALL_RULES}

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
        ("older agent without load", make_evidence(make_samples(150, old_agent=True)), "unknown", "not-enough-data"),
    ],
}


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
