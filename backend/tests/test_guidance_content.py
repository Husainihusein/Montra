"""The real guidance content against the real rules and lessons.

Scenarios run each guided rule on generated evidence, so every check id a guide selects on and
every observation key it shows must be something the rule actually emits; a rule change that
renames them fails here instead of silently changing which guidance a learner sees.
"""

import re

import pytest

from app.guidance.registry import GUIDES
from app.guidance.schemas import ContentModel, FindingGuide
from app.guidance.resolve import measured_observation
from app.guidance.selection import key_matches, matched_subjects
from app.investigations.evidence import InterfaceSample
from app.investigations.rules import ALL_RULES
from app.investigations.rules.common import RuleSpec
from app.investigations.schemas import Finding
from app.learning.registry import LESSONS
from app.thresholds import INVESTIGATION_LIMITS
from investigation_factories import make_evidence, make_sample, make_samples

RULES = {rule.rule_id: rule for rule in ALL_RULES}


def every_other_sample(count: int):
    """Samples 12 s apart instead of 6: no gaps, but the agent's interval has drifted."""
    return [make_sample(index * 2) for index in range(count)]


def spikes(peak: float, base: float, every: int = 20):
    return lambda index: peak if index % every == 0 else base


def filling(usage: float):
    """An hour of samples on a 100 GB filesystem at `usage`%, growing by about 0.6 GB/h."""
    return make_evidence(make_samples(
        600,
        disk_usage_percent=usage,
        disk_used_gb=lambda index: usage + index * 0.001,
        disk_free_gb=lambda index: 100 - usage - index * 0.001,
    ), minutes=60)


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
    "memory.pressure": [
        ("pressure with swapping", make_evidence(make_samples(
            150, memory_usage_percent=95.0, memory_available_gb=0.8, swap_in_mb_s=0.5,
        )), "critical", "pressure-with-swapping"),
        ("high usage with swapping", make_evidence(make_samples(150, memory_usage_percent=85.0, swap_in_mb_s=0.5)), "warning", "high-usage-swapping"),
        ("high usage, swap activity missing", make_evidence(make_samples(150, memory_usage_percent=85.0, swap_in_mb_s=None)), "warning", "high-usage-swap-unknown"),
        ("nearly exhausted, swap activity missing", make_evidence(make_samples(150, memory_usage_percent=95.0, swap_in_mb_s=None)), "warning", "high-usage-swap-unknown"),
        ("high usage, no swapping", make_evidence(make_samples(150, memory_usage_percent=85.0)), "warning", "high-usage"),
        ("nearly exhausted, no swapping", make_evidence(make_samples(150, memory_usage_percent=95.0, memory_available_gb=0.8)), "warning", "high-usage"),
        ("memory available but swapping", make_evidence(make_samples(150, swap_in_mb_s=0.5)), "ok", "available-but-swapping"),
        ("memory available", make_evidence(make_samples(150)), "ok", "memory-available"),
        ("too few samples", TOO_FEW, "unknown", "not-enough-data"),
    ],
    "memory.swap": [
        ("heavy swapping", make_evidence(make_samples(150, swap_used_gb=1.5, swap_in_mb_s=2.0, swap_out_mb_s=2.0)), "critical", "heavy-swapping"),
        ("ongoing swap-in", make_evidence(make_samples(150, swap_used_gb=1.0, swap_in_mb_s=0.3)), "warning", "ongoing-swap-in"),
        ("no swap configured", make_evidence(make_samples(150, swap_total_gb=0.0, swap_used_gb=0.0)), "info", "no-swap-configured"),
        ("idle pages in swap", make_evidence(make_samples(150, swap_used_gb=0.5, swap_usage_percent=25.0)), "info", "idle-pages-in-swap"),
        ("swap unused", make_evidence(make_samples(150)), "ok", "swap-unused"),
        ("swap activity missing", make_evidence(make_samples(150, swap_in_mb_s=None)), "unknown", "activity-missing"),
        ("swap usage missing", make_evidence(make_samples(150, swap_used_gb=None)), "unknown", "usage-missing"),
        ("older agent", OLD_AGENT, "unknown", "not-enough-data"),
    ],
    "disk.space": [
        ("almost full and growing", filling(95.0), "critical", "almost-full"),
        ("filling up", filling(85.0), "warning", "filling-up"),
        ("enough space", filling(40.0), "ok", "space-sufficient"),
        ("too few samples", TOO_FEW, "unknown", "not-enough-data"),
    ],
    "disk.inodes": [
        ("almost out of inodes", make_evidence(make_samples(150, disk_inodes_used=950_000, disk_inodes_usage_percent=95.0)), "critical", "running-out-of-inodes"),
        ("running out of inodes", make_evidence(make_samples(150, disk_inodes_used=850_000, disk_inodes_usage_percent=85.0)), "warning", "running-out-of-inodes"),
        ("enough inodes", make_evidence(make_samples(150)), "ok", "inodes-sufficient"),
        ("filesystem without inode counts", make_evidence(make_samples(
            150, disk_inodes_total=None, disk_inodes_used=None, disk_inodes_usage_percent=None,
        )), "unknown", "not-enough-data"),
        ("older agent", OLD_AGENT, "unknown", "not-enough-data"),
    ],
    "disk.io_activity": [
        ("large transfers", make_evidence(make_samples(150, disk_read_mb_s=60.0)), "info", "large-transfers"),
        ("many small operations", make_evidence(make_samples(150, disk_read_iops=400.0)), "info", "many-operations"),
        ("both heavy", make_evidence(make_samples(150, disk_read_mb_s=60.0, disk_read_iops=400.0)), "info", "heavy-io"),
        ("light", make_evidence(make_samples(150)), "ok", "light-io"),
        ("no block device found", make_evidence(make_samples(
            150, disk_device=None, disk_read_mb_s=None, disk_write_mb_s=None, disk_read_iops=None, disk_write_iops=None,
        )), "unknown", "not-enough-data"),
    ],
    "disk.iowait_correlation": [
        ("disk moves with iowait", make_evidence(make_samples(
            150, cpu_iowait_percent=lambda i: 30.0 if i % 2 else 5.0, disk_read_iops=lambda i: 200.0 if i % 2 else 5.0,
        )), "warning", "moves-together"),
        ("disk busy throughout", make_evidence(make_samples(150, cpu_iowait_percent=15.0, disk_read_iops=400.0)), "warning", "likely-bottleneck"),
        ("root disk quiet", make_evidence(make_samples(150, cpu_iowait_percent=15.0)), "info", "root-disk-quiet"),
        ("iowait low", make_evidence(make_samples(150)), "ok", "iowait-low"),
        ("iowait raised, no disk I/O", make_evidence(make_samples(
            150, cpu_iowait_percent=15.0, disk_read_iops=None, disk_write_iops=None, disk_read_mb_s=None, disk_write_mb_s=None,
        )), "unknown", "too-few-pairs"),
        ("older agent", OLD_AGENT, "unknown", "not-enough-data"),
    ],
    "network.errors_drops": [
        ("errors in half the intervals", make_evidence(make_samples(
            150, interfaces=lambda i: (InterfaceSample("eth0", 2 if i % 2 else 0, 0, 0, 0),),
        )), "critical", "frequent-errors"),
        ("frequent errors on a bridge only", make_evidence(make_samples(
            150, interfaces=lambda i: (InterfaceSample("eth0", 0, 0, 0, 0), InterfaceSample("docker0", 0, 1 if i % 3 == 0 else 0, 0, 0)),
        )), "critical", "frequent-errors"),
        ("errors in one interval", make_evidence(make_samples(
            150, interfaces=lambda i: (InterfaceSample("eth0", 3 if i == 40 else 0, 0, 0, 0),),
        )), "warning", "errors-seen"),
        ("frequent drops on one interface, one error on another", make_evidence(make_samples(
            150, interfaces=lambda i: (InterfaceSample("eth0", 0, 0, 5 if i % 2 else 0, 0), InterfaceSample("wlan0", 1 if i == 7 else 0, 0, 0, 0)),
        )), "warning", "errors-seen"),
        ("frequent drops on one interface, one error on two others", make_evidence(make_samples(
            150, interfaces=lambda i: (
                InterfaceSample("eth0", 0, 0, 5 if i % 2 else 0, 0),
                InterfaceSample("wlan0", 1 if i == 7 else 0, 0, 0, 0),
                InterfaceSample("wlan1", 0, 1 if i == 9 else 0, 0, 0),
            ),
        )), "warning", "errors-seen"),
        ("one error on one interface, frequent drops on another", make_evidence(make_samples(
            150, interfaces=lambda i: (InterfaceSample("eth0", 1 if i == 3 else 0, 0, 0, 0), InterfaceSample("wlan0", 0, 0, 2 if i % 2 else 0, 0)),
        )), "warning", "errors-seen"),
        ("frequent errors on a bridge, frequent drops on eth0", make_evidence(make_samples(
            150, interfaces=lambda i: (InterfaceSample("eth0", 0, 0, 3 if i % 2 else 0, 0), InterfaceSample("docker0", 1 if i % 2 else 0, 0, 0, 0)),
        )), "critical", "frequent-errors"),
        ("occasional drops after a clean interface in name order", make_evidence(make_samples(
            150, interfaces=lambda i: (InterfaceSample("bond0", 0, 0, 0, 0), InterfaceSample("eth0", 0, 0, 1 if i == 5 else 0, 0)),
        )), "info", "occasional-drops"),
        ("drops in half the intervals", make_evidence(make_samples(
            150, interfaces=lambda i: (InterfaceSample("eth0", 0, 0, 0, 4 if i % 2 else 0),),
        )), "warning", "frequent-drops"),
        ("frequent drops while another interface has no interval", make_evidence(make_samples(
            150, interfaces=lambda i: (InterfaceSample("eth0", 0, 0, 4 if i % 2 else 0, 0), InterfaceSample("tun0", None, None, None, None)),
        )), "warning", "frequent-drops"),
        ("drops in a few intervals", make_evidence(make_samples(
            150, interfaces=lambda i: (InterfaceSample("eth0", 0, 0, 1 if i in (10, 90) else 0, 0),),
        )), "info", "occasional-drops"),
        ("clean counters", make_evidence(make_samples(150)), "ok", "clean-interfaces"),
        ("clean counters on several interfaces", make_evidence(make_samples(
            150, interfaces=(InterfaceSample("eth0", 0, 0, 0, 0), InterfaceSample("wg0", 0, 0, 0, 0)),
        )), "ok", "clean-interfaces"),
        ("only loopback or container links", make_evidence(make_samples(150, interfaces=())), "unknown", "no-interface-measured"),
        ("no complete interval yet", make_evidence(make_samples(
            150, interfaces=(InterfaceSample("eth0", None, None, None, None),),
        )), "unknown", "no-interface-measured"),
        ("older agent", OLD_AGENT, "unknown", "not-enough-data"),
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
    for key in match.variant.understand.measured:
        assert any(key_matches(key, name) for name in observed), key


@pytest.mark.parametrize("rule_id", sorted(SCENARIOS))
def test_every_variant_is_exercised(rule_id) -> None:
    exercised = {variant for _, _, _, variant in SCENARIOS[rule_id]}

    assert exercised == {variant.id for variant in guide_for(rule_id).variants}


@pytest.mark.parametrize("rule_id", sorted(SCENARIOS))
def test_selection_uses_only_checks_the_rule_emits(rule_id) -> None:
    emitted = {check.id for _, finding, _, _ in scenario_findings(rule_id) for check in finding.reasoning}
    referenced = {check_id for variant in guide_for(rule_id).variants for check_id in variant.when.checks}

    for check_id in referenced:
        assert any(key_matches(check_id, emitted_id) for emitted_id in emitted), check_id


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


def test_capacity_and_performance_guidance_stay_apart() -> None:
    """Space and inode guidance never sends a learner to I/O measurements, and the reverse."""
    # lsblk identifies devices and is used by both, so it belongs to neither list.
    capacity_commands = {"df-space", "du-largest", "lsof-deleted", "df-inodes", "du-inodes"}
    performance_commands = {"iostat-device", "iostat-all-devices", "diskstats-raw", "pidstat-io", "psi-io", "vmstat-iowait"}
    for rule_id, other in (
        ("disk.space", performance_commands),
        ("disk.inodes", performance_commands),
        ("disk.io_activity", capacity_commands),
        ("disk.iowait_correlation", capacity_commands),
    ):
        for variant in guide_for(rule_id).variants:
            commands = [step.command for step in variant.investigate]
            commands += [ref for action in (variant.resolve.actions if variant.resolve else []) for ref in action.verify_commands]
            assert not [ref for ref in commands if ref.command in other], f"{rule_id}/{variant.id}"


def test_swap_in_use_is_never_presented_as_swapping() -> None:
    """Variants about allocated or idle swap get no remedy beyond advice and say swap-in is what matters."""
    for variant_id in ("no-swap-configured", "idle-pages-in-swap", "swap-unused"):
        variant = next(item for item in guide_for("memory.swap").variants if item.id == variant_id)
        assert all(action.kind == "advice" for action in (variant.resolve.actions if variant.resolve else []))
    idle = next(item for item in guide_for("memory.swap").variants if item.id == "idle-pages-in-swap")
    assert "swap-in" in " ".join(texts(idle)).lower()


def test_memory_guidance_qualifies_page_cache_and_swap_costs() -> None:
    """Available memory includes much, not all, reclaimable cache; swap activity, not only
    swap-in, can stall programs; the OOM count is not a record of when or what was killed."""
    text = " ".join(text for rule_id in ("memory.pressure", "memory.swap") for text in texts(guide_for(rule_id)))

    for claim in ("never counts as used", "only reading them back", "the part that hurts", "What hurts", "cost nothing"):
        assert claim not in text, claim
    assert "Not all cache counts as available" in text
    assert "Swap-out and the reclaim around it" in text
    assert "no times or process names" in text


def test_container_overlay_text_is_qualified() -> None:
    text = " ".join(texts(guide_for("disk.space")))

    assert "storage driver" in text and "size quota" in text


def network_text(variant_ids) -> str:
    guide = guide_for("network.errors_drops")
    return " ".join(text for variant in guide.variants if variant.id in variant_ids for text in texts(variant))


def test_network_guidance_never_claims_montra_measures_traffic_or_the_path() -> None:
    text = network_text({variant.id for variant in guide_for("network.errors_drops").variants})
    for claim in ["Montra measured latency", "Montra measures latency", "Montra measured throughput", "bandwidth was", "link was congested"]:
        assert claim not in text
    # Where traffic or the path could be assumed, the guidance says what is not measured.
    assert "do not measure traffic volume, link speed or latency" in network_text({"frequent-drops", "clean-interfaces"})
    assert "clean counters do not mean the network works end to end" in network_text({"frequent-errors", "clean-interfaces"})


def test_network_guidance_separates_errors_drops_directions_and_interfaces() -> None:
    problems = network_text({"frequent-errors", "errors-seen", "frequent-drops"})
    assert "adds receive and transmit together" in problems
    assert "depends on the kernel and the driver" in network_text({"frequent-errors"})
    assert "most severe one" in problems
    assert "loopback" in network_text({"clean-interfaces"}) and "at most 16" in network_text({"clean-interfaces"})
    assert "Cables, connectors and duplex only apply to physical cards" in network_text({"frequent-errors", "errors-seen"})


def test_physical_fixes_are_prose_only_and_tuning_is_advice() -> None:
    for variant in guide_for("network.errors_drops").variants:
        for action in variant.resolve.actions if variant.resolve else []:
            assert action.example_command is None
            if action.id in {"replace-cable-or-port", "fix-negotiation"}:
                assert action.kind == "disruptive"
            if action.id == "plan-buffer-tuning":
                assert action.kind == "advice"


def test_smb_is_never_listed_as_a_source_of_iowait_alongside_nfs() -> None:
    for rule_id in GUIDES.rule_ids():
        for variant in guide_for(rule_id).variants:
            for text in texts(variant):
                if "SMB" in text and "iowait" in text:
                    assert "not established" in text or "may not" in text, f"{rule_id}/{variant.id}: {text}"


def displayed_interfaces(finding: Finding) -> set[str]:
    variant = GUIDES.for_finding(finding).variant
    subjects = matched_subjects(variant.when, finding.reasoning)
    shown = [measured_observation(finding.observations, key, subjects) for key in variant.understand.measured]
    return {observation.key.split(".")[1] for observation in shown if observation is not None}


def observed(finding: Finding, interface: str, name: str):
    return next(o.value for o in finding.observations if o.key == f"interface.{interface}.{name}")


@pytest.mark.parametrize("name", [scenario[0] for scenario in SCENARIOS["network.errors_drops"] if scenario[2] != "unknown"])
def test_network_measured_values_come_from_an_interface_behind_the_variant(name) -> None:
    """Never show an interface that played no part in choosing the guidance."""
    _, finding, _, variant = next(item for item in scenario_findings("network.errors_drops") if item[0] == name)
    shown = displayed_interfaces(finding)

    assert len(shown) == 1, shown
    interface = shown.pop()
    errors, drops = observed(finding, interface, "errors_total"), observed(finding, interface, "drops_total")
    if variant in {"frequent-errors", "errors-seen"}:
        assert errors > 0
    if variant == "frequent-errors":
        assert observed(finding, interface, "error_interval_share") >= INVESTIGATION_LIMITS.network_frequent_fraction
    if variant in {"frequent-drops", "occasional-drops"}:
        assert errors == 0 and drops > 0
    if variant == "frequent-drops":
        assert observed(finding, interface, "drop_interval_share") >= INVESTIGATION_LIMITS.network_frequent_fraction
    if variant == "clean-interfaces":
        assert errors == 0 and drops == 0


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("frequent drops on one interface, one error on another", "wlan0"),
        ("frequent drops on one interface, one error on two others", "wlan0"),
        ("one error on one interface, frequent drops on another", "eth0"),
        ("frequent errors on a bridge, frequent drops on eth0", "docker0"),
        ("frequent drops while another interface has no interval", "eth0"),
        ("occasional drops after a clean interface in name order", "eth0"),
    ],
)
def test_mixed_interfaces_show_the_interface_that_matched(name, expected) -> None:
    _, finding, _, _ = next(item for item in scenario_findings("network.errors_drops") if item[0] == name)

    assert displayed_interfaces(finding) == {expected}


def test_errors_and_drops_are_not_presented_as_exact_definitions() -> None:
    text = network_text({variant.id for variant in guide_for("network.errors_drops").variants})
    for absolute in ["intact", "drops are packets that were fine", "errors are packets that arrived damaged"]:
        assert absolute not in text.lower()
    for variant_id in ["frequent-errors", "frequent-drops"]:
        assert "kernel and" in network_text({variant_id}) and "driver" in network_text({variant_id})


def test_network_commands_are_described_for_what_they_cover() -> None:
    steps = {step.id: step for variant in guide_for("network.errors_drops").variants for step in variant.investigate}
    assert "kernel's network statistics, such as IP, TCP and UDP counters" in steps["protocol-counters"].why
    assert "when it provides them" in steps["driver-counters"].why
    assert any("no stats available" in reading.if_you_see for reading in steps["driver-counters"].readings)
    assert "TCP only: UDP traffic does not appear" in steps["connections"].why


def test_errors_seen_says_when_the_title_names_another_interface() -> None:
    text = network_text({"errors-seen"})
    assert "If the title names a different interface, that one had frequent drops instead" in text
    assert "an interface that had errors" in text


def test_smb_correction_is_a_new_revision_of_the_iowait_correlation_guide() -> None:
    assert guide_for("disk.iowait_correlation").version == 2
