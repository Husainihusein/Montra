"""Lesson content: structure, versioning and links to the investigation rules."""

import re

import pytest

from app.investigations.rules import ALL_RULES
from app.learning.registry import LESSONS, LessonRegistry
from app.learning.schemas import PLACEHOLDER_EXAMPLES, Lesson

RULE_LESSON_KEYS = {rule.lesson_key for rule in ALL_RULES}
ALL_LESSONS = LESSONS.ordered()
ALL_COMMANDS = [(lesson.key, command) for lesson in ALL_LESSONS for command in lesson.commands]


def lesson(key: str = "test", version: int = 1, **overrides) -> Lesson:
    values = dict(
        key=key, version=version, title="T", category="cpu", summary="S", visuals=[],
        concept=["c"], why_it_matters=["w"], how_montra_measures=["h"],
    )
    return Lesson(**{**values, **overrides})


# --- Registry ------------------------------------------------------------------------


def test_lessons_are_in_learning_order() -> None:
    categories = [lesson.category for lesson in ALL_LESSONS]

    assert categories[:2] == ["basics", "evidence"]
    assert categories == sorted(categories, key=["basics", "evidence", "cpu", "memory", "disk", "network"].index)


def test_latest_version_is_served_and_older_versions_stay_retrievable() -> None:
    registry = LessonRegistry([lesson("a", 1, title="Old"), lesson("a", 2, title="New")])

    assert registry.get("a").title == "New"
    assert registry.get("a", 1).title == "Old"
    assert registry.get("a", 3) is None
    assert registry.get("missing") is None
    assert [item.version for item in registry.ordered()] == [2]


@pytest.mark.parametrize(
    ("lessons", "message"),
    [
        ([lesson("a"), lesson("a")], "defined twice"),
        ([lesson("a", 1), lesson("a", 3)], "without gaps"),
        ([lesson("a", 2)], "without gaps"),
        ([lesson("a", related=["nope"])], "unknown lessons"),
    ],
)
def test_registry_rejects_inconsistent_content(lessons, message) -> None:
    with pytest.raises(ValueError, match=message):
        LessonRegistry(lessons)


def test_lesson_content_cannot_contain_an_unsafe_command() -> None:
    from app.learning.schemas import Command

    with pytest.raises(ValueError, match="unsafe command"):
        Command(id="x", template="rm -rf /", purpose="p", example_output="o",
                output_fields=[{"field": "f", "meaning": "m"}], look_for=["l"], healthy_looks_like="h")


def test_every_rule_has_a_lesson() -> None:
    missing = sorted(key for key in RULE_LESSON_KEYS if LESSONS.get(key) is None)

    assert missing == []


def test_all_fourteen_lessons_exist() -> None:
    assert LESSONS.keys() == [
        "reading-findings", "evidence-coverage",
        "cpu-utilisation", "load-average", "iowait", "cpu-time-split", "cpu-steal",
        "linux-memory", "swap",
        "disk-space", "inodes", "disk-io", "iowait-and-disk",
        "network-errors",
    ]


# --- Every lesson ----------------------------------------------------------------------


@pytest.mark.parametrize("item", ALL_LESSONS, ids=lambda item: item.key)
def test_rule_lessons_explain_each_status(item) -> None:
    if item.key in RULE_LESSON_KEYS:
        assert item.status_guidance, f"{item.key} is used by a rule but explains no statuses"
        assert item.commands, f"{item.key} is used by a rule but offers no commands"


@pytest.mark.parametrize("item", ALL_LESSONS, ids=lambda item: item.key)
def test_text_has_balanced_code_markup(item) -> None:
    texts = [*item.concept, *item.why_it_matters, *item.how_montra_measures, *item.status_guidance.values()]
    for text in texts:
        assert text.count("`") % 2 == 0, text
        assert "<" not in text, "lesson text is plain prose, not HTML"


@pytest.mark.parametrize(("key", "command"), ALL_COMMANDS, ids=lambda value: getattr(value, "id", value))
def test_commands_are_complete(key, command) -> None:
    assert command.example_output.strip()
    assert all(field.meaning for field in command.output_fields)
    # A command filled in with the example subjects must still be safe.
    filled = command.template
    for kind in command.placeholders:
        filled = filled.replace("{" + kind + "}", PLACEHOLDER_EXAMPLES[kind])
    from app.learning.safety import command_problems

    assert command_problems(filled) == []


def test_command_ids_are_unique_across_lessons() -> None:
    ids = [command.id for _, command in ALL_COMMANDS]

    assert len(ids) == len(set(ids))


MAC = re.compile(r"(?i)\b(?:[0-9a-f]{2}:){5}[0-9a-f]{2}\b")
DOCUMENTATION_MACS = re.compile(r"(?i)^(00:00:5e:00:53:[0-9a-f]{2}|00:00:00:00:00:00|ff:ff:ff:ff:ff:ff)$")
IPV4 = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")


@pytest.mark.parametrize(("key", "command"), ALL_COMMANDS, ids=lambda value: getattr(value, "id", value))
def test_example_outputs_are_anonymised(key, command) -> None:
    """Examples are written by hand; they must not leak real hardware or network addresses."""
    for mac in MAC.findall(command.example_output):
        assert DOCUMENTATION_MACS.match(mac), f"{command.id}: use a documentation MAC (00:00:5e:00:53:xx), not {mac}"
    for address in IPV4.findall(command.example_output):
        assert address.startswith(("192.0.2.", "198.51.100.", "203.0.113.", "127.")), f"{command.id}: {address}"


# --- Lessons must describe the implemented rules -------------------------------------
# Each lesson quotes the numbers its rule uses. If a limit changes, these tests fail so the
# lesson is updated together with the rule (and given a new version once lessons are in use).

from app.thresholds import INVESTIGATION_LIMITS as L  # noqa: E402
from app.thresholds import THRESHOLDS as T  # noqa: E402


def lesson_text(key: str) -> str:
    item = LESSONS.get(key)
    return " ".join([*item.concept, *item.why_it_matters, *item.how_montra_measures, *item.status_guidance.values()])


QUOTED_LIMITS = [
    # (lesson, implemented value, how the lesson writes it)
    ("evidence-coverage", L.expected_interval_seconds, "6 seconds"),
    ("evidence-coverage", L.gap_factor * L.expected_interval_seconds, "18 seconds"),
    ("evidence-coverage", L.min_samples, "at least 10 values"),
    ("evidence-coverage", L.min_coverage, "at least 50% of the expected samples"),
    ("reading-findings", L.sustained_fraction, "at least 80% of the window"),
    ("cpu-utilisation", (T.cpu.warning, T.cpu.critical), "75% for a warning and 90% for critical"),
    ("cpu-utilisation", L.sustained_fraction, "at least 80% of samples"),
    ("load-average", (L.load_per_core.warning, L.load_per_core.critical), "at or above 1 per CPU"),
    ("load-average", L.load_per_core.critical, "at or above 2 per CPU"),
    ("iowait", (L.iowait_percent.warning, L.iowait_percent.critical), "10% or more is a warning and 25% or more is critical"),
    ("cpu-time-split", (T.cpu.warning, L.kernel_heavy_share), "75%"),
    ("cpu-time-split", L.kernel_heavy_share, "at least half of user plus system time"),
    ("cpu-steal", (L.steal_percent.warning, L.steal_percent.critical), "5% or more is a warning, and 10% or more is critical"),
    ("linux-memory", (T.memory.warning, T.memory.critical), "at or above 80%"),
    ("linux-memory", T.memory.critical, "sustained at or above 90%"),
    ("linux-memory", (L.swap_active_mb_s, L.swap_active_fraction), "at or above 0.1 MB/s in at least a quarter of samples"),
    ("swap", L.swap_in_critical_mb_s, "1 MB/s or more is critical"),
    ("swap", (L.swap_active_mb_s, L.swap_active_fraction), "at or above 0.1 MB/s in at least a quarter"),
    ("disk-space", (T.disk.warning, T.disk.critical), "80% is a warning and 90% is critical"),
    ("disk-space", L.disk_growth_min_window_minutes, "30 minutes or more"),
    ("inodes", (L.inodes_percent.warning, L.inodes_percent.critical), "80% of inodes used is a warning and 90% is critical"),
    ("disk-io", (L.disk_notable_mb_s, L.disk_notable_iops), "50 MB/s or more, or 300 IOPS or more"),
    ("iowait-and-disk", L.iowait_percent.warning, "reached 10%"),
    ("iowait-and-disk", L.min_paired_samples, "at least 10 pairs"),
    ("iowait-and-disk", (L.disk_notable_iops, L.disk_notable_mb_s), "300 IOPS or 50 MB/s"),
    ("iowait-and-disk", L.correlation_strong, "0.5 or more"),
    ("network-errors", L.network_frequent_fraction, "at least 25% of intervals"),
]
EXPECTED_VALUES = {
    "6 seconds": 6.0, "18 seconds": 18.0, "at least 10 values": 10, "at least 50% of the expected samples": 0.5,
    "at least 80% of the window": 0.8, "75% for a warning and 90% for critical": (75, 90),
    "at least 80% of samples": 0.8, "at or above 1 per CPU": (1, 2), "at or above 2 per CPU": 2,
    "10% or more is a warning and 25% or more is critical": (10, 25), "75%": (75, 0.5),
    "at least half of user plus system time": 0.5, "5% or more is a warning, and 10% or more is critical": (5, 10),
    "at or above 80%": (80, 90), "sustained at or above 90%": 90,
    "at or above 0.1 MB/s in at least a quarter of samples": (0.1, 0.25), "1 MB/s or more is critical": 1.0,
    "at or above 0.1 MB/s in at least a quarter": (0.1, 0.25), "80% is a warning and 90% is critical": (80, 90),
    "30 minutes or more": 30, "80% of inodes used is a warning and 90% is critical": (80, 90),
    "50 MB/s or more, or 300 IOPS or more": (50, 300), "reached 10%": 10, "at least 10 pairs": 10,
    "300 IOPS or 50 MB/s": (300, 50), "0.5 or more": 0.5, "at least 25% of intervals": 0.25,
}


@pytest.mark.parametrize(("key", "implemented", "phrase"), QUOTED_LIMITS, ids=lambda v: v if isinstance(v, str) else None)
def test_lessons_quote_the_implemented_limits(key, implemented, phrase) -> None:
    assert phrase in lesson_text(key), f"{key} no longer says {phrase!r}"
    assert implemented == pytest.approx(EXPECTED_VALUES[phrase]), f"{key}: the rule now uses {implemented}; update the lesson"


def test_coverage_lesson_says_the_interval_is_configured_stored_and_never_inferred() -> None:
    text = lesson_text("evidence-coverage")
    assert "stored in every investigation's evidence summary" in text
    assert "never inferred from the spacing" in text


def test_load_lesson_separates_runnable_from_blocked_tasks() -> None:
    item = LESSONS.get("load-average")
    text = lesson_text("load-average")
    assert "cannot tell which" in text
    assert "not competing for CPU time" in text
    assert {"vmstat-run-queue", "ps-d-state"} <= {command.id for command in item.commands}
    # Load above 1 per CPU is never described as CPU contention by itself.
    assert "Above the CPU count means CPU contention" not in str(item.model_dump())


def test_memory_lesson_explains_oom_scoring() -> None:
    text = lesson_text("linux-memory")
    assert "highest OOM score" in text and "oom_score_adj" in text
    assert "but not necessarily" in text
    assert "often the largest one" not in text


def test_swappiness_default_is_not_stated_as_universal() -> None:
    dumped = str(LESSONS.get("swap").model_dump())
    assert "A common default is 60, but the actual default depends on the distribution" in dumped
    assert "(default 60)" not in dumped and "usually 60" not in dumped


def test_disk_lesson_describes_the_implemented_growth_projection() -> None:
    text = lesson_text("disk-space")
    assert "growth rate in GB per hour" in text
    assert "free space divided by the growth rate" in text
    assert "straight-line projection" in text


def test_load_per_cpu_is_described_as_a_comparison_not_utilisation() -> None:
    item = LESSONS.get("load-average")
    dumped = str(item.model_dump())
    assert "is a comparison, not a measurement of CPU utilisation" in lesson_text("load-average")
    assert "does not mean the CPUs were fully used" in lesson_text("load-average")
    for implied_contention in ("full use on", "every task gets less time", "Every task gets less time"):
        assert implied_contention not in dumped
    assert item.status_guidance["ok"].startswith("Load stayed below") and "does not prove nothing waited" in item.status_guidance["ok"]


def test_expected_sample_count_in_lessons_is_what_the_evidence_computes() -> None:
    from datetime import timedelta

    from investigation_factories import make_evidence

    evidence = make_evidence([], minutes=15)
    assert evidence.window_end - evidence.window_start == timedelta(minutes=15)
    assert evidence.expected_samples == 150
    assert "about 150 samples (900 ÷ 6)" in lesson_text("evidence-coverage")
    assert "not a guaranteed count" in lesson_text("evidence-coverage")
    assert "holds about 150" not in lesson_text("reading-findings")


def test_swap_unknown_lists_exactly_the_rule_conditions() -> None:
    """memory.swap v2 is unknown when swap size data is insufficient; when swap is configured but
    swap-in data is insufficient; or when swap-in is low and swap usage data is insufficient.
    Swap-out never makes it unknown."""
    from app.investigations.rules import ALL_RULES

    assert {rule.rule_id: rule.version for rule in ALL_RULES}["memory.swap"] == 2
    guidance = LESSONS.get("swap").status_guidance["unknown"]
    assert "swap size data was missing or too sparse" in guidance
    assert "swap is configured but swap-in data was missing or too sparse" in guidance
    assert "swap-in was low but swap usage data was missing or too sparse" in guidance
    assert "a missing value is never treated as zero" in lesson_text("swap")
    assert "judged even when swap usage is missing" in lesson_text("swap")


def test_no_lesson_states_a_bare_above_for_the_swap_activity_threshold() -> None:
    for key in ("swap", "linux-memory"):
        assert "above 0.1 MB/s" not in lesson_text(key).replace("at or above 0.1 MB/s", "")


def test_reading_findings_describes_the_engine_overall_status_rule() -> None:
    """Engine 1.2.0: critical > warning > info > unknown > ok, evidence excluded."""
    from app.investigations import engine

    assert engine.OVERALL_PRIORITY == ("critical", "warning", "info", "unknown", "ok")
    text = lesson_text("reading-findings")
    assert "Otherwise it is unknown if any health check could not be evaluated" in text
    assert "It is ok only when every health finding is ok" in text
    assert "the evidence coverage finding describes the data rather than the host" in text.lower()
    assert "worst status among the health findings" not in text


def test_reading_findings_describes_check_outcomes_as_conditions() -> None:
    """The UI shows check outcomes as Yes / No / Not evaluated (was the condition met?), because
    a met condition such as "swap-in >= 1 MB/s" is not good news. The lesson must say the same."""
    text = lesson_text("reading-findings")
    assert "shown as Yes (the condition was met), No (it was not) or Not evaluated" in text
    assert "Yes does not mean good" in text
    assert "passed" not in text.lower()


def test_linux_memory_v2_adds_commands_and_corrects_page_cache() -> None:
    """Version 2 adds OOM and cgroup commands and qualifies how available memory treats cache;
    everything else version 1 says is unchanged, and version 1 itself stays as it was."""
    first, second = LESSONS.get("linux-memory", 1), LESSONS.get("linux-memory", 2)
    changed = {"version", "commands", "how_montra_measures", "status_guidance"}

    assert second.model_dump(exclude=changed) == first.model_dump(exclude=changed)
    assert second.commands[: len(first.commands)] == first.commands
    assert [command.id for command in second.commands[len(first.commands):]] == [
        "oom-kill-count", "cgroup-membership", "cgroup-memory-limit", "cgroup-memory-events", "cgroup-memory-stat",
    ]
    assert second.how_montra_measures[1:] == first.how_montra_measures[1:]
    assert {key: text for key, text in second.status_guidance.items() if key != "ok"} == {
        key: text for key, text in first.status_guidance.items() if key != "ok"
    }
    assert "never counts as used" in first.how_montra_measures[0]


def test_linux_memory_v2_does_not_claim_all_cache_is_excluded() -> None:
    text = " ".join([*LESSONS.get("linux-memory", 2).how_montra_measures, *LESSONS.get("linux-memory", 2).status_guidance.values()])

    assert "never counts as used" not in text and "does not count reclaimable cache as used" not in text
    assert "MemAvailable" in text and "tmpfs" in text


def command(key: str, command_id: str, version: int | None = None):
    return next(item for item in LESSONS.get(key, version).commands if item.id == command_id)


def command_text(item) -> str:
    return " ".join([
        item.purpose, item.healthy_looks_like, *item.look_for,
        *(field.meaning for field in item.output_fields), *(field.look_for or "" for field in item.output_fields),
        *(note.note for note in item.environment_notes),
    ])


def test_oom_kill_count_is_described_as_a_cumulative_system_wide_total() -> None:
    text = command_text(command("linux-memory", "oom-kill-count"))

    assert "cumulative" in text and "whole system" in text
    assert "no times and no process names" in text
    assert "not necessarily in the window" in text


def test_cgroup_commands_explain_paths_root_v1_and_hierarchy() -> None:
    membership = command_text(command("linux-memory", "cgroup-membership"))
    events = command_text(command("linux-memory", "cgroup-memory-events"))
    stat = command_text(command("linux-memory", "cgroup-memory-stat"))
    limit = command_text(command("linux-memory", "cgroup-memory-limit"))

    assert command("linux-memory", "cgroup-membership").template == "cat /proc/self/cgroup"
    assert "/proc/PID/cgroup" in membership and "cgroup v1" in membership
    assert "root cgroup" in limit and "container's own cgroup" in limit
    for text in (membership, events, stat, limit):
        assert "memory.limit_in_bytes" in text, "every cgroup command explains the v1 layout"
    assert "hierarchical" in events and "memory.events.local" in events
    assert "may not exist at the root cgroup" in stat


def test_iowait_and_disk_v2_no_longer_says_9p_waits_count_as_iowait() -> None:
    old = command_text(command("iowait-and-disk", "findmnt-network", 1))
    new = command_text(command("iowait-and-disk", "findmnt-network", 2))
    first, second = LESSONS.get("iowait-and-disk", 1), LESSONS.get("iowait-and-disk", 2)

    assert "Waiting on them also counts as iowait" in old, "version 1 is kept as it was"
    assert "also counts as iowait" not in new
    assert "not counted as iowait" in new and "9p" in new
    assert second.model_dump(exclude={"version", "commands"}) == first.model_dump(exclude={"version", "commands"})
    assert [item for item in second.commands if item.id != "findmnt-network"] == [
        item for item in first.commands if item.id != "findmnt-network"
    ]


def test_network_errors_v2_adds_read_only_commands_and_keeps_v1() -> None:
    v1 = LESSONS.get("network-errors", 1)
    v2 = LESSONS.get("network-errors", 2)

    assert v2.version == 2
    assert [c.id for c in v1.commands] == ["ip-link-stats", "ethtool-link", "ethtool-driver-stats", "nstat-retransmits"]
    assert [c.id for c in v2.commands][4:] == ["proc-net-dev", "ip-link-details", "ss-tcp-info"]
    assert {c.template for c in v2.commands[4:]} == {"cat /proc/net/dev", "ip -d link show {interface}", "ss -tin"}
    assert v2.terms == v1.terms


def test_network_errors_v2_qualifies_counters_and_command_scope() -> None:
    v1 = LESSONS.get("network-errors", 1)
    v2 = LESSONS.get("network-errors", 2)
    by_id = {c.id: c for c in v2.commands}
    concept = " ".join(v2.concept)

    assert "depends on the kernel and the driver" in concept
    assert "rx_missed_errors" in concept
    assert "were fine but were thrown away" not in concept
    assert "IP, TCP, UDP" in by_id["nstat-retransmits"].purpose
    assert "when it provides them" in by_id["ethtool-driver-stats"].purpose
    assert "TCP only" in by_id["ss-tcp-info"].purpose
    assert by_id["ip-link-stats"].output_fields[0].meaning.startswith("Receive and transmit errors as the driver reports them")
    # Templates and safety are unchanged; v1 is untouched.
    assert [c.template for c in v2.commands[:4]] == [c.template for c in v1.commands]
    assert v1.commands[0].output_fields[0].meaning == "Damaged packets received / failed transmissions."
    assert "Errors are packets that arrived damaged" in " ".join(v1.concept)


def test_iowait_and_disk_v3_keeps_smb_apart_from_nfs() -> None:
    v2 = " ".join(LESSONS.get("iowait-and-disk", 2).concept)
    v3 = " ".join(LESSONS.get("iowait-and-disk", 3).concept)

    assert "(NFS, SMB)" in v2
    assert "(NFS, SMB)" not in v3
    assert "SMB waits may not be counted as iowait" in v3


# --- Correction batch: swap v2, linux-memory v3, network-errors v3, cpu-steal v2 ------


def test_correction_batch_versions_are_served_as_latest() -> None:
    assert {key: LESSONS.get(key).version for key in ("swap", "linux-memory", "network-errors", "cpu-steal")} == {
        "swap": 2, "linux-memory": 3, "network-errors": 3, "cpu-steal": 2,
    }


def test_swap_v2_says_shared_memory_and_tmpfs_are_swapped_and_separates_major_faults() -> None:
    v1, v2 = LESSONS.get("swap", 1), LESSONS.get("swap", 2)
    concept = " ".join(v2.concept)
    terms = {term.term: term.definition for term in v2.terms}

    assert "Only program memory goes to swap" not in concept
    assert "shared memory and files in tmpfs" in concept and "written back to their file" in concept
    assert "not every major page fault is a swap-in" in concept and "memory-mapped file" in concept
    assert terms["Major page fault"].startswith("A memory access that has to wait for data to be read from disk or swap")
    # Only the concept and terms change; v1 stays as it was.
    changed = {"version", "concept", "terms"}
    assert v2.model_dump(exclude=changed) == v1.model_dump(exclude=changed)
    assert v2.concept[1] == v1.concept[1] and v2.concept[3:] == v1.concept[3:]
    assert [term.term for term in v2.terms] == [term.term for term in v1.terms]
    assert "Only program memory goes to swap" in v1.concept[0]
    assert {term.term: term.definition for term in v1.terms}["Major page fault"] == (
        "A memory access that has to wait for data to be read from disk."
    )


def test_linux_memory_v3_separates_low_available_memory_from_pressure() -> None:
    v2, v3 = LESSONS.get("linux-memory", 2), LESSONS.get("linux-memory", 3)
    concept = " ".join(v3.concept)
    swap_used = {f.field: f.meaning for f in command("linux-memory", "free-human", 3).output_fields}["Swap used"]

    assert "holding back a share of each" in concept
    assert "kswapd" in concept and "`/proc/pressure/memory` measures" in concept
    assert "has to reclaim memory while programs wait" not in concept
    assert swap_used == "Memory currently moved out to swap: mostly program memory, plus any shared memory or tmpfs files."
    # Only the concept and the free -h swap field change; v1 and v2 stay as they were.
    changed = {"version", "concept", "commands"}
    assert v3.model_dump(exclude=changed) == v2.model_dump(exclude=changed)
    assert v3.concept[0] == v2.concept[0] and v3.concept[3:] == v2.concept[3:]
    assert [c.id for c in v3.commands] == [c.id for c in v2.commands]
    assert [c for c in v3.commands if c.id != "free-human"] == [c for c in v2.commands if c.id != "free-human"]
    assert "has to reclaim memory while programs wait" in v2.concept[2]
    assert LESSONS.get("linux-memory", 1).concept == v2.concept
    for version in (1, 2):
        old = {f.field: f.meaning for f in command("linux-memory", "free-human", version).output_fields}
        assert old["Swap used"] == "Program memory currently moved out to swap."


def test_network_errors_v3_presents_retransmissions_as_possible_loss() -> None:
    v2, v3 = LESSONS.get("network-errors", 2), LESSONS.get("network-errors", 3)
    nstat, ss = command_text(command("network-errors", "nstat-retransmits", 3)), command_text(command("network-errors", "ss-tcp-info", 3))

    assert "means noticeable packet loss" not in nstat and "packets are being lost somewhere" not in nstat
    assert "suggests packets are being lost" in nstat and "retransmissions are unnecessary" in nstat
    assert "packets may be lost somewhere on the path" in nstat
    assert "probably being lost or badly delayed" in ss and "most likely on the path" in ss
    assert "packets to or from that peer are being lost" not in ss
    # Only those two commands change, and never their ids or templates; v2 stays as it was.
    assert v3.model_dump(exclude={"version", "commands"}) == v2.model_dump(exclude={"version", "commands"})
    assert [(c.id, c.template) for c in v3.commands] == [(c.id, c.template) for c in v2.commands]
    changed = {"nstat-retransmits", "ss-tcp-info"}
    assert [c for c in v3.commands if c.id not in changed] == [c for c in v2.commands if c.id not in changed]
    assert "means noticeable packet loss" in command_text(command("network-errors", "nstat-retransmits", 2))
    assert "packets to or from that peer are being lost" in command_text(command("network-errors", "ss-tcp-info", 2))
    assert "means noticeable packet loss" in command_text(command("network-errors", "nstat-retransmits", 1))


def test_cpu_steal_v2_separates_host_contention_from_credit_throttling() -> None:
    v1, v2 = LESSONS.get("cpu-steal", 1), LESSONS.get("cpu-steal", 2)
    why = " ".join(v2.why_it_matters)

    assert "Nothing inside the machine fixes contention on the host" in why
    assert "Nothing inside the machine fixes it." not in why
    assert "not contention from others" in why and "using less CPU lets credits build up" in why
    assert "CPU credit limit" in command_text(command("cpu-steal", "vmstat-steal", 2))
    assert "used up its CPU credits" in command_text(command("cpu-steal", "mpstat-steal", 2))
    assert "to other tenants" not in command_text(command("cpu-steal", "vmstat-steal", 2))
    # Only "why it matters" and two look-fors change; ids, templates and v1 stay as they were.
    assert v2.model_dump(exclude={"version", "why_it_matters", "commands"}) == v1.model_dump(
        exclude={"version", "why_it_matters", "commands"}
    )
    assert [(c.id, c.template) for c in v2.commands] == [(c.id, c.template) for c in v1.commands]
    assert v2.commands[0] == v1.commands[0]
    for new, old in zip(v2.commands[1:], v1.commands[1:]):
        assert new.model_dump(exclude={"look_for"}) == old.model_dump(exclude={"look_for"})
    assert "Nothing inside the machine fixes it." in " ".join(v1.why_it_matters)
    assert "to other tenants" in command_text(command("cpu-steal", "vmstat-steal", 1))
