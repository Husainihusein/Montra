"""Guidance for unknown memory, disk and network findings.

These guides cover only the unknown status for now. A finding with any other status falls back
to its lesson's guidance, as before, until that rule's own content is written (content batches
2 and 3 add those statuses to the same guides).

Unknown findings are about the evidence, never the host, so they are written together with the
evidence coverage guidance and share its builder. Where a rule records why its evidence was
missing in a way the checks can tell apart, it gets a variant for that reason.
"""

from app.guidance.content.evidence import (
    AGENT_RUNNING_STEP,
    COMMANDS_SHOW_NOW,
    COVERAGE,
    INVESTIGATE_AGAIN,
    NOTHING_TO_FIX,
    OLDER_AGENT,
    RUN_CURRENT_AGENT,
    VMSTAT_OVERVIEW,
    not_enough_data,
)
from app.guidance.schemas import (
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

UNKNOWN = ["unknown"]

# --- memory.pressure ---------------------------------------------------------------------

MEMORY_PRESSURE = FindingGuide(
    rule_id="memory.pressure",
    rule_versions=[1],
    version=1,
    statuses=UNKNOWN,
    variants=[
        not_enough_data(
            what="memory usage",
            judge="whether memory was running short",
            lesson="linux-memory",
            source="every-snapshot",
        ),
    ],
)

# --- memory.swap -------------------------------------------------------------------------

SWAP_ACTIVITY_REPORTED = Step(
    id="kernel-reports-it",
    command=VMSTAT_OVERVIEW,
    why="Shows whether this kernel reports swap activity, in the `si` and `so` columns.",
    readings=[
        Reading(
            if_you_see="The `si` and `so` columns with numbers in them, even if they are 0.",
            it_could_mean="The kernel reports swap activity, so the readings more likely went missing in the agent or on their way to Montra.",
        ),
    ],
)

SWAP_ACTIVITY_MISSING = not_enough_data(
    variant_id="activity-missing",
    when=Condition(statuses=UNKNOWN, checks={"swap_in_mb_s.sufficient": "not_met"}),
    what="swap activity",
    judge="whether memory was being read back from swap, which is what slows programs down",
    lesson="swap",
    source="newer-metric",
    coverage_line="swap activity",
    system_step=SWAP_ACTIVITY_REPORTED,
    focus=(
        "Swap is configured here, but configured swap only matters when the kernel reads pages "
        "back from it. Without the swap-in readings, Montra cannot tell idle swap from harmful "
        "swapping."
    ),
)

SWAP_USAGE_MISSING = Variant(
    id="usage-missing",
    when=Condition(statuses=UNKNOWN, checks={"swap_used_gb.sufficient": "not_met"}),
    understand=Understand(
        meaning=[
            "Montra saw no harmful swapping in this window, but did not receive enough readings of how much swap was in use.",
            "So it cannot say whether swap holds idle pages or is unused. Neither would be a problem; this is a gap in the evidence, not a finding about the machine.",
        ],
    ),
    learn=Learn(
        focus=[
            "What hurts is reading pages back from swap, and that was judged. How much swap holds "
            "only tells you whether some memory was moved out earlier, and Montra does not guess it "
            "from incomplete readings.",
        ],
        terms=[TermRef(lesson="swap", term="Swap-in"), COVERAGE],
        lessons=["swap", "evidence-coverage"],
        related_findings=["evidence.coverage", "memory.pressure"],
    ),
    investigate=[AGENT_RUNNING_STEP],
    interpret=Interpret(
        hypotheses=[
            Hypothesis(
                statement="Some snapshots arrived without swap usage, while swap size and swap activity were still reported.",
                confirm=["Why this couldn't be evaluated gives fewer swap usage readings than the number needed."],
                rule_out=["Later investigations of the same agent judge swap usage normally."],
            ),
        ],
        limitations=[COMMANDS_SHOW_NOW],
    ),
    resolve=Resolve(summary=NOTHING_TO_FIX, actions=[INVESTIGATE_AGAIN]),
)

MEMORY_SWAP = FindingGuide(
    rule_id="memory.swap",
    rule_versions=[2],
    version=1,
    statuses=UNKNOWN,
    variants=[
        SWAP_ACTIVITY_MISSING,
        SWAP_USAGE_MISSING,
        not_enough_data(
            what="swap size",
            judge="whether swap is configured or used",
            lesson="swap",
            source="newer-metric",
            no_line=(
                "Swap size has no line of its own in Coverage per metric. Samples received, in "
                "Evidence quality at the top of the investigation, shows whether snapshots "
                "arrived steadily; if they did, snapshots arrived without swap size."
            ),
        ),
    ],
)

# --- disk.space --------------------------------------------------------------------------

DISK_SPACE = FindingGuide(
    rule_id="disk.space",
    rule_versions=[1],
    version=1,
    statuses=UNKNOWN,
    variants=[
        not_enough_data(
            what="disk usage",
            judge="how full the filesystem was",
            lesson="disk-space",
            source="every-snapshot",
        ),
    ],
)

# --- disk.inodes -------------------------------------------------------------------------

DISK_INODES = FindingGuide(
    rule_id="disk.inodes",
    rule_versions=[1],
    version=1,
    statuses=UNKNOWN,
    variants=[
        not_enough_data(
            what="inode",
            judge="how many files the filesystem could still hold",
            lesson="inodes",
            source="newer-metric",
            coverage_line="inode usage",
            cannot_provide=Hypothesis(
                statement="The filesystem does not report inode counts. That is common for btrfs and many network or FUSE filesystems, which allocate inodes as they go.",
                confirm=[
                    "The finding's summary says the filesystem does not report inode counts.",
                    "The agent's own report shows `N/A` for inodes while it reports disk space.",
                ],
                rule_out=["The agent's own report shows inode numbers for this filesystem."],
            ),
            focus=(
                "If the filesystem does not report inode counts, this finding stays unknown on this "
                "machine for good. That is expected, not a fault: such filesystems do not run out of "
                "inodes the way ext4 can."
            ),
        ),
    ],
)

# --- disk.io_activity --------------------------------------------------------------------

DEVICE_NOT_FOUND = Hypothesis(
    statement="The agent could not identify the block device behind the root filesystem, for example inside a container or on an overlay filesystem.",
    confirm=["The agent's own report shows `Device: N/A` in its Disk section."],
    rule_out=["The agent's own report names a device, such as `sda` or `nvme0n1`, for the root filesystem."],
)

DISK_IO_ACTIVITY = FindingGuide(
    rule_id="disk.io_activity",
    rule_versions=[1],
    version=1,
    statuses=UNKNOWN,
    variants=[
        not_enough_data(
            what="disk I/O",
            judge="how busy the root disk was",
            lesson="disk-io",
            source="newer-metric",
            coverage_line="disk I/O",
            cannot_provide=DEVICE_NOT_FOUND,
        ),
    ],
)

# --- disk.iowait_correlation -------------------------------------------------------------

TOO_FEW_PAIRS = Variant(
    id="too-few-pairs",
    when=Condition(statuses=UNKNOWN, checks={"correlation.paired_samples": "not_met"}),
    understand=Understand(
        meaning=[
            "The iowait finding shows raised iowait in this window, but too few samples also had disk I/O readings to compare the two.",
            "So Montra cannot say whether the root disk was behind the iowait. That is a gap in the evidence, not a result about the disk.",
        ],
    ),
    learn=Learn(
        focus=[
            "The comparison only uses samples that have both iowait and disk I/O readings, taken at "
            "the same moment. If disk I/O is missing, the iowait finding still stands on its own.",
        ],
        terms=[TermRef(lesson="iowait-and-disk", term="Correlation coefficient"), COVERAGE],
        lessons=["iowait-and-disk", "evidence-coverage"],
        related_findings=["cpu.iowait", "disk.io_activity", "evidence.coverage"],
    ),
    investigate=[AGENT_RUNNING_STEP],
    interpret=Interpret(
        hypotheses=[DEVICE_NOT_FOUND, OLDER_AGENT],
        limitations=[COMMANDS_SHOW_NOW],
    ),
    resolve=Resolve(
        summary=(
            "Nothing to fix on the machine based on this finding. The iowait finding already shows "
            "raised iowait; follow it to find out which storage, if any, was involved."
        ),
        actions=[RUN_CURRENT_AGENT],
    ),
)

DISK_IOWAIT_CORRELATION = FindingGuide(
    rule_id="disk.iowait_correlation",
    rule_versions=[1],
    version=1,
    statuses=UNKNOWN,
    variants=[
        TOO_FEW_PAIRS,
        not_enough_data(
            what="iowait",
            judge="whether the root disk was behind any iowait",
            lesson="iowait-and-disk",
            source="newer-metric",
            coverage_line="CPU time breakdown",
            related=("cpu.iowait",),
        ),
    ],
)

# --- network.errors_drops ----------------------------------------------------------------

NO_INTERFACE_MEASURED = Variant(
    id="no-interface-measured",
    when=Condition(statuses=UNKNOWN, checks={"network_interfaces.sufficient": "met"}),
    understand=Understand(
        meaning=[
            "The agent sent network interface counters, but none of the interfaces could be judged.",
            "Either only loopback and container links were present, which Montra does not check, or no interface had two consecutive readings to compare yet. This is a gap in the evidence, not a network fault.",
        ],
    ),
    learn=Learn(
        focus=[
            "Errors and drops are counted per interval: Montra compares each reading with the one "
            "before it. An interface seen for the first time, or only once, has no interval yet.",
        ],
        terms=[COVERAGE],
        lessons=["network-errors", "evidence-coverage"],
        related_findings=["evidence.coverage"],
    ),
    investigate=[AGENT_RUNNING_STEP],
    interpret=Interpret(
        hypotheses=[
            Hypothesis(
                statement="The machine only has loopback or container interfaces, for example when the agent runs inside a container.",
                confirm=["The finding's summary says only loopback or container links were present."],
                rule_out=["The machine has a regular network interface such as `eth0`, `ens3` or `wlan0`."],
            ),
            Hypothesis(
                statement="Interfaces appeared during the window, or the agent had only just started, so no interval was complete.",
                confirm=["The finding's summary names interfaces but says no complete interval was measured."],
                rule_out=["Investigating a later window still finds no measured interval."],
            ),
        ],
        limitations=[COMMANDS_SHOW_NOW],
    ),
    resolve=Resolve(summary=NOTHING_TO_FIX, actions=[INVESTIGATE_AGAIN]),
)

NETWORK_ERRORS_DROPS = FindingGuide(
    rule_id="network.errors_drops",
    rule_versions=[1],
    version=1,
    statuses=UNKNOWN,
    variants=[
        NO_INTERFACE_MEASURED,
        not_enough_data(
            what="per-interface network counter",
            judge="whether packets were damaged or dropped",
            lesson="network-errors",
            source="newer-metric",
            coverage_line="per-interface network counters",
        ),
    ],
)

GUIDES = [
    MEMORY_PRESSURE,
    MEMORY_SWAP,
    DISK_SPACE,
    DISK_INODES,
    DISK_IO_ACTIVITY,
    DISK_IOWAIT_CORRELATION,
    NETWORK_ERRORS_DROPS,
]
