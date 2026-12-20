"""Guidance model, registry reference checks and variant selection, with small made-up guides."""

import pytest
from pydantic import ValidationError

from app.guidance.registry import GuideRegistry
from app.guidance.schemas import (
    Action,
    CommandRef,
    Condition,
    FindingGuide,
    Hypothesis,
    Learn,
    Reading,
    Resolve,
    Step,
    TermRef,
    Understand,
    Variant,
)
from app.guidance.selection import check_outcome, key_matches, matched_subjects, select_variant
from app.investigations.schemas import Check, Finding

VMSTAT = CommandRef(lesson="load-average", command="vmstat-run-queue")


def advice(**overrides) -> Action:
    values = dict(id="a", title="T", kind="advice", when="W", why_it_helps="Y", verify=["V"])
    return Action(**{**values, **overrides})


def runtime(**overrides) -> Action:
    values = dict(
        id="r", title="T", kind="runtime", when="W", why_it_helps="Y", verify=["V"],
        prerequisites=["P"], risks=["R"], side_effects=["S"], rollback="B",
        example_command="renice --priority 10 -p {pid}",
    )
    return Action(**{**values, **overrides})


def disruptive(**overrides) -> Action:
    values = dict(
        id="d", title="T", kind="disruptive", when="W", why_it_helps="Y", verify=["V"],
        prerequisites=["P"], risks=["R"], side_effects=["S"],
    )
    return Action(**{**values, **overrides})


def variant(variant_id: str = "v", statuses=("warning",), checks=None, **overrides) -> Variant:
    problem = bool(set(statuses) & {"warning", "critical"})
    values = dict(
        id=variant_id,
        when=Condition(statuses=list(statuses), checks=checks or {}),
        understand=Understand(meaning=["M"], measured=["load_1.mean"] if problem else []),
        learn=Learn(focus=["F"]),
        resolve=Resolve(summary="S", actions=[advice()]) if problem else None,
    )
    return Variant(**{**values, **overrides})


def guide(variants, statuses=("warning",), rule_id="cpu.load", rule_versions=(1,)) -> FindingGuide:
    return FindingGuide(rule_id=rule_id, rule_versions=list(rule_versions), version=1, statuses=list(statuses), variants=variants)


def finding(status="warning", checks=(), rule_id="cpu.load", rule_version=1) -> Finding:
    return Finding(
        rule_id=rule_id, rule_version=rule_version, category="cpu", lesson_key="load-average",
        status=status, title="T", summary="S",
        reasoning=[Check(id=check_id, description="D", passed=passed) for check_id, passed in checks],
    )


# --- Content model ---------------------------------------------------------------------


def test_prose_cannot_contain_templates() -> None:
    with pytest.raises(ValidationError, match="braces"):
        Understand(meaning=["Load was {observation:load_1.mean}."])


def test_a_hypothesis_says_how_to_confirm_and_rule_it_out() -> None:
    with pytest.raises(ValidationError):
        Hypothesis(statement="S", confirm=[], rule_out=["R"])
    with pytest.raises(ValidationError):
        Hypothesis(statement="S", confirm=["C"], rule_out=[])


def test_a_step_explains_how_to_read_its_output() -> None:
    with pytest.raises(ValidationError):
        Step(id="s", command=VMSTAT, why="W", readings=[])
    assert Step(id="s", command=VMSTAT, why="W", readings=[Reading(if_you_see="X", it_could_mean="Y")])


def test_every_action_says_how_to_verify_it() -> None:
    with pytest.raises(ValidationError, match="verify"):
        advice(verify=[])
    assert advice(verify=[], verify_commands=[VMSTAT])


def test_advice_has_no_command() -> None:
    with pytest.raises(ValidationError, match="advice has no command"):
        advice(example_command="renice --priority 10 -p {pid}")


def test_runtime_changes_need_a_safe_example_and_a_rollback() -> None:
    assert runtime().example_command == "renice --priority 10 -p {pid}"
    with pytest.raises(ValidationError, match="rollback"):
        runtime(rollback=None)
    with pytest.raises(ValidationError, match="example command"):
        runtime(example_command=None)
    with pytest.raises(ValidationError, match="unsafe example command"):
        runtime(example_command="sysctl -w vm.swappiness=10")
    with pytest.raises(ValidationError, match="prerequisites, risks and side effects"):
        runtime(risks=[])


def test_an_action_cannot_be_labelled_as_a_different_kind_of_change() -> None:
    """renice adjusts a running process; it cannot be presented as a configuration change."""
    with pytest.raises(ValidationError, match="renice is a runtime change, not a configuration change"):
        runtime(kind="configuration")


def test_disruptive_actions_are_prose_only() -> None:
    assert disruptive().example_command is None
    with pytest.raises(ValidationError, match="prose only"):
        disruptive(example_command="renice --priority 10 -p {pid}")
    with pytest.raises(ValidationError, match="prerequisites, risks and side effects"):
        disruptive(prerequisites=[])


def test_unknown_findings_are_about_evidence_only() -> None:
    with pytest.raises(ValidationError, match="its own variant"):
        variant(statuses=("unknown", "ok"))
    with pytest.raises(ValidationError, match="no measurements"):
        variant(statuses=("unknown",), understand=Understand(meaning=["M"], measured=["load_1.mean"]))
    with pytest.raises(ValidationError, match="restoring evidence"):
        variant(statuses=("unknown",), resolve=Resolve(summary="S", actions=[runtime()]))
    assert variant(statuses=("unknown",), resolve=Resolve(summary="S", actions=[advice()]))


def test_problem_findings_show_measurements_and_an_action() -> None:
    with pytest.raises(ValidationError, match="must show what was measured"):
        variant(understand=Understand(meaning=["M"]))
    with pytest.raises(ValidationError, match="at least one action"):
        variant(resolve=Resolve(summary="S"))
    with pytest.raises(ValidationError, match="at least one action"):
        variant(resolve=None)


def test_healthy_and_info_findings_get_no_remedy() -> None:
    with pytest.raises(ValidationError, match="needs no remedy"):
        variant(statuses=("ok",), resolve=Resolve(summary="S", actions=[advice()]))
    with pytest.raises(ValidationError, match="only get advice"):
        variant(statuses=("info",), resolve=Resolve(summary="S", actions=[disruptive()]))
    assert variant(statuses=("info",), resolve=Resolve(summary="Usually nothing to fix.", actions=[advice()]))


def test_every_status_needs_a_fallback() -> None:
    with pytest.raises(ValidationError, match=r"no fallback variant for \['ok'\]"):
        guide([variant(), variant("o", statuses=("ok",), checks={"x": "met"})], statuses=("warning", "ok"))


def test_variants_after_a_fallback_are_unreachable() -> None:
    with pytest.raises(ValidationError, match="never be chosen"):
        guide([variant("all"), variant("specific", checks={"x": "met"})])


def test_variants_only_name_statuses_the_rule_reports() -> None:
    with pytest.raises(ValidationError, match="does not report"):
        guide([variant(statuses=("warning", "critical"))])


def test_variant_ids_are_unique() -> None:
    with pytest.raises(ValidationError, match="duplicate variant ids"):
        guide([variant("v", checks={"x": "met"}), variant("v")])


# --- Registry reference checks ------------------------------------------------------------


def test_registry_rejects_unknown_rules() -> None:
    with pytest.raises(ValueError, match="unknown rule"):
        GuideRegistry([guide([variant()], rule_id="cpu.nonexistent")])


@pytest.mark.parametrize(
    ("learn", "message"),
    [
        (Learn(focus=["F"], lessons=["no-such-lesson"]), "unknown lesson"),
        (Learn(focus=["F"], terms=[TermRef(lesson="load-average", term="Nonsense")]), "defines no term"),
        (Learn(focus=["F"], related_findings=["cpu.load"]), "not another rule"),
        (Learn(focus=["F"], related_findings=["cpu.nonexistent"]), "not another rule"),
    ],
)
def test_registry_rejects_broken_learn_references(learn, message) -> None:
    with pytest.raises(ValueError, match=message):
        GuideRegistry([guide([variant(learn=learn)])])


def test_registry_rejects_unknown_commands() -> None:
    step = Step(id="s", command=CommandRef(lesson="load-average", command="rm-everything"), why="W",
                readings=[Reading(if_you_see="X", it_could_mean="Y")])
    with pytest.raises(ValueError, match="has no command"):
        GuideRegistry([guide([variant(investigate=[step])])])
    action = advice(verify=[], verify_commands=[CommandRef(lesson="iowait", command="missing")])
    with pytest.raises(ValueError, match="has no command"):
        GuideRegistry([guide([variant(resolve=Resolve(summary="S", actions=[action]))])])


def test_unknown_findings_only_send_learners_to_evidence_commands() -> None:
    def unknown_with(command: CommandRef) -> FindingGuide:
        step = Step(id="s", command=command, why="W", readings=[Reading(if_you_see="X", it_could_mean="Y")])
        return guide([variant(statuses=("unknown",), investigate=[step])], statuses=("unknown",))

    with pytest.raises(ValueError, match="evidence collection"):
        GuideRegistry([unknown_with(VMSTAT)])
    assert GuideRegistry([unknown_with(CommandRef(lesson="evidence-coverage", command="pgrep-agent"))])


def test_a_rule_version_has_at_most_one_guide() -> None:
    with pytest.raises(ValueError, match="covered twice"):
        GuideRegistry([guide([variant()], rule_versions=(1, 2)), guide([variant()], rule_versions=(2,))])

    registry = GuideRegistry([guide([variant("old")], rule_versions=(1,)), guide([variant("new")], rule_versions=(2,))])
    assert registry.get("cpu.load", 1).variants[0].id == "old"
    assert registry.get("cpu.load", 2).variants[0].id == "new"
    assert registry.get("cpu.load", 3) is None


# --- Selection ------------------------------------------------------------------------------


def test_check_outcomes() -> None:
    reasoning = [Check(id="a", description="D", passed=True), Check(id="b", description="D", passed=False),
                 Check(id="c", description="D", passed=None)]

    assert [check_outcome(reasoning, check_id) for check_id in "abcd"] == ["met", "not_met", "not_evaluated", "absent"]


def test_first_matching_variant_wins() -> None:
    subject = guide([
        variant("cpu", checks={"cpu": "met"}),
        variant("io", checks={"cpu": "not_met", "iowait": "met"}),
        variant("fallback"),
    ])

    assert select_variant(subject, finding(checks=[("cpu", True)])).id == "cpu"
    assert select_variant(subject, finding(checks=[("cpu", False), ("iowait", True)])).id == "io"
    assert select_variant(subject, finding(checks=[("cpu", False), ("iowait", False)])).id == "fallback"
    assert select_variant(subject, finding(checks=[("cpu", None)])).id == "fallback"
    assert select_variant(subject, finding()).id == "fallback"


def test_guidance_never_applies_to_logic_it_was_not_written_for() -> None:
    subject = guide([variant()])

    assert select_variant(subject, finding(rule_version=2)) is None
    assert select_variant(subject, finding(rule_id="cpu.iowait")) is None
    assert select_variant(subject, finding(status="critical")) is None


def test_registry_lookup_by_finding() -> None:
    registry = GuideRegistry([guide([variant()])])

    match = registry.for_finding(finding())
    assert (match.guide.rule_id, match.variant.id) == ("cpu.load", "v")
    assert registry.for_finding(finding(rule_version=2)) is None
    assert registry.for_finding(finding(status="ok")) is None


# --- Wildcard references (rules that name checks per subject) ------------------------------


def test_key_matches_one_whole_segment() -> None:
    assert key_matches("interface.*.errors", "interface.eth0.errors")
    assert key_matches("interface.*.errors", "interface.docker0.errors")
    assert not key_matches("interface.*.errors", "interface.eth0.errors_total")
    assert not key_matches("interface.*.errors", "interface.eth0.sub.errors")
    assert not key_matches("interface.*.errors", "disk.eth0.errors")
    assert key_matches("load_1.mean", "load_1.mean")
    assert not key_matches("load_1.mean", "load_1xmean")


def test_a_wildcard_condition_is_met_when_any_matching_check_has_the_outcome() -> None:
    subject = guide([variant("errors", checks={"interface.*.errors": "not_met"}), variant("fallback")])

    clean_and_faulty = finding(checks=[("interface.eth0.errors", True), ("interface.wlan0.errors", False)])
    all_clean = finding(checks=[("interface.eth0.errors", True), ("interface.wlan0.errors", True)])
    not_judged = finding(checks=[("interface.eth0.errors", None)])

    assert select_variant(subject, clean_and_faulty).id == "errors"
    assert select_variant(subject, all_clean).id == "fallback"
    assert select_variant(subject, not_judged).id == "fallback"
    assert select_variant(subject, finding()).id == "fallback"


def test_a_wildcard_can_require_that_no_subject_matches() -> None:
    subject = guide([variant("none", checks={"interface.*.errors": "absent"}), variant("fallback")])

    assert select_variant(subject, finding()).id == "none"
    assert select_variant(subject, finding(checks=[("interface.eth0.errors", True)])).id == "fallback"


@pytest.mark.parametrize("reference", ["interface.eth*.errors", "interface.*.*", "*.eth0.errors", "interface.**.errors"])
def test_malformed_wildcards_are_rejected(reference) -> None:
    with pytest.raises(ValidationError):
        Condition(statuses=["warning"], checks={reference: "met"})
    with pytest.raises(ValidationError):
        Understand(meaning=["M"], measured=[reference])


def test_matched_subjects_name_the_first_subject_with_the_required_outcome() -> None:
    reasoning = [
        Check(id="interface.eth0.errors", description="D", passed=True),
        Check(id="interface.wlan0.errors", description="D", passed=False),
        Check(id="interface.wlan1.errors", description="D", passed=False),
    ]

    assert matched_subjects(Condition(statuses=["warning"], checks={"interface.*.errors": "not_met"}), reasoning) == {"interface": "wlan0"}
    assert matched_subjects(Condition(statuses=["warning"], checks={"interface.*.errors": "met"}), reasoning) == {"interface": "eth0"}
    assert matched_subjects(Condition(statuses=["warning"], checks={"interface.*.errors": "absent"}), reasoning) == {}
    assert matched_subjects(Condition(statuses=["warning"]), reasoning) == {}
    assert matched_subjects(Condition(statuses=["warning"], checks={"load_1.high": "met"}), reasoning) == {}
