"""Guidance for CPU findings: utilisation, load, iowait, user/system split and steal.

The five rules measure different things that are easy to confuse, so each guide keeps them
apart: utilisation is how busy the CPUs were, load is how many tasks were running or waiting
(including tasks blocked on I/O), iowait is idle CPU time that Linux labels as iowait while I/O
it started is outstanding (an accounting of idle time, not a measure of storage), the split
says whether busy time went to applications or the kernel, and steal is time a hypervisor took.
"""

from app.guidance.content.evidence import PGREP_AGENT, VMSTAT_OVERVIEW, not_enough_data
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

VMSTAT_RUN_QUEUE = CommandRef(lesson="load-average", command="vmstat-run-queue")
PS_D_STATE = CommandRef(lesson="load-average", command="ps-d-state")
PIDSTAT_CPU = CommandRef(lesson="cpu-utilisation", command="pidstat-cpu")
PSI_CPU = CommandRef(lesson="cpu-utilisation", command="psi-cpu")
PSI_IO = CommandRef(lesson="iowait", command="psi-io")
PIDSTAT_IO = CommandRef(lesson="iowait", command="pidstat-io")
MPSTAT_PER_CPU = CommandRef(lesson="cpu-utilisation", command="mpstat-per-cpu")
VMSTAT_IOWAIT = CommandRef(lesson="iowait", command="vmstat-iowait")
IOSTAT_ALL_DEVICES = CommandRef(lesson="iowait-and-disk", command="iostat-all-devices")
FINDMNT_NETWORK = CommandRef(lesson="iowait-and-disk", command="findmnt-network")
MPSTAT_SPLIT = CommandRef(lesson="cpu-time-split", command="mpstat-split")
PIDSTAT_SPLIT = CommandRef(lesson="cpu-time-split", command="pidstat-split")
VMSTAT_SWITCHES = CommandRef(lesson="cpu-time-split", command="vmstat-switches")
LSCPU_HYPERVISOR = CommandRef(lesson="cpu-steal", command="lscpu-hypervisor")
VMSTAT_STEAL = CommandRef(lesson="cpu-steal", command="vmstat-steal")
MPSTAT_STEAL = CommandRef(lesson="cpu-steal", command="mpstat-steal")

RUNNABLE = TermRef(lesson="load-average", term="Runnable task")
D_STATE = TermRef(lesson="load-average", term="Uninterruptible sleep (D state)")
DECAYING = TermRef(lesson="load-average", term="Exponentially decaying average")
LOGICAL_CPU = TermRef(lesson="cpu-utilisation", term="Logical CPU")
IOWAIT = TermRef(lesson="iowait", term="iowait")
IO_PRESSURE = TermRef(lesson="iowait", term="I/O pressure")
PSI = TermRef(lesson="cpu-utilisation", term="Pressure stall information (PSI)")
USER_TIME = TermRef(lesson="cpu-time-split", term="User time")
SYSTEM_TIME = TermRef(lesson="cpu-time-split", term="System time")
CONTEXT_SWITCH = TermRef(lesson="cpu-time-split", term="Context switch")
HYPERVISOR = TermRef(lesson="cpu-steal", term="Hypervisor")
NOISY_NEIGHBOUR = TermRef(lesson="cpu-steal", term="Noisy neighbour")
P95 = TermRef(lesson="reading-findings", term="95th percentile (p95)")
SUSTAINED = TermRef(lesson="reading-findings", term="Sustained")

LOAD_MEASURED = ["load_1_per_core.mean", "load_1_per_core.max", "logical_cores.latest", "load.trend"]

LOAD_CANNOT_SPLIT = (
    "The load figure counts tasks waiting for a CPU and tasks blocked on I/O together. Montra "
    "cannot separate them in the stored evidence; `vmstat`'s `r` and `b` columns can, but only "
    "for the moment you run it."
)
PROCESSES_NOW = (
    "Process lists show what is running now. A process that caused the load during the window "
    "and has since finished will not appear."
)
NOT_FROM_LOAD_ALONE = (
    "Do not change anything on the load figure alone. Act only on a cause the steps have "
    "confirmed, and prefer the smallest change that addresses it."
)

# Process actions shared by the utilisation and load guides: both are about CPU demand.
LOWER_PRIORITY = Action(
    id="lower-priority",
    title="Lower the CPU priority of a non-urgent process",
    kind="runtime",
    when="A process you identified is not urgent (for example a batch job) and competes with work that must stay responsive.",
    why_it_helps=(
        "A higher nice value tells the scheduler to favour other runnable tasks while CPUs "
        "are contended. It does not reduce the total demand: the process only gets less "
        "CPU time while other tasks need it."
    ),
    prerequisites=[
        "Identify the process and its owner with `pidstat` or `top`, and agree with whoever runs it that it may run more slowly.",
        "Check its current nice value in the `NI` column of `top`. A value above 0 means its priority has already been lowered.",
        "Only the process's owner or root can change its priority.",
    ],
    risks=[
        "The change applies to the running process immediately; there is no confirmation or trial run.",
        "The process takes longer to finish, and anything waiting for its result is delayed too.",
        "Lowering the priority of the wrong process, such as part of a database or web server, slows down the service you meant to protect.",
    ],
    side_effects=[
        "This is a temporary adjustment to one running process, not a configuration change: nothing is saved, and the next run of the same job starts at its usual priority.",
        "Nice affects CPU scheduling only. It does not change the process's disk or memory use.",
    ],
    rollback=(
        "Setting the priority back needs root on most systems: `sudo renice --priority 0 -p PID`, "
        "or the original value if it was not 0. Without root, the change cannot be undone."
    ),
    example_command="renice --priority 10 -p {pid}",
    verify_commands=[PIDSTAT_CPU],
    verify=[
        "Other processes get more CPU time in `pidstat` while the lowered process runs.",
        "The load itself may not fall: nice changes which task runs first, not how many are waiting.",
    ],
)

STOP_RUNAWAY_PROCESS = Action(
    id="stop-runaway-process",
    title="Stop a process that is confirmed to be misbehaving",
    kind="disruptive",
    when="You have confirmed that a process uses CPU without doing useful work, and the person responsible for it agrees that it can be stopped.",
    why_it_helps="Ending the process removes its demand at once.",
    prerequisites=[
        "Find out what the process is, which service it belongs to and what depends on it, from its full command line and owner in `top` or `ps`.",
        "Prefer the program's or service manager's own way of stopping it, so it can shut down cleanly.",
        "Agree the timing with the service's owner. On a shared machine this may need a maintenance window.",
    ],
    risks=[
        "Stopping the wrong process can take a service down or lose work that was not saved.",
        "Forcing a process to stop gives it no chance to finish writing files or release locks.",
    ],
    side_effects=[
        "If the cause is not fixed, the process, or the service manager restarting it, may behave the same way again.",
    ],
    verify_commands=[PIDSTAT_CPU, VMSTAT_RUN_QUEUE],
    verify=["The process no longer appears in `pidstat`, and `r` falls back below the number of logical CPUs."],
)

PROCESS_LIST_IS_NOW = (
    "Process lists show what is running now. A process that kept the CPUs busy during the window "
    "and has since finished will not appear."
)
SAMPLED_CPU_TIME = (
    "Montra measures CPU time over one second in each round of about six, so CPU percentages are "
    "a sample of the window, not a complete record. A burst can fall between measurements."
)

# Whether the kernel provides the CPU time breakdown (us, sy, wa, st): an unknown CPU time
# finding with the columns present points to the agent or to delivery, not the kernel.
CPU_TIME_REPORTED = Step(
    id="kernel-reports-it",
    command=VMSTAT_OVERVIEW,
    why="Shows whether this kernel reports the CPU time breakdown this finding needs, in the `us`, `sy`, `wa` and `st` columns.",
    readings=[
        Reading(
            if_you_see="The `us`, `sy`, `wa` and `st` columns with numbers in them.",
            it_could_mean="The kernel provides the breakdown, so the readings more likely went missing in the agent or on their way to Montra.",
            next="Compare Coverage per metric with the agent's own output.",
        ),
        Reading(
            if_you_see="A column that stays at 0 in every line.",
            it_could_mean="A constant 0 is still a reading. Montra would have judged it, not reported it as unknown, so the gap is in the evidence.",
        ),
    ],
)

# --- cpu.load ----------------------------------------------------------------------------

CPU_CONTENTION = Variant(
    id="cpu-contention",
    when=Condition(statuses=["warning", "critical"], checks={"cpu_usage.sustained_warning": "met"}),
    understand=Understand(
        meaning=[
            "For most of the window, there were at least as many tasks running, waiting for a CPU "
            "or blocked on I/O as this machine has logical CPUs.",
            "CPU usage stayed high for most of the window too, so the extra tasks were most likely "
            "waiting for a turn on a CPU. Work still gets done, but each task waits longer, so "
            "programs respond more slowly.",
        ],
        measured=LOAD_MEASURED,
    ),
    learn=Learn(
        focus=[
            "Load average counts tasks, not CPU time. High load together with high CPU usage is "
            "the pattern of CPU contention; high load with modest CPU usage would point to tasks "
            "blocked on I/O instead.",
        ],
        terms=[RUNNABLE, LOGICAL_CPU],
        lessons=["load-average", "cpu-utilisation"],
        related_findings=["cpu.utilisation", "cpu.iowait"],
    ),
    investigate=[
        Step(
            id="run-queue",
            command=VMSTAT_RUN_QUEUE,
            why="Shows whether tasks are still queuing for CPUs now, and confirms what the load is made of: `r` counts tasks running or waiting for a CPU, `b` counts tasks blocked on I/O.",
            readings=[
                Reading(
                    if_you_see="`r` stays above the number of logical CPUs and `id` is low.",
                    it_could_mean="Tasks are still queuing for CPU time right now.",
                    next="Find out which processes are using the CPUs.",
                ),
                Reading(
                    if_you_see="`r` at or below the number of logical CPUs and `id` well above 0.",
                    it_could_mean="The contention is not happening at the moment. The window recorded a period that has ended, or that comes and goes.",
                    next="Use the chart to see when it started and stopped, and compare that with scheduled work.",
                ),
                Reading(
                    if_you_see="`b` stays above 0.",
                    it_could_mean="Part of the load also comes from tasks blocked on I/O.",
                    next="Open the iowait finding for the same window.",
                ),
            ],
        ),
        Step(
            id="busiest-processes",
            command=PIDSTAT_CPU,
            why="Names the processes using CPU time now, so you can tell whether the demand comes from one program or from many.",
            readings=[
                Reading(
                    if_you_see="One or two processes near 100 `%CPU` (or a multiple of 100) every second.",
                    it_could_mean="Those processes are the main source of CPU demand at the moment.",
                    next="Check whether that work is expected at this time: a build, backup, report or batch job.",
                ),
                Reading(
                    if_you_see="CPU time spread over many processes, with `%wait` above a few percent for several of them.",
                    it_could_mean="Overall demand is higher than the CPUs can serve, rather than one program misbehaving.",
                ),
                Reading(
                    if_you_see="No process uses much CPU.",
                    it_could_mean="The busy period has passed. This does not show what was running during the window.",
                ),
            ],
        ),
        Step(
            id="cpu-pressure",
            command=PSI_CPU,
            why="Measures directly how much of the recent time tasks spent waiting for a CPU, which the load average only suggests.",
            readings=[
                Reading(
                    if_you_see="`some` values that stay above about 10.",
                    it_could_mean="Tasks are losing real time waiting for CPUs now.",
                ),
                Reading(
                    if_you_see="`some` values close to 0.",
                    it_could_mean="Nothing is waiting for a CPU at the moment, even if the CPUs are busy.",
                ),
                Reading(
                    if_you_see="`No such file or directory`.",
                    it_could_mean="This kernel does not provide pressure information. Rely on `vmstat` instead.",
                ),
            ],
        ),
    ],
    interpret=Interpret(
        hypotheses=[
            Hypothesis(
                statement="Expected heavy work, such as a build, backup, batch job or report, ran during the window.",
                confirm=[
                    "The job's process is at the top of `pidstat` while the load is high.",
                    "Its schedule (cron or a systemd timer) matches when the load rose and fell on the chart.",
                ],
                rule_out=["The load is high at times when no such job runs."],
            ),
            Hypothesis(
                statement="Regular demand has grown beyond what this machine's CPUs can serve.",
                confirm=[
                    "Investigations of normal working hours on different days show the same high load.",
                    "CPU time is spread across many processes rather than one job.",
                ],
                rule_out=["The high load is limited to short periods that line up with specific jobs."],
            ),
            Hypothesis(
                statement="One process is using far more CPU than its work explains, for example one stuck in a loop.",
                confirm=[
                    "The same process uses a full CPU or more every time you look, while doing no useful work its owner can point to.",
                ],
                rule_out=["No single process dominates `pidstat`, or its usage matches the work it is doing."],
            ),
        ],
        limitations=[LOAD_CANNOT_SPLIT, PROCESSES_NOW],
    ),
    resolve=Resolve(
        summary=(
            "First find out which work causes the demand and whether it is expected. High load from "
            "expected work may need no change at all. " + NOT_FROM_LOAD_ALONE
        ),
        actions=[
            Action(
                id="reschedule-heavy-work",
                title="Move heavy, non-urgent work to quieter times",
                kind="advice",
                when="The demand comes from a scheduled job you identified, such as a backup, build or report, that overlaps with busy periods.",
                why_it_helps="Spreading heavy work over time keeps the number of runnable tasks below the number of CPUs, so other work stops waiting.",
                verify_commands=[VMSTAT_RUN_QUEUE],
                verify=["Investigate the same time of day after the change and compare the load finding."],
            ),
            LOWER_PRIORITY,
            STOP_RUNAWAY_PROCESS,
            Action(
                id="plan-capacity",
                title="Plan for more CPU capacity",
                kind="advice",
                when="The load is high regularly during normal work, spread across many processes, with no single job to move or tune.",
                why_it_helps="When demand regularly exceeds the logical CPUs, only more CPUs or less work per machine (moving some services elsewhere) reduces the waiting.",
                verify=["Investigate busy periods after the change: load per logical CPU should stay below 1 most of the time."],
            ),
        ],
    ),
)

WAITING_NOT_COMPUTING = Variant(
    id="waiting-not-computing",
    when=Condition(statuses=["warning", "critical"], checks={"cpu_usage.sustained_warning": "not_met"}),
    understand=Understand(
        meaning=[
            "For most of the window, there were at least as many tasks running, waiting for a CPU "
            "or blocked on I/O as this machine has logical CPUs.",
            "CPU usage did not stay high at the same time, so busy CPUs do not explain the load. "
            "On Linux, load also counts tasks blocked while waiting, most often for disk or network "
            "storage. The steps below check what they were waiting for.",
        ],
        measured=LOAD_MEASURED,
    ),
    learn=Learn(
        focus=[
            "Tasks in uninterruptible sleep (D state) add to the load but use no CPU while they "
            "wait. That is how load can be high while the CPUs are not busy. More CPUs would not "
            "help those tasks; faster or less busy storage would.",
        ],
        terms=[D_STATE, RUNNABLE, IOWAIT],
        lessons=["load-average", "iowait"],
        related_findings=["cpu.iowait", "disk.iowait_correlation", "disk.io_activity"],
    ),
    investigate=[
        Step(
            id="run-queue",
            command=VMSTAT_RUN_QUEUE,
            why="Separates the two parts of the load at this moment: `r` for tasks running or waiting for a CPU, `b` for tasks blocked, usually on I/O.",
            readings=[
                Reading(
                    if_you_see="`b` stays above 0, `wa` is high, and `r` is small.",
                    it_could_mean="The load is currently made mostly of tasks blocked on I/O.",
                    next="List which processes are blocked.",
                ),
                Reading(
                    if_you_see="`r` stays above the number of logical CPUs.",
                    it_could_mean="There is CPU demand after all. CPU usage may have been just below Montra's threshold during the window.",
                    next="Open the CPU usage finding for the same window.",
                ),
                Reading(
                    if_you_see="Both `r` and `b` are small.",
                    it_could_mean="The condition is not present now, so this output cannot explain the window.",
                    next="Use the chart to see when the load was high.",
                ),
            ],
        ),
        Step(
            id="blocked-processes",
            command=PS_D_STATE,
            why="Names the processes that are blocked in uninterruptible sleep right now.",
            readings=[
                Reading(
                    if_you_see="The same processes in D state each time you run it.",
                    it_could_mean="They are waiting on something slow: usually a busy or slow disk, or a network filesystem that responds slowly.",
                    next="Check which storage they use, and the disk findings for the same window.",
                ),
                Reading(
                    if_you_see="No output.",
                    it_could_mean="Nothing is blocked at this moment. That does not rule out blocking during the window.",
                ),
            ],
        ),
        Step(
            id="io-pressure",
            command=PSI_IO,
            why="Measures how much of the recent time tasks spent stalled on I/O.",
            readings=[
                Reading(
                    if_you_see="`some` above about 10, or `full` clearly above 0.",
                    it_could_mean="Tasks are losing real time waiting for I/O now.",
                    next="Find which processes do the most I/O.",
                ),
                Reading(
                    if_you_see="Both lines close to 0.",
                    it_could_mean="Nothing is waiting for I/O at the moment.",
                ),
            ],
        ),
        Step(
            id="io-processes",
            command=PIDSTAT_IO,
            why="Shows which processes read and write the most right now, and which wait longest for storage (`iodelay`).",
            readings=[
                Reading(
                    if_you_see="One process with much higher `kB_rd/s`, `kB_wr/s` or `iodelay` than the rest.",
                    it_could_mean="It is the most likely source of the current I/O load.",
                    next="Check whether that work is expected now, for example a backup, copy or database maintenance.",
                ),
                Reading(
                    if_you_see="Little reading or writing, but processes still in D state.",
                    it_could_mean="The tasks may be waiting on something other than local disks, such as a network filesystem.",
                ),
            ],
        ),
    ],
    interpret=Interpret(
        hypotheses=[
            Hypothesis(
                statement="Tasks were blocked waiting for local storage that was busy or slow.",
                confirm=[
                    "The iowait and disk activity findings for the same window show raised iowait or heavy disk activity.",
                    "When the load is high again, `vmstat` shows `b` above 0 and `ps` lists processes in D state.",
                ],
                rule_out=["iowait stayed low for the whole window in the iowait finding."],
            ),
            Hypothesis(
                statement="Tasks were waiting on a network filesystem, such as NFS or SMB, that responded slowly.",
                confirm=["Blocked processes use files on a network mount, while local disk activity is low."],
                rule_out=["No network filesystems are mounted on this machine."],
            ),
            Hypothesis(
                statement="CPU demand was high but stayed just below Montra's CPU threshold.",
                confirm=["The CPU usage chart for the window stays close to its threshold for long stretches."],
                rule_out=["CPU usage stayed well below the threshold for the whole window."],
            ),
        ],
        limitations=[
            LOAD_CANNOT_SPLIT,
            "Processes in D state now may not be the ones that were blocked during the window.",
        ],
    ),
    resolve=Resolve(
        summary=(
            "High load with CPUs that are not busy is not solved by adding CPUs. What helps depends "
            "on what the tasks were waiting for. " + NOT_FROM_LOAD_ALONE
        ),
        actions=[
            Action(
                id="follow-io-findings",
                title="Follow the I/O findings before changing anything",
                kind="advice",
                when="The steps show tasks blocked on I/O.",
                why_it_helps="The iowait and disk findings show whether storage was busy during the same window, and which device. That is where a remedy has to start.",
                verify=["After any change to the I/O workload, investigate a similar period: the load should fall together with iowait."],
            ),
            Action(
                id="reschedule-io-work",
                title="Move heavy I/O work away from busy periods",
                kind="advice",
                when="A job you identified, such as a backup, copy, index rebuild or log rotation, does most of the reading or writing while the load is high.",
                why_it_helps="Fewer tasks queue for the same storage at once, so fewer are blocked and the load falls.",
                verify_commands=[VMSTAT_RUN_QUEUE],
                verify=["Investigate the same time of day afterwards and compare the load and iowait findings."],
            ),
        ],
    ),
)

HIGH_LOAD = Variant(
    id="high-load",
    when=Condition(statuses=["warning", "critical"]),
    understand=Understand(
        meaning=[
            "For most of the window, there were at least as many tasks running, waiting for a CPU "
            "or blocked on I/O as this machine has logical CPUs.",
            "Montra could not judge CPU usage for the same window, so this finding cannot say "
            "whether the tasks were competing for CPUs or waiting for storage.",
        ],
        measured=LOAD_MEASURED,
    ),
    learn=Learn(
        focus=[
            "Load mixes two kinds of tasks: runnable tasks, which want CPU time, and tasks in "
            "uninterruptible sleep, which wait for I/O. They need different remedies, so the first "
            "job is to tell them apart.",
        ],
        terms=[RUNNABLE, D_STATE],
        lessons=["load-average"],
        related_findings=["cpu.utilisation", "cpu.iowait"],
    ),
    investigate=[
        Step(
            id="run-queue",
            command=VMSTAT_RUN_QUEUE,
            why="Separates the two parts of the load at this moment.",
            readings=[
                Reading(
                    if_you_see="`r` stays above the number of logical CPUs and `id` is low.",
                    it_could_mean="Tasks are queuing for CPU time now.",
                    next="Find which processes use the CPUs.",
                ),
                Reading(
                    if_you_see="`b` stays above 0 and `wa` is high.",
                    it_could_mean="Tasks are blocked on I/O now.",
                    next="List the blocked processes.",
                ),
                Reading(
                    if_you_see="Both `r` and `b` are small.",
                    it_could_mean="The condition is not present now, so this output cannot explain the window.",
                ),
            ],
        ),
        Step(
            id="busiest-processes",
            command=PIDSTAT_CPU,
            why="Names the processes using CPU time now.",
            readings=[
                Reading(
                    if_you_see="Processes using whole CPUs, or `%wait` above a few percent for several processes.",
                    it_could_mean="There is CPU contention at the moment.",
                ),
                Reading(
                    if_you_see="No process uses much CPU.",
                    it_could_mean="Nothing is competing for CPUs at the moment.",
                ),
            ],
        ),
        Step(
            id="blocked-processes",
            command=PS_D_STATE,
            why="Names the processes blocked in uninterruptible sleep right now.",
            readings=[
                Reading(
                    if_you_see="The same processes in D state each time you run it.",
                    it_could_mean="They are waiting on slow or busy storage.",
                ),
                Reading(
                    if_you_see="No output.",
                    it_could_mean="Nothing is blocked at this moment.",
                ),
            ],
        ),
    ],
    interpret=Interpret(
        hypotheses=[
            Hypothesis(
                statement="Tasks were competing for CPU time.",
                confirm=["When the load is high, `vmstat` shows `r` above the number of logical CPUs and little idle time."],
                rule_out=["`r` stays small while the load is high."],
            ),
            Hypothesis(
                statement="Tasks were blocked waiting for storage.",
                confirm=["When the load is high, `vmstat` shows `b` above 0 and `ps` lists processes in D state."],
                rule_out=["`b` stays at 0 while the load is high."],
            ),
        ],
        limitations=[LOAD_CANNOT_SPLIT, PROCESSES_NOW],
    ),
    resolve=Resolve(
        summary="The right step depends on which kind of waiting it was. " + NOT_FROM_LOAD_ALONE,
        actions=[
            Action(
                id="if-cpu-contention",
                title="If tasks were waiting for CPUs",
                kind="advice",
                when="`r` stays above the number of logical CPUs while there is little idle CPU time.",
                why_it_helps="This is CPU contention. Identify the busiest processes first; moving non-urgent work to quieter times is usually the safest change.",
                verify_commands=[VMSTAT_RUN_QUEUE],
                verify=["Investigate a similar period afterwards and compare the load finding."],
            ),
            Action(
                id="if-blocked-on-io",
                title="If tasks were blocked on I/O",
                kind="advice",
                when="`b` stays above 0 and processes appear in D state.",
                why_it_helps="The tasks are waiting for storage, not CPUs. The iowait and disk findings show which device was busy, which is where a remedy has to start.",
                verify_commands=[PSI_IO],
                verify=["Investigate a similar period afterwards: the load should fall together with iowait."],
            ),
        ],
    ),
)

LOAD_OK = Variant(
    id="within-capacity",
    when=Condition(statuses=["ok"]),
    understand=Understand(
        meaning=[
            "Most of the time, fewer tasks were running, waiting for a CPU or blocked on I/O than "
            "this machine has logical CPUs.",
            "That is a healthy load. It does not rule out short bursts, a few tasks blocked on I/O, "
            "or one program limited by a single CPU; the CPU usage and iowait findings show those.",
        ],
        measured=["load_1_per_core.mean", "load_1_per_core.max", "logical_cores.latest"],
    ),
    learn=Learn(
        focus=[
            "Load per logical CPU below 1 means the average number of runnable and blocked tasks "
            "stayed below the number of CPUs. It is a comparison with capacity, not a measure of "
            "how busy the CPUs were.",
        ],
        terms=[RUNNABLE, DECAYING],
        lessons=["load-average", "cpu-utilisation"],
    ),
    investigate=[
        Step(
            id="check-now",
            command=VMSTAT_RUN_QUEUE,
            why="If programs feel slow now, this shows whether tasks are waiting for CPUs or I/O at this moment.",
            readings=[
                Reading(
                    if_you_see="`r` at or below the number of logical CPUs and `b` at 0.",
                    it_could_mean="Load is still within capacity.",
                ),
                Reading(
                    if_you_see="`r` or `b` consistently high.",
                    it_could_mean="Something has changed since the window. Investigate the last few minutes to capture it.",
                ),
            ],
        ),
    ],
    interpret=Interpret(
        limitations=[
            "Load averages respond slowly, so a burst shorter than a minute barely raises them.",
        ],
    ),
    resolve=Resolve(summary="Nothing to fix."),
)

CORE_COUNT_MISSING = Variant(
    id="core-count-missing",
    when=Condition(statuses=["unknown"], checks={"load_1.sufficient": "met"}),
    understand=Understand(
        meaning=[
            "Montra had enough load readings, but the latest sample did not report a usable "
            "number of logical CPUs, so the load could not be compared with capacity.",
            "This is a gap in the evidence, not a problem found on the machine.",
        ],
    ),
    learn=Learn(
        focus=[
            "Load only means something relative to the number of logical CPUs: a load of 4 keeps "
            "2 CPUs fully booked but is light work for 16.",
        ],
        terms=[LOGICAL_CPU],
        lessons=["load-average", "evidence-coverage"],
    ),
    investigate=[
        Step(
            id="agent-running",
            command=PGREP_AGENT,
            why="Confirms the agent is running now, so that new samples, with a fresh CPU count, are arriving.",
            readings=[
                Reading(
                    if_you_see="Exactly one line.",
                    it_could_mean="The agent is running and sending samples.",
                    next="Investigate a recent window once new samples have arrived.",
                ),
                Reading(
                    if_you_see="No output.",
                    it_could_mean="The agent is not running on this machine, so no new samples are arriving.",
                ),
            ],
        ),
    ],
    interpret=Interpret(
        limitations=["The CPU count comes from the latest sample in the window only."],
    ),
    resolve=Resolve(
        summary="There is nothing to fix on the machine. The evidence needs to be complete before load can be judged.",
        actions=[
            Action(
                id="investigate-again",
                title="Investigate again once new samples arrive",
                kind="advice",
                when="The agent is running.",
                why_it_helps="Each sample reports the CPU count again, so a later window can usually be judged.",
                verify=["The load finding of the new investigation is no longer unknown."],
            ),
        ],
    ),
)

NOT_ENOUGH_LOAD_DATA = not_enough_data(
    what="load average",
    judge="whether tasks were queuing",
    lesson="load-average",
    source="newer-metric",
    coverage_line="load average",
    focus=(
        "Load average is one of the newer metrics the agent sends. If several of them are missing "
        "together, the agent is probably older than they are."
    ),
)

CPU_LOAD = FindingGuide(
    rule_id="cpu.load",
    rule_versions=[1],
    # 2: the unknown fallback is the shared evidence guidance (adds the older-agent and
    # unsupported-system possibilities).
    version=2,
    statuses=["critical", "warning", "ok", "unknown"],
    variants=[CPU_CONTENTION, WAITING_NOT_COMPUTING, HIGH_LOAD, LOAD_OK, CORE_COUNT_MISSING, NOT_ENOUGH_LOAD_DATA],
)

# --- cpu.utilisation ---------------------------------------------------------------------

UTILISATION_MEASURED = [
    "cpu_usage_percent.mean",
    "cpu_usage_percent.p95",
    "cpu_usage_percent.fraction_at_or_above_75",
    "cpu_usage_percent.fraction_at_or_above_90",
]

SPREAD_OR_CONCENTRATED = Step(
    id="per-cpu",
    command=MPSTAT_PER_CPU,
    why="Shows whether the work is spread over every logical CPU or concentrated on a few, which separates parallel demand from one busy program.",
    readings=[
        Reading(
            if_you_see="Low `%idle` on every CPU.",
            it_could_mean="The demand is spread across the whole machine.",
            next="Find which processes are using the CPUs.",
        ),
        Reading(
            if_you_see="One or two CPUs close to fully busy while the others have plenty of `%idle`.",
            it_could_mean="One or a few busy threads cause the usage. More CPUs would not make them faster.",
            next="Find the process in `pidstat`.",
        ),
        Reading(
            if_you_see="`%steal` clearly above 0.",
            it_could_mean="Part of the busy time is taken by the hypervisor rather than by work on this machine.",
            next="Open the CPU steal finding for the same window.",
        ),
        Reading(
            if_you_see="Plenty of `%idle` on every CPU.",
            it_could_mean="The busy period is not happening now, so this output cannot explain the window.",
        ),
    ],
)

SUSTAINED_HIGH = Variant(
    id="sustained-high",
    when=Condition(statuses=["warning", "critical"]),
    understand=Understand(
        meaning=[
            "CPU usage stayed high for most of the window, leaving little spare capacity for bursts or new work.",
            "Busy CPUs are not a problem in themselves: the work keeping them busy is getting done. It becomes one when tasks have to wait for a CPU, which this finding cannot show on its own. The load finding and the steps below can.",
        ],
        measured=UTILISATION_MEASURED,
    ),
    learn=Learn(
        focus=[
            "Utilisation is the share of time the CPUs were doing work; load average counts the "
            "tasks running or waiting. High utilisation with load below the number of logical CPUs "
            "means busy but keeping up. With load above it, tasks were queuing.",
            "Montra counts every state except idle and iowait as busy. That includes kernel time "
            "and, on a virtual machine, time the hypervisor took (steal).",
        ],
        terms=[LOGICAL_CPU, PSI, SUSTAINED],
        lessons=["cpu-utilisation", "load-average", "cpu-time-split"],
        related_findings=["cpu.load", "cpu.time_split", "cpu.steal"],
    ),
    investigate=[
        SPREAD_OR_CONCENTRATED,
        Step(
            id="busiest-processes",
            command=PIDSTAT_CPU,
            why="Names the processes using CPU time now, so you can tell one demanding program from general demand.",
            readings=[
                Reading(
                    if_you_see="One or two processes near 100 `%CPU` (or a multiple of 100) every second.",
                    it_could_mean="Those processes are the main source of the usage at the moment.",
                    next="Check whether that work is expected now: a build, backup, report or batch job.",
                ),
                Reading(
                    if_you_see="CPU time spread over many processes, several of them with `%wait` above a few percent.",
                    it_could_mean="The combined demand is more than the CPUs can serve, rather than one program misbehaving.",
                ),
                Reading(
                    if_you_see="No process uses much CPU.",
                    it_could_mean="The busy period has passed. This does not show what was running during the window.",
                ),
            ],
        ),
        Step(
            id="cpu-pressure",
            command=PSI_CPU,
            why="Tells whether busy CPUs are actually making tasks wait, which is the difference between busy and overloaded.",
            readings=[
                Reading(
                    if_you_see="`some` values that stay above about 10.",
                    it_could_mean="Tasks are losing real time waiting for a CPU now.",
                ),
                Reading(
                    if_you_see="`some` values close to 0 while the CPUs are busy.",
                    it_could_mean="The CPUs are busy but keeping up: nothing is waiting for them.",
                ),
                Reading(
                    if_you_see="`No such file or directory`.",
                    it_could_mean="This kernel does not provide pressure information. Use the load finding and `vmstat`'s `r` column instead.",
                ),
            ],
        ),
    ],
    interpret=Interpret(
        hypotheses=[
            Hypothesis(
                statement="Expected heavy work, such as a build, backup, batch job or report, ran during the window.",
                confirm=[
                    "The job's process is at the top of `pidstat` while usage is high.",
                    "Its schedule (cron or a systemd timer) matches when usage rose and fell on the chart.",
                ],
                rule_out=["Usage is high at times when no such job runs."],
            ),
            Hypothesis(
                statement="Regular demand has grown beyond what this machine's CPUs can comfortably serve.",
                confirm=[
                    "Investigations of normal working hours on different days show the same high usage.",
                    "CPU time is spread across many processes rather than one job, and the load finding shows tasks queuing.",
                ],
                rule_out=["High usage is limited to short periods that line up with specific jobs."],
            ),
            Hypothesis(
                statement="One process is using far more CPU than its work explains, for example one stuck in a loop.",
                confirm=["The same process uses a full CPU or more every time you look, while doing no useful work its owner can point to."],
                rule_out=["No single process dominates `pidstat`, or its usage matches the work it is doing."],
            ),
            Hypothesis(
                statement="On a virtual machine, part of the busy time was taken by the hypervisor for other guests.",
                confirm=[
                    "The CPU steal finding for the same window is a warning or critical.",
                    "`mpstat` shows `%steal` clearly above 0.",
                ],
                rule_out=["The machine is not a virtual machine, or the steal finding is OK on a hypervisor that reports steal (WSL2 does not)."],
            ),
        ],
        limitations=[
            SAMPLED_CPU_TIME,
            PROCESS_LIST_IS_NOW,
            "Inside a container, CPU usage usually describes the whole host, not the container's share or its CPU limit.",
        ],
    ),
    resolve=Resolve(
        summary=(
            "First find out which work keeps the CPUs busy, and whether tasks wait because of it. "
            "High usage from expected work that finishes in time may need no change at all. Do not "
            "change anything on the usage figure alone."
        ),
        actions=[
            Action(
                id="reschedule-heavy-work",
                title="Move heavy, non-urgent work to quieter times",
                kind="advice",
                when="The usage comes from a scheduled job you identified, such as a backup, build or report, that overlaps with busy periods.",
                why_it_helps="Running heavy work when the CPUs are otherwise quiet leaves capacity for the work that needs to respond quickly.",
                verify_commands=[PSI_CPU],
                verify=["Investigate the same time of day after the change and compare the CPU usage and load findings."],
            ),
            LOWER_PRIORITY,
            STOP_RUNAWAY_PROCESS,
            Action(
                id="plan-capacity",
                title="Plan for more CPU capacity",
                kind="advice",
                when="Usage is high regularly during normal work, spread across many processes, tasks are queuing, and there is no single job to move or tune.",
                why_it_helps="When the regular demand exceeds what the CPUs can serve, only more CPUs or less work per machine (moving some services elsewhere) leaves headroom again.",
                verify=["Investigate busy periods after the change: CPU usage should no longer stay above the warning level for most of the window."],
            ),
        ],
    ),
)

BRIEF_SPIKES = Variant(
    id="brief-spikes",
    when=Condition(statuses=["info"]),
    understand=Understand(
        meaning=[
            "CPU usage was moderate most of the time, with short peaks above the warning level.",
            "A short peak is not sustained pressure. Starting programs, compiling, updates and scheduled jobs often use the CPUs fully for a few seconds; peaks only matter if they line up with slowness.",
        ],
        measured=["cpu_usage_percent.mean", "cpu_usage_percent.p95", "cpu_usage_percent.max", "cpu_usage_percent.fraction_at_or_above_75"],
    ),
    learn=Learn(
        focus=[
            "Montra calls CPU usage sustained only when it stays high in most samples. The 95th "
            "percentile shows the level the window mostly stayed under, while the peak is a single "
            "measurement: a high peak with a lower 95th percentile means brief spikes.",
            "A peak says little about waiting either. A fully busy second only delays other tasks "
            "if they wanted a CPU at that moment.",
        ],
        terms=[P95, SUSTAINED, LOGICAL_CPU],
        lessons=["cpu-utilisation", "reading-findings"],
        related_findings=["cpu.load"],
    ),
    investigate=[
        Step(
            id="catch-a-spike",
            command=PIDSTAT_CPU,
            why="If the spikes recur, this can catch the program behind one while it happens.",
            readings=[
                Reading(
                    if_you_see="One process jumps to a high `%CPU` for a few seconds, then drops back.",
                    it_could_mean="That process is a likely source of the spikes.",
                    next="Check whether it runs on a schedule, or when someone starts it.",
                ),
                Reading(
                    if_you_see="Nothing stands out.",
                    it_could_mean="No spike is happening now. Run it again at a time the chart shows peaks.",
                ),
            ],
        ),
    ],
    interpret=Interpret(
        hypotheses=[
            Hypothesis(
                statement="A scheduled job, such as a cron job, systemd timer, update check or backup, ran briefly during the window.",
                confirm=["The peaks on the chart repeat at regular times that match a schedule."],
                rule_out=["The peaks are irregular and do not match any schedule."],
            ),
            Hypothesis(
                statement="Interactive work, such as starting programs, compiling or opening large files, caused the peaks.",
                confirm=["Someone was using the machine at the times of the peaks."],
                rule_out=["Nobody was using the machine during the window."],
            ),
        ],
        limitations=[
            "A peak means at least one measured second was very busy. It does not say how long the burst lasted. "
            + SAMPLED_CPU_TIME,
        ],
    ),
    resolve=Resolve(
        summary="Usually nothing to fix. Brief peaks are normal; act only if they coincide with slowness that matters.",
        actions=[
            Action(
                id="find-spike-source",
                title="Find the program behind the peaks",
                kind="advice",
                when="The peaks line up with moments when programs felt slow.",
                why_it_helps="Knowing which program causes the peaks tells you whether to move it, accept it or look further.",
                verify_commands=[PIDSTAT_CPU],
                verify=["Investigations of the same times after a change show fewer or lower peaks."],
            ),
        ],
    ),
)

USAGE_NORMAL = Variant(
    id="normal",
    when=Condition(statuses=["ok"]),
    understand=Understand(
        meaning=[
            "CPU usage stayed below the warning level throughout the window, so there was spare CPU capacity.",
            "Overall usage can stay low while one program is held back by a single CPU: on a machine with many logical CPUs, one fully busy CPU is a small share of the total.",
        ],
        measured=["cpu_usage_percent.mean", "cpu_usage_percent.p95", "cpu_usage_percent.max"],
    ),
    learn=Learn(
        focus=[
            "CPU usage is averaged over all logical CPUs. With 8 of them, one CPU running flat out "
            "shows as about 12%, so a slow single-threaded program can hide behind a low figure.",
        ],
        terms=[LOGICAL_CPU],
        lessons=["cpu-utilisation"],
    ),
    investigate=[
        Step(
            id="single-cpu",
            command=MPSTAT_PER_CPU,
            why="If one program feels slow now, this shows whether a single CPU is fully busy while the others are idle.",
            readings=[
                Reading(
                    if_you_see="One CPU close to fully busy while the others have plenty of `%idle`.",
                    it_could_mean="A single thread is limited by the speed of one CPU. More CPUs would not make it faster.",
                ),
                Reading(
                    if_you_see="Plenty of `%idle` on every CPU.",
                    it_could_mean="The CPUs are not what is holding programs back now.",
                ),
            ],
        ),
    ],
    interpret=Interpret(limitations=[SAMPLED_CPU_TIME]),
    resolve=Resolve(summary="Nothing to fix."),
)

CPU_UTILISATION = FindingGuide(
    rule_id="cpu.utilisation",
    rule_versions=[1],
    version=1,
    statuses=["critical", "warning", "info", "ok", "unknown"],
    variants=[
        SUSTAINED_HIGH,
        BRIEF_SPIKES,
        USAGE_NORMAL,
        not_enough_data(what="CPU usage", judge="how busy the CPUs were", lesson="cpu-utilisation", source="every-snapshot"),
    ],
)

# --- cpu.iowait --------------------------------------------------------------------------

IOWAIT_NOT_A_DISK_METRIC = (
    "iowait is only counted while a CPU has nothing else to run, so on a busy machine storage "
    "waits can be hidden from it, and on a quiet one they can look large."
)
IOWAIT_IS_ACCOUNTING = (
    "iowait is how Linux labels idle CPU time: a CPU with nothing to run counts its idle time as "
    "iowait while a task that last ran on it is waiting for an I/O request to finish. It does not "
    "measure how long any task waited, how much was read or written, or how slow each request was."
)
NETWORK_FS_IOWAIT = (
    "Whether waiting on a network or shared filesystem counts as iowait depends on the filesystem "
    "and the kernel. NFS waits usually do. The 6.x kernels that WSL2 ships do not count waits on "
    "`9p` mounts, such as Windows drives under `/mnt/c`, as iowait, although the waiting tasks "
    "still raise the load average."
)
ROOT_DISK_ONLY = (
    "Montra measures the root disk only. Waiting on another device, or on a network filesystem "
    "whose waits count as iowait, raises iowait without showing in the disk findings."
)

HIGH_IOWAIT = Variant(
    id="high-iowait",
    when=Condition(statuses=["warning", "critical"]),
    understand=Understand(
        meaning=[
            "On average, a notable share of CPU time was counted as iowait: the CPUs were idle while I/O requests were outstanding.",
            "That suggests storage was busy or slow, but iowait is an accounting of idle time, not a measurement of the disk or of how long tasks waited. The disk findings for the same window, and the steps below, show whether storage was actually busy.",
        ],
        measured=["cpu_iowait_percent.mean", "cpu_iowait_percent.p95", "cpu_iowait_percent.max"],
    ),
    learn=Learn(
        focus=[
            IOWAIT_IS_ACCOUNTING + " It is a hint about storage, not a measure of it: " + IOWAIT_NOT_A_DISK_METRIC,
            "Tasks waiting for I/O usually sleep in uninterruptible sleep (D state), which counts in "
            "the load average. That is why high iowait often comes with a raised load average while "
            "CPU usage stays low. Not every task in D state adds to iowait.",
            "Storage itself is measured elsewhere: how much was read and written in the disk "
            "findings, how long each request took in `iostat`, and how long tasks were stalled in "
            "I/O pressure. iowait does not reliably move in step with any of them.",
        ],
        terms=[IOWAIT, IO_PRESSURE, D_STATE],
        lessons=["iowait", "iowait-and-disk", "disk-io"],
        related_findings=["disk.iowait_correlation", "disk.io_activity", "memory.swap"],
    ),
    investigate=[
        Step(
            id="waiting-now",
            command=VMSTAT_IOWAIT,
            why="Shows the current picture: `wa` for idle time counted as iowait, `b` for tasks blocked in uninterruptible sleep (usually on I/O), and `bi`/`bo` for how much is read and written.",
            readings=[
                Reading(
                    if_you_see="`wa` high and `b` above 0, with large `bi` or `bo`.",
                    it_could_mean="Tasks are waiting for storage that is busy reading or writing right now.",
                    next="Find which device is busy.",
                ),
                Reading(
                    if_you_see="`wa` high and `b` above 0, but small `bi` and `bo`.",
                    it_could_mean="Tasks are waiting, but not because of heavy local disk traffic. Slow storage, a network filesystem or swapping could explain it.",
                    next="Look at `si` and `so` for swapping, and check for network filesystems.",
                ),
                Reading(
                    if_you_see="`wa` near 0 and `b` at 0.",
                    it_could_mean="Nothing is waiting for storage now, so this output cannot explain the window.",
                ),
            ],
        ),
        Step(
            id="io-pressure",
            command=PSI_IO,
            why="Measures the share of time tasks were stalled on I/O, whether or not the CPUs are busy, so it is closer to the delay programs feel than iowait.",
            readings=[
                Reading(
                    if_you_see="`some` above about 10, or `full` clearly above 0.",
                    it_could_mean="Tasks are losing real time waiting for I/O now.",
                ),
                Reading(
                    if_you_see="Both lines close to 0.",
                    it_could_mean="Nothing is stalled on I/O at the moment.",
                ),
            ],
        ),
        Step(
            id="busy-device",
            command=IOSTAT_ALL_DEVICES,
            why="Shows which device is busy and how long its requests take, so you can tell a busy disk from a slow one.",
            readings=[
                Reading(
                    if_you_see="One device with high `%util` and `r_await` or `w_await` well above its usual level.",
                    it_could_mean="That device is the likely bottleneck now.",
                    next="Find which processes use it.",
                ),
                Reading(
                    if_you_see="High `r_await` or `w_await` with little traffic.",
                    it_could_mean="The device is slow for the work it gets. A failing disk, a virtual disk on a busy host, or throttled cloud storage could cause that.",
                ),
                Reading(
                    if_you_see="Every device quiet.",
                    it_could_mean="Local storage is not busy now. If tasks are still blocked, check for network filesystems.",
                ),
            ],
        ),
        Step(
            id="io-processes",
            command=PIDSTAT_IO,
            why="Shows which processes read and write the most right now, and which wait longest for storage (`iodelay`).",
            readings=[
                Reading(
                    if_you_see="One process with much higher `kB_rd/s`, `kB_wr/s` or `iodelay` than the rest.",
                    it_could_mean="It is the most likely source of the current I/O load.",
                    next="Check whether that work is expected now, for example a backup, copy or database maintenance.",
                ),
                Reading(
                    if_you_see="Little reading or writing, but high `iodelay` for some processes.",
                    it_could_mean="They wait a long time for small amounts of I/O: the storage they use is slow rather than busy.",
                ),
            ],
        ),
        Step(
            id="network-mounts",
            command=FINDMNT_NETWORK,
            why="Lists network and shared filesystems. Tasks waiting on them are blocked while no local disk is busy; whether that waiting shows as iowait depends on the filesystem.",
            readings=[
                Reading(
                    if_you_see="One or more mounts.",
                    it_could_mean="Programs using files there depend on a server or, on WSL2, on Windows. WSL2 lists Windows drives such as `/mnt/c` with type `9p`; file access there is much slower than on the Linux filesystem, and on WSL2's 6.x kernels that waiting raises the load average but not iowait.",
                    next="Check whether the blocked processes use files under those mounts.",
                ),
                Reading(
                    if_you_see="No output.",
                    it_could_mean="No network or shared filesystems are mounted, so the iowait most likely came from local storage.",
                ),
            ],
        ),
    ],
    interpret=Interpret(
        hypotheses=[
            Hypothesis(
                statement="The root disk was busy with heavy reading or writing.",
                confirm=[
                    "The disk activity and correlation findings for the same window show a busy root disk whose activity rose and fell with iowait.",
                    "When iowait is high again, `iostat` shows the root device busy.",
                ],
                rule_out=["The correlation finding shows the root disk stayed quiet while iowait was high."],
            ),
            Hypothesis(
                statement="The storage was slow rather than overloaded: a failing disk, throttled cloud storage, or a virtual disk on a busy host. On WSL2, the Linux disk is a file on a Windows drive shared with everything Windows does.",
                confirm=[
                    "`iostat` shows high `r_await` or `w_await` with modest traffic.",
                    "On a virtual machine or WSL2: the host's physical disk was busy at the same time, for example in Windows Task Manager.",
                ],
                rule_out=["Request times in `iostat` stay low when iowait rises."],
            ),
            Hypothesis(
                statement="Tasks were waiting on a network filesystem that responded slowly.",
                confirm=["Blocked processes use files on a mount listed by `findmnt`, such as NFS, while local disks are quiet."],
                rule_out=[
                    "No network filesystems are mounted.",
                    "The only such mounts are WSL2 `9p` drives on a 6.x kernel (`uname -r`): waits there do not count as iowait, so they cannot explain it.",
                ],
            ),
            Hypothesis(
                statement="Memory ran short, and the waiting was for pages read back from swap.",
                confirm=["The swap finding for the same window shows swap-in activity, or `vmstat` shows `si` above 0 when iowait is high."],
                rule_out=["The swap finding shows no swap-in during the window."],
            ),
        ],
        limitations=[
            IOWAIT_NOT_A_DISK_METRIC,
            ROOT_DISK_ONLY,
            NETWORK_FS_IOWAIT,
            "`%util` near 100 does not always mean a device is saturated: SSDs and NVMe drives serve many requests at once.",
        ],
    ),
    resolve=Resolve(
        summary=(
            "Find out which storage the tasks were waiting for before changing anything. The "
            "remedy depends on whether a disk was busy, slow, remote or used for swap, and iowait "
            "alone does not say which."
        ),
        actions=[
            Action(
                id="follow-disk-findings",
                title="Check the disk findings before changing anything",
                kind="advice",
                when="Before any other change.",
                why_it_helps="The disk activity and correlation findings show whether the root disk was busy while iowait was high. That decides whether the remedy is about storage at all.",
                verify=["After any change to the I/O workload, investigate a similar period: iowait should fall together with disk activity."],
            ),
            Action(
                id="reschedule-io-work",
                title="Move heavy I/O work away from busy periods",
                kind="advice",
                when="A job you identified, such as a backup, copy, index rebuild or log rotation, does most of the reading or writing while iowait is high.",
                why_it_helps="Fewer tasks compete for the same storage at once, so each waits less.",
                verify_commands=[PSI_IO],
                verify=["Investigate the same time of day afterwards and compare the iowait finding."],
            ),
            Action(
                id="if-swapping",
                title="If the waiting comes from swapping, address memory first",
                kind="advice",
                when="The swap finding shows swap-in activity in the same window.",
                why_it_helps="Reading pages back from swap is disk I/O caused by a memory shortage. Freeing memory removes that waiting; faster storage would only shorten it.",
                verify=["A later investigation shows no swap-in and lower iowait."],
            ),
            Action(
                id="plan-storage",
                title="Plan faster or less shared storage",
                kind="advice",
                when="A device you identified is regularly slow or saturated during normal work, with no single job to move.",
                why_it_helps="Faster storage, spreading data over more devices, or moving I/O-heavy work elsewhere are the lasting fixes. On cloud and virtual machines, the disk type or its performance limits may be what needs changing.",
                verify=["Investigate busy periods after the change: the iowait finding should be OK."],
            ),
        ],
    ),
)

IOWAIT_BURSTS = Variant(
    id="iowait-bursts",
    when=Condition(statuses=["info"]),
    understand=Understand(
        meaning=[
            "iowait was low on average, with short bursts.",
            "Bursts are normal while a backup, update or large copy runs. They matter only if they line up with slowness.",
        ],
        measured=["cpu_iowait_percent.mean", "cpu_iowait_percent.p95", "cpu_iowait_percent.max"],
    ),
    learn=Learn(
        focus=[
            "The average stayed low while the 95th percentile did not: the iowait came in short "
            "episodes rather than throughout the window.",
        ],
        terms=[IOWAIT, P95],
        lessons=["iowait"],
        related_findings=["disk.io_activity"],
    ),
    investigate=[
        Step(
            id="catch-a-burst",
            command=VMSTAT_IOWAIT,
            why="If the bursts recur, this shows one in progress: blocked tasks in `b` and disk traffic in `bi` and `bo`.",
            readings=[
                Reading(
                    if_you_see="`wa` jumps for a few seconds together with large `bi` or `bo`.",
                    it_could_mean="A burst of reading or writing is in progress.",
                    next="Find which process does it with `pidstat -d`.",
                ),
                Reading(
                    if_you_see="`wa` stays near 0.",
                    it_could_mean="No burst is happening now. Run it again at a time the chart shows one.",
                ),
            ],
        ),
    ],
    interpret=Interpret(
        hypotheses=[
            Hypothesis(
                statement="Scheduled I/O work, such as a backup, file indexing, log rotation or a package update, ran briefly.",
                confirm=["The bursts on the chart repeat at times that match a schedule."],
                rule_out=["The bursts are irregular and match no schedule."],
            ),
            Hypothesis(
                statement="Interactive work, such as copying large files or building software, caused the bursts.",
                confirm=["Someone was working on the machine at those times."],
                rule_out=["Nobody was using the machine during the window."],
            ),
        ],
        limitations=[IOWAIT_NOT_A_DISK_METRIC],
    ),
    resolve=Resolve(
        summary="Usually nothing to fix. Act only if the bursts coincide with slowness that matters.",
        actions=[
            Action(
                id="find-burst-source",
                title="Find the work behind the bursts",
                kind="advice",
                when="The bursts line up with moments when programs felt slow.",
                why_it_helps="Knowing which job reads or writes in bursts tells you whether to move it, accept it or look further.",
                verify_commands=[PIDSTAT_IO],
                verify=["Investigations of the same times after a change show smaller bursts."],
            ),
        ],
    ),
)

LOW_IOWAIT = Variant(
    id="low-iowait",
    when=Condition(statuses=["ok"]),
    understand=Understand(
        meaning=[
            "Little idle CPU time was counted as iowait.",
            "That is a good sign but not a guarantee: iowait only appears when a CPU has nothing else to do, so busy CPUs can hide storage waits.",
        ],
        measured=["cpu_iowait_percent.mean", "cpu_iowait_percent.p95"],
    ),
    learn=Learn(
        focus=[
            "iowait is accounted per CPU: a task waiting for storage can turn at most one CPU's "
            "idle time into iowait, so on a machine with many logical CPUs it shows as a small "
            "percentage. I/O pressure measures how long tasks were stalled on I/O instead.",
        ],
        terms=[IOWAIT, IO_PRESSURE],
        lessons=["iowait"],
    ),
    investigate=[
        Step(
            id="io-pressure",
            command=PSI_IO,
            why="If file access feels slow now, this measures stalled time directly, even while the CPUs are busy.",
            readings=[
                Reading(
                    if_you_see="Both lines close to 0.",
                    it_could_mean="Tasks are not stalling on I/O now.",
                ),
                Reading(
                    if_you_see="`some` above about 10.",
                    it_could_mean="Tasks are stalling on I/O now even though iowait was low. Something has changed since the window, or busy CPUs are hiding iowait.",
                    next="Investigate the last few minutes to capture it.",
                ),
            ],
        ),
    ],
    interpret=Interpret(limitations=[IOWAIT_NOT_A_DISK_METRIC]),
    resolve=Resolve(summary="Nothing to fix."),
)

CPU_IOWAIT = FindingGuide(
    rule_id="cpu.iowait",
    rule_versions=[1],
    version=1,
    statuses=["critical", "warning", "info", "ok", "unknown"],
    variants=[
        HIGH_IOWAIT,
        IOWAIT_BURSTS,
        LOW_IOWAIT,
        not_enough_data(
            what="iowait",
            judge="how much idle CPU time was counted as iowait",
            lesson="iowait",
            source="newer-metric",
            coverage_line="CPU time breakdown",
            system_step=CPU_TIME_REPORTED,
        ),
    ],
)

# --- cpu.time_split ----------------------------------------------------------------------

SPLIT_MEASURED = ["cpu_user_percent.mean", "cpu_system_percent.mean", "cpu_time.system_share"]
NICE_NOT_IN_USER = (
    "Processes running at a lowered priority are counted as nice time, which is not part of "
    "user time here, so a busy low-priority job can make the kernel share look larger than it is."
)
SPLIT_IS_AN_AVERAGE = "The split is an average over the window and the whole machine: it does not say which program caused the kernel time."

KERNEL_HEAVY = Variant(
    id="kernel-heavy",
    when=Condition(statuses=["info"], checks={"cpu_time.system_share": "met"}),
    understand=Understand(
        meaning=[
            "The CPUs were busy, and at least half of the busy time was spent in the kernel rather than in application code.",
            "Kernel time is work the kernel does for programs: system calls such as reading and writing files or sockets, managing memory, and switching between tasks. A large share is not a fault by itself, but it points away from the applications' own code.",
        ],
        measured=SPLIT_MEASURED,
    ),
    learn=Learn(
        focus=[
            "Busy CPU time splits into user time (application code) and system time (the kernel "
            "working for those applications). The rest is idle, iowait and, on a virtual machine, "
            "steal.",
            "Some kernel work is counted separately and is not in system time: hardware interrupts "
            "and much of network packet processing, shown as `%irq` and `%soft` in `mpstat`.",
        ],
        terms=[USER_TIME, SYSTEM_TIME, CONTEXT_SWITCH],
        lessons=["cpu-time-split", "cpu-utilisation"],
        related_findings=["cpu.utilisation", "memory.pressure", "disk.io_activity"],
    ),
    investigate=[
        Step(
            id="split-now",
            command=MPSTAT_SPLIT,
            why="Shows whether the kernel still takes a large share now, and whether interrupt handling (`%soft`) adds to it.",
            readings=[
                Reading(
                    if_you_see="`%sys` as large as `%usr` or larger, on a busy machine.",
                    it_could_mean="The kernel is still doing much of the work.",
                    next="Find which processes cause it.",
                ),
                Reading(
                    if_you_see="High `%soft`.",
                    it_could_mean="Deferred kernel work, most often network packet processing, takes a noticeable share. Heavy network traffic is a common source.",
                ),
                Reading(
                    if_you_see="`%usr` dominates, or the CPUs are mostly idle.",
                    it_could_mean="The kernel-heavy period is not happening now.",
                ),
            ],
        ),
        Step(
            id="which-process",
            command=PIDSTAT_SPLIT,
            why="Finds the processes whose work happens mostly in the kernel.",
            readings=[
                Reading(
                    if_you_see="One process with `%system` as high as its `%usr` or higher.",
                    it_could_mean="That process asks the kernel for a lot of work: many small reads and writes, frequent polling, or many network requests.",
                    next="Find out what it does and whether that is expected.",
                ),
                Reading(
                    if_you_see="Moderate `%system` spread over many processes.",
                    it_could_mean="The kernel time is general work for everybody, such as memory management or I/O, rather than one program.",
                ),
            ],
        ),
        Step(
            id="switches",
            command=VMSTAT_SWITCHES,
            why="Shows how often the CPUs switch between tasks (`cs`) and handle interrupts (`in`), two common sources of kernel time.",
            readings=[
                Reading(
                    if_you_see="`cs` much higher than when the machine is quiet, rising together with `sy`.",
                    it_could_mean="Many threads or processes are handing work back and forth, and switching between them costs kernel time.",
                ),
                Reading(
                    if_you_see="`cs` and `in` at their usual levels while `sy` is high.",
                    it_could_mean="The kernel time goes elsewhere: system calls doing real work, or memory management.",
                ),
            ],
        ),
    ],
    interpret=Interpret(
        hypotheses=[
            Hypothesis(
                statement="A program makes a very large number of small system calls, such as tiny reads and writes or frequent polling.",
                confirm=["That process shows high `%system` in `pidstat` while the kernel share is high."],
                rule_out=["No process has much `%system`."],
            ),
            Hypothesis(
                statement="Many threads or processes hand work to each other, causing frequent context switches.",
                confirm=["`vmstat` shows `cs` far above its quiet level while `sy` is high."],
                rule_out=["`cs` stays at its usual level."],
            ),
            Hypothesis(
                statement="Memory was short, and the kernel was busy reclaiming memory or handling page faults.",
                confirm=["The memory pressure or swap finding for the same window shows pressure or swap-in activity."],
                rule_out=["Both memory findings are OK for the window."],
            ),
            Hypothesis(
                statement="The kernel was processing heavy file or network I/O on behalf of programs.",
                confirm=["The disk activity finding shows a busy disk, or `mpstat` shows high `%soft` during heavy network traffic."],
                rule_out=["Disk activity was light and `%soft` stays low."],
            ),
        ],
        limitations=[SPLIT_IS_AN_AVERAGE, NICE_NOT_IN_USER],
    ),
    resolve=Resolve(
        summary=(
            "Usually nothing to fix: a kernel-heavy split tells you where the work happens. If the "
            "CPUs were also short of capacity, find which program drives the kernel work and why."
        ),
        actions=[
            Action(
                id="review-kernel-heavy-program",
                title="Review how a kernel-heavy program does its work",
                kind="advice",
                when="One program you identified spends most of its time in the kernel while the CPUs are short of capacity.",
                why_it_helps="Fewer, larger reads and writes, or polling less often, lower kernel time. That is a change for whoever maintains the program, not a system setting.",
                verify_commands=[PIDSTAT_SPLIT],
                verify=["Its `%system` is lower for the same work after the change."],
            ),
            Action(
                id="follow-memory-findings",
                title="If memory was short, follow the memory findings",
                kind="advice",
                when="The memory pressure or swap finding shows pressure in the same window.",
                why_it_helps="Reclaiming memory and handling page faults is kernel work. Relieving the memory shortage removes it, which no CPU change would.",
                verify=["A later investigation shows the memory findings OK and a lower kernel share."],
            ),
        ],
    ),
)

APPLICATION_HEAVY = Variant(
    id="application-heavy",
    when=Condition(statuses=["info"]),
    understand=Understand(
        meaning=[
            "The CPUs were busy, and most of the busy time went to application code (user time).",
            "The work is computation inside the programs themselves. Whether that is a problem depends on whether the CPUs had enough capacity, which the CPU usage and load findings show.",
        ],
        measured=SPLIT_MEASURED,
    ),
    learn=Learn(
        focus=[
            "When user time dominates, the kernel is not the bottleneck. Making things faster then "
            "means less work in the applications, spreading it over time, or more CPU capacity.",
        ],
        terms=[USER_TIME, SYSTEM_TIME],
        lessons=["cpu-time-split", "cpu-utilisation"],
        related_findings=["cpu.utilisation", "cpu.load"],
    ),
    investigate=[
        Step(
            id="which-process",
            command=PIDSTAT_SPLIT,
            why="Shows which programs account for the user time.",
            readings=[
                Reading(
                    if_you_see="One process with a high `%usr`.",
                    it_could_mean="It is the main consumer of CPU time now.",
                    next="Check whether that work is expected.",
                ),
                Reading(
                    if_you_see="User time spread over many processes.",
                    it_could_mean="The demand comes from the combined work of many programs.",
                ),
            ],
        ),
    ],
    interpret=Interpret(limitations=[SPLIT_IS_AN_AVERAGE]),
    resolve=Resolve(summary="Usually nothing to fix here. If the CPUs were short of capacity, the CPU usage finding covers what to do."),
)

SPLIT_NOT_BUSY = Variant(
    id="not-busy",
    when=Condition(statuses=["ok"]),
    understand=Understand(
        meaning=[
            "The CPUs were not busy enough in this window for the split between application and kernel time to matter.",
            "When most CPU time is idle, where the rest went makes no difference to performance.",
        ],
        measured=["cpu_user_percent.mean", "cpu_system_percent.mean"],
    ),
    learn=Learn(
        focus=[
            "Montra only interprets the split when the CPUs were busy for a noticeable part of the "
            "window. On a quiet machine, even a large kernel share is a small amount of work.",
        ],
        terms=[USER_TIME, SYSTEM_TIME],
        lessons=["cpu-time-split"],
    ),
    resolve=Resolve(summary="Nothing to fix."),
)

CPU_TIME_SPLIT = FindingGuide(
    rule_id="cpu.time_split",
    rule_versions=[1],
    version=1,
    statuses=["info", "ok", "unknown"],
    variants=[
        KERNEL_HEAVY,
        APPLICATION_HEAVY,
        SPLIT_NOT_BUSY,
        not_enough_data(
            what="CPU time breakdown",
            judge="how busy time was split between applications and the kernel",
            lesson="cpu-time-split",
            source="newer-metric",
            coverage_line="CPU time breakdown",
            system_step=CPU_TIME_REPORTED,
        ),
    ],
)

# --- cpu.steal ---------------------------------------------------------------------------

STEAL = Variant(
    id="hypervisor-steal",
    when=Condition(statuses=["warning", "critical"]),
    understand=Understand(
        meaning=[
            "This virtual machine regularly wanted to run on its CPUs while the hypervisor was running something else, such as other virtual machines on the same physical host, or was holding it back.",
            "That time is lost to this machine: everything runs more slowly although nothing inside it changed. The cause is outside the machine, so it cannot be fixed from inside.",
        ],
        measured=["cpu_steal_percent.mean", "cpu_steal_percent.p95", "cpu_steal_percent.max"],
    ),
    learn=Learn(
        focus=[
            "Steal is time a virtual CPU was ready to run but had to wait for a physical one. Only "
            "virtual machines have it; on physical hardware it is always 0.",
            "Montra counts steal as busy time in CPU usage, so high steal also raises the CPU usage "
            "finding without any extra work being done on this machine.",
        ],
        terms=[HYPERVISOR, NOISY_NEIGHBOUR],
        lessons=["cpu-steal", "cpu-utilisation"],
        related_findings=["cpu.utilisation", "cpu.load"],
    ),
    investigate=[
        Step(
            id="hypervisor",
            command=LSCPU_HYPERVISOR,
            why="Confirms that this is a virtual machine and names the hypervisor, which tells you who runs the physical host.",
            readings=[
                Reading(
                    if_you_see="A `Hypervisor vendor` line, such as KVM, VMware, Xen or Microsoft.",
                    it_could_mean="This is a virtual machine, and the stolen time goes to whatever else that host runs.",
                ),
                Reading(
                    if_you_see="No output.",
                    it_could_mean="No hypervisor was detected, so steal should not be possible here.",
                    next="Check that the agent runs on the machine you expect.",
                ),
            ],
        ),
        Step(
            id="steal-now",
            command=VMSTAT_STEAL,
            why="Shows whether time is still being taken now.",
            readings=[
                Reading(
                    if_you_see="`st` consistently above a few percent.",
                    it_could_mean="The machine is still losing CPU time to the hypervisor.",
                ),
                Reading(
                    if_you_see="`st` near 0.",
                    it_could_mean="Nothing is being taken now. Steal often comes and goes with what other guests are doing.",
                ),
            ],
        ),
        Step(
            id="steal-per-cpu",
            command=MPSTAT_STEAL,
            why="Shows steal for each virtual CPU separately.",
            readings=[
                Reading(
                    if_you_see="Similar `%steal` on every CPU.",
                    it_could_mean="The whole virtual machine is competing for the host's CPUs.",
                ),
                Reading(
                    if_you_see="`%steal` on only some CPUs.",
                    it_could_mean="Only those virtual CPUs were waiting, usually because only they had work to run at the time.",
                ),
            ],
        ),
    ],
    interpret=Interpret(
        hypotheses=[
            Hypothesis(
                statement="Other virtual machines on the same host were busy (noisy neighbours), on a host that shares its physical CPUs among more virtual CPUs than it has.",
                confirm=["Steal comes and goes regardless of this machine's own workload, or the provider's metrics show contention on the host."],
                rule_out=["Steal follows this machine's own usage exactly, which points to a limit on this machine instead."],
            ),
            Hypothesis(
                statement=(
                    "The instance type caps CPU time, for example a burstable cloud instance that used up its CPU credits. "
                    "Whether the guest sees that cap as steal depends on the provider and hypervisor: on some platforms it "
                    "does, on others the cap only shows as less CPU time, with no steal."
                ),
                confirm=["The provider's console shows the credit balance at or near zero during the window, and steal rose at the same time."],
                rule_out=[
                    "The instance type has no CPU credits or similar limits.",
                    "Steal stayed high while the provider's credit balance was well above zero.",
                ],
            ),
            Hypothesis(
                statement="The host was doing maintenance work, such as moving this virtual machine to another physical host.",
                confirm=["Steal is limited to one short period, and the provider reports maintenance at that time."],
                rule_out=["Steal recurs over several days."],
            ),
        ],
        limitations=[
            "Steal is measured from inside the virtual machine. It shows that time was lost, not which neighbour or limit took it.",
            "Not every hypervisor reports steal. Where it is not reported, contention shows up only as everything running more slowly.",
            "Steal is not the same as CPU throttling. A CPU limit on a container or cgroup is enforced by this machine's own kernel and never appears as steal; it shows in the cgroup's `cpu.stat` as `nr_throttled` and `throttled_usec`. A provider's CPU cap may or may not appear as steal, depending on the platform.",
            "Inside a container, the agent normally reads the CPU times of the kernel it shares, so steal describes the whole virtual machine the container runs on, not the container alone.",
        ],
    ),
    resolve=Resolve(
        summary=(
            "The fix is outside this machine. Confirm the steal is ongoing, then raise it with "
            "whoever runs the host. Reducing work here only lowers how much the machine notices; "
            "it does not return the time."
        ),
        actions=[
            Action(
                id="raise-with-host-owner",
                title="Raise the steal with whoever runs the host",
                kind="advice",
                when="Steal is ongoing or recurring, and the host is run by a cloud provider or another team.",
                why_it_helps="Only the host's owner can see which guests compete for its CPUs, and move them or this machine.",
                verify_commands=[VMSTAT_STEAL],
                verify=["`st` stays near 0 at times when it used to be high."],
            ),
            Action(
                id="check-instance-limits",
                title="Check the instance type's CPU limits",
                kind="advice",
                when="The machine is a burstable or shared-CPU instance type.",
                why_it_helps="Such instances get full CPU only while they have credits. Depending on the provider, running out shows as steal or only as slower work, so the provider's credit metrics are the reliable check. A type with dedicated CPUs, or a steadier demand, avoids the cap.",
                verify=["The provider's credit balance no longer reaches zero during busy periods, and the steal finding is OK in later investigations."],
            ),
            Action(
                id="move-or-resize",
                title="Move to another host or an instance with dedicated CPUs",
                kind="advice",
                when="Steal persists after raising it, and the workload needs predictable CPU time.",
                why_it_helps="A different host or dedicated CPUs removes the competition with other guests.",
                verify=["Investigate similar periods after the move: the steal finding is OK."],
            ),
        ],
    ),
)

NO_STEAL = Variant(
    id="no-steal",
    when=Condition(statuses=["ok"]),
    understand=Understand(
        meaning=[
            "Little or no CPU time was taken by a hypervisor during the window.",
            "On physical hardware steal is always 0. WSL2 never reports it, so a constant 0 there does not rule out competition with Windows for the CPUs.",
        ],
        measured=["cpu_steal_percent.mean", "cpu_steal_percent.max"],
    ),
    learn=Learn(
        focus=[
            "Steal only exists on virtual machines. Whether 0 means no contention or not measured "
            "depends on the hypervisor, which `lscpu` can tell you.",
        ],
        terms=[HYPERVISOR],
        lessons=["cpu-steal"],
    ),
    investigate=[
        Step(
            id="hypervisor",
            command=LSCPU_HYPERVISOR,
            why="Shows whether steal is possible on this machine at all.",
            readings=[
                Reading(
                    if_you_see="No output.",
                    it_could_mean="No hypervisor was detected. Steal stays at 0 on physical hardware, so there is nothing to watch.",
                ),
                Reading(
                    if_you_see="`Hypervisor vendor: Microsoft` on WSL2.",
                    it_could_mean="WSL2 does not report steal. If Linux feels slow while Windows is busy, that competition does not show up here.",
                ),
                Reading(
                    if_you_see="`KVM` or `Xen`.",
                    it_could_mean="Linux guests on these normally report steal (on KVM through a paravirtual steal-time feature that most hosts enable), so a low value most likely means little contention in this window.",
                ),
                Reading(
                    if_you_see="Another vendor, such as VMware.",
                    it_could_mean="Whether steal is reported depends on the hypervisor and its settings, so a constant 0 may mean not measured rather than no contention.",
                ),
            ],
        ),
    ],
    interpret=Interpret(limitations=["A low average can hide short periods of steal; the chart shows when they happened."]),
    resolve=Resolve(summary="Nothing to fix."),
)

CPU_STEAL = FindingGuide(
    rule_id="cpu.steal",
    rule_versions=[1],
    version=1,
    statuses=["critical", "warning", "ok", "unknown"],
    variants=[
        STEAL,
        NO_STEAL,
        not_enough_data(
            what="steal time",
            judge="whether a hypervisor took CPU time from this machine",
            lesson="cpu-steal",
            source="newer-metric",
            coverage_line="CPU time breakdown",
            system_step=CPU_TIME_REPORTED,
        ),
    ],
)

GUIDES = [CPU_UTILISATION, CPU_LOAD, CPU_IOWAIT, CPU_TIME_SPLIT, CPU_STEAL]
