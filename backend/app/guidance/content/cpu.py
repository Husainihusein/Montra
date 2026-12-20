"""Guidance for CPU findings."""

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
PGREP_AGENT = CommandRef(lesson="evidence-coverage", command="pgrep-agent")
UPTIME_SINCE = CommandRef(lesson="evidence-coverage", command="uptime-since")

RUNNABLE = TermRef(lesson="load-average", term="Runnable task")
D_STATE = TermRef(lesson="load-average", term="Uninterruptible sleep (D state)")
DECAYING = TermRef(lesson="load-average", term="Exponentially decaying average")
LOGICAL_CPU = TermRef(lesson="cpu-utilisation", term="Logical CPU")
IOWAIT = TermRef(lesson="iowait", term="iowait")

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
            Action(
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
            ),
            Action(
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
            ),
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

NOT_ENOUGH_LOAD_DATA = Variant(
    id="not-enough-data",
    when=Condition(statuses=["unknown"]),
    understand=Understand(
        meaning=[
            "Montra did not receive enough load readings in this window to judge it.",
            "This is neither a healthy result nor a confirmed problem: there is too little "
            "evidence. The evidence coverage finding shows how much data arrived.",
        ],
    ),
    learn=Learn(
        focus=[
            "Montra judges a metric only when it has at least 10 values covering at least half "
            "of the window, so that a handful of samples cannot decide a finding.",
        ],
        terms=[
            TermRef(lesson="evidence-coverage", term="Coverage"),
            TermRef(lesson="evidence-coverage", term="Gap"),
        ],
        lessons=["evidence-coverage"],
        related_findings=["evidence.coverage"],
    ),
    investigate=[
        Step(
            id="agent-running",
            command=PGREP_AGENT,
            why="Checks whether the agent is running now.",
            readings=[
                Reading(
                    if_you_see="Exactly one line.",
                    it_could_mean="The agent is running now. It may have stopped, or the machine may have been off, during the window.",
                    next="Check when the machine last started.",
                ),
                Reading(
                    if_you_see="No output.",
                    it_could_mean="The agent is not running, so no new samples are arriving.",
                ),
            ],
        ),
        Step(
            id="last-boot",
            command=UPTIME_SINCE,
            why="Shows when the machine last started. A restart inside the window explains missing samples.",
            readings=[
                Reading(
                    if_you_see="A start time inside the investigated window.",
                    it_could_mean="The machine restarted during the window, so samples are missing for that time.",
                ),
                Reading(
                    if_you_see="A start time well before the window.",
                    it_could_mean="The machine was up. The gap more likely came from the agent or from its connection to Montra.",
                ),
            ],
        ),
    ],
    interpret=Interpret(
        hypotheses=[
            Hypothesis(
                statement="The agent was not running for part of the window.",
                confirm=["The evidence coverage finding shows a gap during the window, and the machine was up at the time."],
                rule_out=["The evidence coverage finding shows samples throughout the window."],
            ),
            Hypothesis(
                statement="The machine was off or restarting during the window.",
                confirm=["`uptime -s` shows a start time inside the window."],
                rule_out=["The machine started well before the window."],
            ),
        ],
        limitations=["These commands show the agent and machine as they are now, not during the window."],
    ),
    resolve=Resolve(
        summary="There is nothing to fix on the machine based on this finding. Get the evidence flowing, then investigate again.",
        actions=[
            Action(
                id="restore-evidence",
                title="Get samples flowing again, then investigate again",
                kind="advice",
                when="The agent is not running, or was stopped during the window.",
                why_it_helps="Montra can only judge load from samples it received. The finding can be evaluated once enough samples cover a window.",
                verify_commands=[PGREP_AGENT],
                verify=["Investigate a window that starts after the agent was running again: the evidence coverage finding should be OK."],
            ),
        ],
    ),
)

CPU_LOAD = FindingGuide(
    rule_id="cpu.load",
    rule_versions=[1],
    version=1,
    statuses=["critical", "warning", "ok", "unknown"],
    variants=[CPU_CONTENTION, WAITING_NOT_COMPUTING, HIGH_LOAD, LOAD_OK, CORE_COUNT_MISSING, NOT_ENOUGH_LOAD_DATA],
)

GUIDES = [CPU_LOAD]
