"""Guidance for evidence coverage, and the shared guidance for findings that are unknown.

An unknown finding says nothing about the host: Montra had too little evidence to judge it. So
its guidance is about the evidence (is the agent running, were snapshots lost, does this agent
or system provide the metric) and never about fixing the metric itself. One builder writes
that guidance for every rule, so all unknown findings explain the same situation the same way.

What can be told apart: metrics every snapshot carries (CPU, memory and disk usage) can only be
missing when few snapshots arrived. Metrics added later (load, CPU time breakdown, swap
activity, disk I/O, inodes, network counters) can also be missing because the agent is older
than them or the system cannot provide them. A finding's own checks cannot tell those apart,
so the guidance points to the per-metric coverage that can.
"""

from typing import Literal

from app.guidance.schemas import (
    Action,
    CommandRef,
    Condition,
    FindingGuide,
    Hypothesis,
    Interpret,
    Learn,
    Reading,
    Resolve,
    Step,
    TermRef,
    Understand,
    Variant,
)

# --- Shared pieces ---------------------------------------------------------------------

PGREP_AGENT = CommandRef(lesson="evidence-coverage", command="pgrep-agent")
UPTIME_SINCE = CommandRef(lesson="evidence-coverage", command="uptime-since")
VMSTAT_OVERVIEW = CommandRef(lesson="reading-findings", command="vmstat-overview")

COVERAGE = TermRef(lesson="evidence-coverage", term="Coverage")
GAP = TermRef(lesson="evidence-coverage", term="Gap")
EXPECTED_INTERVAL = TermRef(lesson="evidence-coverage", term="Expected interval")
SAMPLE = TermRef(lesson="reading-findings", term="Sample")

# Where the interface shows each newer metric's own coverage (the evidence coverage card).
COVERAGE_PER_METRIC = "Coverage per metric, in the Evidence quality summary at the top of the investigation,"

# Evidence quality reports two different things; the guidance keeps them apart.
SNAPSHOTS_VS_METRICS = (
    "Evidence quality answers two separate questions. Samples received says how many of the "
    "expected snapshots arrived at all. Coverage per metric says, for each newer metric, what "
    "share of the snapshots that did arrive carried a value for it, so a metric can be missing "
    "even when every snapshot arrived."
)
# Each Coverage per metric line stands for readings the agent takes together.
LINE_COVERS = {
    "CPU time breakdown": (
        "That line stands for iowait, user, system and steal time together, because the agent "
        "reads them in one measurement."
    ),
    "swap activity": "That line stands for swap-in and swap-out together.",
}
METRIC_GROUPS = (
    "Each line of Coverage per metric stands for readings taken together: CPU time breakdown "
    "covers iowait, user, system and steal time, and swap activity covers swap-in and swap-out. "
    "Swap size and usage are read separately and have no line of their own."
)

COMMANDS_SHOW_NOW = "These commands show the agent and the machine as they are now, not during the window."
WSL2_SLEEP_HIDDEN = (
    "On WSL2, `uptime -s` does not reveal sleep: the virtual machine pauses while Windows sleeps "
    "and carries on afterwards without restarting."
)
NOTHING_TO_FIX = (
    "There is nothing to fix on the machine based on this finding. Get the evidence flowing, "
    "then investigate again."
)

AGENT_RUNNING_STEP = Step(
    id="agent-running",
    command=PGREP_AGENT,
    why="Checks whether the agent is running now. Its command line also shows which copy of the agent file is running.",
    readings=[
        Reading(
            if_you_see="Exactly one line.",
            it_could_mean="The agent is running now. It may still have been stopped, or unable to send, during the window.",
            next="Check when the machine last started.",
        ),
        Reading(
            if_you_see="No output.",
            it_could_mean="The agent is not running, so no new snapshots are arriving.",
            next="Start the agent again, then investigate a window that begins after it started.",
        ),
    ],
)

LAST_BOOT_STEP = Step(
    id="last-boot",
    command=UPTIME_SINCE,
    why="Shows when the machine last started. A restart inside the window explains missing snapshots for that time.",
    readings=[
        Reading(
            if_you_see="A start time inside the investigated window.",
            it_could_mean="The machine restarted during the window. Unless the agent starts automatically, it stayed stopped until someone started it again.",
        ),
        Reading(
            if_you_see="A start time well before the window.",
            it_could_mean="The machine did not restart. The missing snapshots more likely come from the agent, from sleep, or from snapshots not reaching Montra.",
        ),
    ],
)

AGENT_STOPPED = Hypothesis(
    statement="The agent was not running for part of the window.",
    confirm=[
        "Evidence quality shows reporting gaps or low coverage, and the machine was up at the time.",
        "The largest gaps, listed with their times under Where the evidence comes from, match when the agent was stopped or its terminal was closed.",
    ],
    rule_out=["Evidence quality shows snapshots arriving steadily through the whole window."],
)

MACHINE_ASLEEP = Hypothesis(
    statement="The machine was off, restarting or asleep during the window. On WSL2, the virtual machine pauses whenever Windows sleeps.",
    confirm=[
        "`uptime -s` shows a start time inside the window.",
        "On WSL2 or a laptop: the computer was asleep or hibernating at that time.",
    ],
    rule_out=["The machine was running and in use throughout the window."],
)

NOT_DELIVERED = Hypothesis(
    statement="The agent was running, but its snapshots did not reach Montra.",
    confirm=["The agent's output shows `Could not reach backend` or `Snapshot rejected` for that time."],
    rule_out=["The agent's output shows `Snapshot sent` throughout the window."],
)

OLDER_AGENT = Hypothesis(
    statement="The agent that sent these snapshots is older than this metric.",
    confirm=[
        "Evidence quality reports that some metrics are missing while snapshots arrived steadily, and lists several newer metrics together, such as load average and CPU time breakdown.",
    ],
    rule_out=["Investigations of the same agent at other times include this metric."],
)

CANNOT_PROVIDE = Hypothesis(
    statement="This system cannot provide the metric.",
    confirm=["The agent printed that the metric is `unavailable on this system` when it started, or its own report shows `N/A` for it."],
    rule_out=["The agent's own report shows a value for the metric."],
)

RESTORE_EVIDENCE = Action(
    id="restore-evidence",
    title="Get snapshots flowing again, then investigate again",
    kind="advice",
    when="The agent is not running, or was stopped during the window.",
    why_it_helps="Montra can only judge what the agent reported. Once snapshots arrive steadily, a new investigation can evaluate this finding.",
    verify_commands=[PGREP_AGENT],
    verify=["Investigate a window that starts after the agent was running again: Evidence quality should be OK."],
)

KEEP_AGENT_RUNNING = Action(
    id="keep-agent-running",
    title="Keep the agent running across restarts and closed terminals",
    kind="advice",
    when="The missing snapshots line up with a reboot, with sleep, or with closing the terminal that ran the agent.",
    why_it_helps=(
        "The agent reports only while its process runs. Closing its terminal stops it, and after "
        "a reboot it has to be started again unless a service manager starts it for you."
    ),
    verify=["After the next restart or sleep, Evidence quality for a new investigation shows no gaps beyond the time the machine was actually down."],
)

CHECK_DELIVERY = Action(
    id="check-delivery",
    title="Make sure snapshots can reach Montra",
    kind="advice",
    when="The agent's output shows `Could not reach backend` or `Snapshot rejected`.",
    why_it_helps=(
        "The agent kept measuring, but a snapshot that fails to send is not stored or sent again "
        "later. Once Montra's API is reachable, new snapshots arrive; the lost ones stay lost."
    ),
    verify=["The agent's output shows `Snapshot sent` again, and a new investigation shows steady coverage."],
)

RUN_CURRENT_AGENT = Action(
    id="run-current-agent",
    title="Run the current version of the agent",
    kind="advice",
    when="Snapshots arrived steadily without this metric, and the agent never reported it as unavailable.",
    why_it_helps=(
        "Newer versions of the agent collect more metrics. Snapshots that are already stored stay "
        "as they are, so only windows after the update can include the metric."
    ),
    verify=["In a new investigation, Coverage per metric shows this metric present."],
)

INVESTIGATE_AGAIN = Action(
    id="investigate-again",
    title="Investigate again once new samples arrive",
    kind="advice",
    when="The agent is running and sending snapshots.",
    why_it_helps="Each snapshot reports the metric again, so a later window can usually be judged.",
    verify=["The same finding in the new investigation is no longer unknown."],
)


def not_enough_data(
    *,
    what: str,
    judge: str,
    lesson: str,
    source: Literal["every-snapshot", "newer-metric"],
    coverage_line: str | None = None,
    no_line: str | None = None,
    variant_id: str = "not-enough-data",
    when: Condition | None = None,
    system_step: Step | None = None,
    cannot_provide: Hypothesis = CANNOT_PROVIDE,
    related: tuple[str, ...] = (),
    focus: str | None = None,
) -> Variant:
    """Guidance for a finding that is unknown because its metric had too few readings.

    `what` names the readings ("load average"), `judge` what they would have shown ("whether
    tasks were queuing"). `source` says whether every snapshot carries the metric
    (every-snapshot: only missing snapshots explain it) or whether it was added later or
    depends on the system (newer-metric: an older agent or an unsupported system can too).
    `coverage_line` is the line of Coverage per metric that shows the metric, if there is one;
    `no_line` replaces the pointer to Evidence quality for a newer metric that has no line.
    """
    newer = source == "newer-metric"
    if coverage_line:
        where = " ".join(
            part
            for part in (
                f"The {coverage_line} line of {COVERAGE_PER_METRIC} shows which: it gives the share "
                "of the snapshots that arrived that carried the metric. Near 100 percent, every "
                "snapshot that arrived carried it, so too few arrived; well below, snapshots "
                "arrived without it.",
                LINE_COVERS.get(coverage_line),
            )
            if part
        )
    else:
        where = no_line or "Samples received, in Evidence quality at the top of the investigation, shows whether snapshots arrived steadily."
    meaning = [
        f"Montra did not receive enough {what} readings in this window to judge {judge}.",
        "That is a gap in the evidence, not a result about the machine: it is neither healthy nor a problem.",
        (
            f"Readings can be missing because few snapshots arrived, or because snapshots arrived "
            f"without this metric. {where}"
            if newer
            else f"Every snapshot the agent sends includes {what}, so the readings are missing because few snapshots arrived during the window."
        ),
    ]
    hypotheses = [AGENT_STOPPED, MACHINE_ASLEEP, OLDER_AGENT, cannot_provide] if newer else [AGENT_STOPPED, MACHINE_ASLEEP, NOT_DELIVERED]
    actions = [RESTORE_EVIDENCE, KEEP_AGENT_RUNNING, RUN_CURRENT_AGENT] if newer else [RESTORE_EVIDENCE, KEEP_AGENT_RUNNING, CHECK_DELIVERY]
    return Variant(
        id=variant_id,
        when=when or Condition(statuses=["unknown"]),
        understand=Understand(meaning=meaning),
        learn=Learn(
            focus=[
                "Montra judges a metric only when it has enough readings spread across enough of "
                "the window; the exact requirement is listed under Why this couldn't be evaluated. "
                "A few readings could easily miss what happened, so too little evidence is reported "
                "as unknown, never as healthy.",
                *([focus] if focus else []),
            ],
            terms=[COVERAGE, GAP, SAMPLE],
            lessons=["evidence-coverage", lesson],
            related_findings=["evidence.coverage", *related],
        ),
        investigate=[AGENT_RUNNING_STEP, LAST_BOOT_STEP, *([system_step] if system_step else [])],
        interpret=Interpret(hypotheses=hypotheses, limitations=[COMMANDS_SHOW_NOW, WSL2_SLEEP_HIDDEN]),
        resolve=Resolve(summary=NOTHING_TO_FIX, actions=actions),
    )


# --- evidence.coverage -------------------------------------------------------------------

STARTED_MID_WINDOW = Hypothesis(
    statement="The window starts before the agent began reporting, or ends after it stopped.",
    confirm=["The largest gap sits at the very start or end of the window, with steady snapshots in the rest."],
    rule_out=["The gaps fall in the middle of the window, with snapshots before and after them."],
)

SPARSE = Variant(
    id="sparse-evidence",
    when=Condition(statuses=["warning"]),
    understand=Understand(
        meaning=[
            "Montra received too few of the snapshots it expected for this window, so much of the window has no data at all.",
            "This is not a finding about the machine's health. It limits every other finding: some are unknown, and the rest describe only the times when data arrived. Anything that happened in the missing stretches was not seen.",
        ],
        measured=["samples.count", "samples.expected", "samples.coverage", "gaps.largest"],
    ),
    learn=Learn(
        focus=[
            "Coverage compares the snapshots that arrived with the number the agent should have "
            "sent; a gap is a stretch with none at all. Together they say how far the other "
            "findings in this investigation can be trusted.",
        ],
        terms=[EXPECTED_INTERVAL, COVERAGE, GAP, SAMPLE],
        lessons=["evidence-coverage", "reading-findings"],
    ),
    investigate=[AGENT_RUNNING_STEP, LAST_BOOT_STEP],
    interpret=Interpret(
        hypotheses=[AGENT_STOPPED, MACHINE_ASLEEP, NOT_DELIVERED, STARTED_MID_WINDOW],
        limitations=[
            COMMANDS_SHOW_NOW,
            "The stored data shows that snapshots are missing and when, but not why.",
            WSL2_SLEEP_HIDDEN,
        ],
    ),
    resolve=Resolve(
        summary=(
            "Nothing on the machine needs fixing because of this finding. Restore steady reporting "
            "and investigate again; until then, read the other findings as incomplete."
        ),
        actions=[
            RESTORE_EVIDENCE,
            KEEP_AGENT_RUNNING,
            CHECK_DELIVERY,
            Action(
                id="investigate-covered-window",
                title="Investigate a window the agent fully covered",
                kind="advice",
                when="You need conclusions about the machine rather than about the evidence.",
                why_it_helps=(
                    "Findings are only as complete as the snapshots behind them. A window in which "
                    "the agent reported throughout gives every finding the data it needs."
                ),
                verify=["Evidence quality for the new investigation is OK."],
            ),
        ],
    ),
)

GAPS = Variant(
    id="reporting-gaps",
    when=Condition(statuses=["info"], checks={"gaps.none": "not_met"}),
    understand=Understand(
        meaning=[
            "Most of the expected snapshots arrived, but there were stretches with none at all.",
            "The findings still describe the window, but anything that happened only inside a gap was not seen.",
        ],
        measured=["samples.coverage", "gaps.count", "gaps.largest", "gaps.total"],
    ),
    learn=Learn(
        focus=[
            "Montra never fills a gap in: a stretch without snapshots stays empty in every chart "
            "and calculation. A short gap rarely changes a finding, but a spike inside it would "
            "have gone unseen.",
        ],
        terms=[GAP, COVERAGE],
        lessons=["evidence-coverage"],
    ),
    investigate=[AGENT_RUNNING_STEP, LAST_BOOT_STEP],
    interpret=Interpret(
        hypotheses=[MACHINE_ASLEEP, AGENT_STOPPED, NOT_DELIVERED],
        limitations=[COMMANDS_SHOW_NOW, WSL2_SLEEP_HIDDEN],
    ),
    resolve=Resolve(
        summary=(
            "Usually nothing to fix: short gaps are common when a laptop sleeps or the agent "
            "restarts. If a gap hides the moment you care about, investigate a window without one."
        ),
        actions=[KEEP_AGENT_RUNNING],
    ),
)

METRICS_MISSING = Variant(
    id="metrics-missing",
    when=Condition(statuses=["info"]),
    understand=Understand(
        meaning=[
            "Snapshots arrived steadily, but some lacked metrics that particular findings need, or the agent reported at a different pace than expected.",
            "Findings that depend on a missing metric are unknown. That says nothing about the machine's health, and the other findings are not affected.",
        ],
        measured=["samples.coverage", "interval.expected", "interval.observed_median"],
    ),
    learn=Learn(
        focus=[
            SNAPSHOTS_VS_METRICS,
            METRIC_GROUPS + " Several lines low together usually means the agent is older than "
            "those metrics; a single low line more often means this system does not provide it, "
            "such as inode counts on btrfs.",
            "If the observed interval is far from the expected one, each round of measuring and "
            "sending took longer than planned. Findings still work, but there are fewer snapshots "
            "to judge from.",
        ],
        terms=[COVERAGE, EXPECTED_INTERVAL],
        lessons=["evidence-coverage"],
    ),
    investigate=[AGENT_RUNNING_STEP],
    interpret=Interpret(
        hypotheses=[
            OLDER_AGENT,
            CANNOT_PROVIDE,
            Hypothesis(
                statement="Sending each snapshot took a long time, which stretches the agent's interval.",
                confirm=["The agent's output shows `Could not reach backend` or network errors, which it waits for before carrying on."],
                rule_out=["The observed interval matches the expected one."],
            ),
        ],
        limitations=[COMMANDS_SHOW_NOW],
    ),
    resolve=Resolve(
        summary="Usually nothing to fix. Only act if you need the findings that are unknown because of the missing metrics.",
        actions=[RUN_CURRENT_AGENT, CHECK_DELIVERY],
    ),
)

COMPLETE = Variant(
    id="complete",
    when=Condition(statuses=["ok"]),
    understand=Understand(
        meaning=[
            "The agent reported steadily through the whole window, and every metric listed in Coverage per metric was present.",
            "The other findings rest on complete data, so an unknown finding elsewhere would have a different cause.",
        ],
        measured=["samples.count", "samples.expected", "samples.coverage"],
    ),
    learn=Learn(
        focus=[
            "Complete evidence means the readings arrived, not that every reading is meaningful on "
            "this system. Some environments always report a value without measuring it, such as "
            "steal time on WSL2.",
            METRIC_GROUPS,
        ],
        terms=[COVERAGE, SAMPLE],
        lessons=["evidence-coverage", "reading-findings"],
    ),
    interpret=Interpret(
        limitations=[
            "The agent measures CPU time over one second in each round of about six, so even complete evidence can miss a burst that falls between measurements.",
        ],
    ),
    resolve=Resolve(summary="Nothing to fix."),
)

EVIDENCE_COVERAGE = FindingGuide(
    rule_id="evidence.coverage",
    rule_versions=[1],
    version=1,
    statuses=["warning", "info", "ok"],
    variants=[SPARSE, GAPS, METRICS_MISSING, COMPLETE],
)

GUIDES = [EVIDENCE_COVERAGE]
