"""Guidance for memory findings: memory pressure and swap.

The two rules separate questions that are easy to mix up. Memory pressure asks whether little
memory was available, which Montra measures from available memory, so most page cache that
Linux can reclaim does not count as used. Swap asks whether memory was being read back from
swap: swap merely occupied by idle pages slows nothing, while swap activity can. Neither rule
sees OOM kills or container memory limits directly, so the guidance shows where to look for them.
"""

from app.guidance.content.evidence import (
    AGENT_RUNNING_STEP,
    COMMANDS_SHOW_NOW,
    COVERAGE,
    INVESTIGATE_AGAIN,
    NOTHING_TO_FIX,
    VMSTAT_OVERVIEW,
    not_enough_data,
)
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

UNKNOWN = ["unknown"]

FREE = CommandRef(lesson="linux-memory", command="free-human")
PSI_MEMORY = CommandRef(lesson="linux-memory", command="psi-memory")
PS_TOP_MEMORY = CommandRef(lesson="linux-memory", command="ps-top-memory")
OOM_KILLS = CommandRef(lesson="linux-memory", command="oom-kill-count")
CGROUP_LIMIT = CommandRef(lesson="linux-memory", command="cgroup-memory-limit")
CGROUP_EVENTS = CommandRef(lesson="linux-memory", command="cgroup-memory-events")
CGROUP_STAT = CommandRef(lesson="linux-memory", command="cgroup-memory-stat")
SWAPON = CommandRef(lesson="swap", command="swapon-show")
VMSTAT_SWAP = CommandRef(lesson="swap", command="vmstat-swap")

PAGE_CACHE = TermRef(lesson="linux-memory", term="Page cache")
AVAILABLE = TermRef(lesson="linux-memory", term="Available memory")
OOM_KILLER = TermRef(lesson="linux-memory", term="OOM killer")
OOM_SCORE = TermRef(lesson="linux-memory", term="OOM score")
SWAP_IN = TermRef(lesson="swap", term="Swap-in")
MAJOR_FAULT = TermRef(lesson="swap", term="Major page fault")
THRASHING = TermRef(lesson="swap", term="Thrashing")
ZRAM = TermRef(lesson="swap", term="zram")
PSI = TermRef(lesson="cpu-utilisation", term="Pressure stall information (PSI)")
SUSTAINED = TermRef(lesson="reading-findings", term="Sustained")

PRESSURE_MEASURED = [
    "memory_usage_percent.mean",
    "memory_usage_percent.max",
    "memory_available_gb.min",
    "memory_usage_percent.fraction_at_or_above_80",
]
SWAP_ACTIVITY_MEASURED = [
    "swap_in_mb_s.mean",
    "swap_in_mb_s.max",
    "swap_in_mb_s.fraction_at_or_above_0.1",
    "swap_out_mb_s.mean",
]

# --- Shared explanations -------------------------------------------------------------------

USED_VS_AVAILABLE = (
    "Montra's memory usage is the share of memory that is not available: total minus available, "
    "divided by total. Free memory is not the measure. Linux fills spare memory with page cache, "
    "and the kernel's estimate of available memory includes much of the cache it could reclaim, "
    "so a machine with almost no free memory can still have plenty available. Not all cache "
    "counts as available: some is kept back, and shared memory and tmpfs files cannot be "
    "dropped."
)
CONTAINER_SEES_HOST = (
    "Inside a container, the agent normally reads the memory of the whole host or virtual "
    "machine, not the container's own limit. A container can run out of memory at its limit "
    "while this finding shows plenty available, and the reverse."
)
WSL2_VM_MEMORY = (
    "On WSL2 the numbers describe the WSL2 virtual machine, which gets a share of Windows' memory "
    "(set with `memory=` in .wslconfig), not Windows as a whole."
)
OOM_NOT_RECORDED = (
    "Montra does not record OOM kills. A kill frees memory at once, so the chart may show usage "
    "dropping right after a peak. The kernel log says whether and when a process was ended; the "
    "OOM kill count only says whether any kill happened since boot."
)
SAMPLED_MEMORY = (
    "Memory is read once per sample, about every six seconds, so a spike shorter than that, "
    "including one that ended in an OOM kill, can fall between samples."
)
PROCESS_LIST_IS_NOW = (
    "Process lists show the machine as it is now. A process that used the memory during the "
    "window and has since exited or been killed will not appear."
)
ALLOCATED_IS_NOT_ACTIVE = (
    "Swap in use is not swapping: pages can sit in swap for days without slowing anything. "
    "Activity is what costs. Swap-in stalls the program that needs a page until it is read back. "
    "Swap-out and the reclaim around it use disk bandwidth and CPU time, and under heavy pressure "
    "they can stall programs too."
)
ZRAM_NOTE = (
    "If swap is zram, swapping costs CPU time to compress pages instead of disk I/O, but programs "
    "still wait for every page read back."
)

# --- Shared steps ----------------------------------------------------------------------------

AVAILABLE_NOW = Step(
    id="available-now",
    command=FREE,
    why="Shows how much memory is available now, next to the free and cached memory that are often mistaken for it.",
    readings=[
        Reading(
            if_you_see="`available` is a small share of `total`, and `buff/cache` is small too.",
            it_could_mean="Memory is short now: there is little cache left to reclaim, so programs are using most of it.",
            next="Find which processes hold the memory.",
        ),
        Reading(
            if_you_see="`free` is small but `available` is large.",
            it_could_mean="Memory is mostly cache that can be reclaimed. Whatever happened in the window has eased.",
        ),
        Reading(
            if_you_see="You are in a container and `total` is much larger than the container's limit.",
            it_could_mean="`free` shows the host, not the container. The container's own limit decides when it runs out.",
            next="Check the container's limit and usage.",
        ),
    ],
)

PRESSURE_NOW = Step(
    id="pressure-now",
    command=PSI_MEMORY,
    why="Measures whether tasks are stalling for memory right now, which high usage alone cannot tell.",
    readings=[
        Reading(
            if_you_see="`some` above a few percent, and `full` above 0.",
            it_could_mean="Tasks are losing time to memory reclaim, swap-in or re-reading dropped cache now.",
            next="Find which processes hold the memory.",
        ),
        Reading(
            if_you_see="Both lines near 0, while `free -h` shows little available.",
            it_could_mean="Memory is full but not yet causing stalls. Pressure starts when demand grows further.",
        ),
    ],
)

LARGEST_PROCESSES = Step(
    id="largest-processes",
    command=PS_TOP_MEMORY,
    why="Shows which processes hold the most memory now. Run it more than once, minutes apart, to see what is growing.",
    readings=[
        Reading(
            if_you_see="One process far larger than the rest, or larger each time you check.",
            it_could_mean="It is the main consumer. Steady growth can mean a leak, or a cache inside the program that has no limit.",
            next="Check whether its size is expected for its workload.",
        ),
        Reading(
            if_you_see="Many processes of similar size, such as worker processes.",
            it_could_mean="The memory is spread over the workload rather than one program. The number of workers matters more than any one of them.",
        ),
    ],
)

OOM_KILLS_SINCE_BOOT = Step(
    id="oom-kills",
    command=OOM_KILLS,
    why="Shows whether the kernel has had to end processes for lack of memory since the machine started.",
    readings=[
        Reading(
            if_you_see="A number above 0.",
            it_could_mean="At least one process was killed at some point since boot. The count is a running total for the whole system, with no times or process names, so it cannot say whether a kill happened in the window. The kernel log, such as `journalctl -k` or `dmesg`, has the time and process of each kill.",
        ),
        Reading(
            if_you_see="0.",
            it_could_mean="No OOM kill has happened since boot, so memory has never run out completely. Pressure can still slow programs without any kill.",
        ),
    ],
)

CONTAINER_LIMIT = Step(
    id="container-limit",
    command=CGROUP_LIMIT,
    why="Inside a container, shows the container's own memory limit and usage, which decide when it runs out, whatever the host has.",
    readings=[
        Reading(
            if_you_see="Two numbers, the second close to the first.",
            it_could_mean="The container is at its limit. Its processes are reclaimed or killed at that point, even if the host has memory to spare.",
            next="Check the container's memory events.",
        ),
        Reading(
            if_you_see="`max` on the first line.",
            it_could_mean="This cgroup has no limit of its own, so the host's or virtual machine's memory is what counts.",
        ),
        Reading(
            if_you_see="No such file or directory.",
            it_could_mean="You are on the host itself, outside any limited cgroup, or the system uses cgroup v1. The host's memory is what counts.",
        ),
    ],
)

CONTAINER_EVENTS = Step(
    id="container-events",
    command=CGROUP_EVENTS,
    why="Shows whether the container keeps hitting its limit and whether processes in it were killed, which the host's numbers do not show.",
    readings=[
        Reading(
            if_you_see="`oom_kill` above 0.",
            it_could_mean="The container's own limit caused kills. The machine as a whole may never have run short.",
        ),
        Reading(
            if_you_see="`max` growing between runs, with `oom_kill` unchanged.",
            it_could_mean="The container reaches its limit and the kernel reclaims memory inside it. Its processes slow down while that happens.",
        ),
        Reading(
            if_you_see="All counters at 0.",
            it_could_mean="The container has not hit its limit. If memory is short, it is short for the whole machine.",
        ),
    ],
)

WHAT_THE_MEMORY_IS = Step(
    id="what-the-memory-is",
    command=CGROUP_STAT,
    why="Splits usage into program memory and file cache, so you can tell whether there is cache left to reclaim.",
    readings=[
        Reading(
            if_you_see="`anon` makes up most of the usage and `inactive_file` is small.",
            it_could_mean="The programs need the memory themselves. Cache has already been squeezed, so more demand leads to swapping or kills.",
        ),
        Reading(
            if_you_see="Large `file` and `inactive_file`.",
            it_could_mean="Much of the usage is cache the kernel can drop when programs need it.",
        ),
    ],
)

SWAP_IN_NOW = Step(
    id="swap-in-now",
    command=VMSTAT_SWAP,
    why="Shows whether pages are being read back from swap right now, second by second.",
    readings=[
        Reading(
            if_you_see="`si` above 0 in most lines.",
            it_could_mean="Programs are waiting for pages from swap now.",
            next="Find which processes hold the memory.",
        ),
        Reading(
            if_you_see="`si` at 0, `so` above 0.",
            it_could_mean="The kernel is moving pages out to make room. Light swap-out rarely slows programs, but heavy swap-out competes for the disk and is part of reclaim, which can stall programs when pressure is high.",
        ),
        Reading(
            if_you_see="`si` and `so` at 0.",
            it_could_mean="No swapping now. Compare with the time of the window: this output cannot show what happened then.",
        ),
    ],
)

SWAP_DEVICES = Step(
    id="swap-devices",
    command=SWAPON,
    why="Shows where swap lives and how full it is, which decides how costly swapping is.",
    readings=[
        Reading(
            if_you_see="A `zram` device.",
            it_could_mean="Swap is compressed in memory: swapping costs CPU time rather than disk reads.",
        ),
        Reading(
            if_you_see="A file or partition with `USED` close to `SIZE`.",
            it_could_mean="Swap is nearly full. If memory keeps growing, the OOM killer is the next step.",
        ),
        Reading(
            if_you_see="No output.",
            it_could_mean="No swap is configured now. If the finding showed swap, it has been turned off since the window.",
        ),
    ],
)

# --- Shared hypotheses -----------------------------------------------------------------------

DEMAND_GREW = Hypothesis(
    statement="The workload needs more memory than the machine has: more users, more data, or more programs running at once.",
    confirm=["The largest processes are the expected services, at sizes that match their workload, and usage has grown over days or weeks."],
    rule_out=["Usage is high only during one recurring job, or one process far outgrows what it should need."],
)
LEAK = Hypothesis(
    statement="One program keeps growing, for example a memory leak or a cache inside the program with no limit.",
    confirm=["The same process is larger each time `ps` is run, and restarting it brings memory usage back down."],
    rule_out=["The largest processes stay at the same size across several checks."],
)
ONE_JOB = Hypothesis(
    statement="A memory-hungry job ran during the window, such as a build, a backup, a batch import or a report.",
    confirm=["The high usage on the chart lines up with when a known job runs."],
    rule_out=["Memory stays high outside the job's times as well."],
)
CONTAINER_LIMIT_HIT = Hypothesis(
    statement="The agent runs in a container, and the container's own limit, not the host's memory, is what ran short.",
    confirm=["Inside the container, memory.current is close to memory.max, or memory.events shows `max` or `oom_kill` growing."],
    rule_out=["The agent runs on the host itself, or memory.max is `max`."],
)

# --- Shared actions ------------------------------------------------------------------------

FIND_CONSUMERS = Action(
    id="find-memory-consumers",
    title="Identify what holds the memory before changing anything",
    kind="advice",
    when="Before any other change.",
    why_it_helps="Whether the memory belongs to one growing program, a recurring job or the normal workload decides which remedy fits.",
    verify_commands=[PS_TOP_MEMORY, FREE],
    verify=["You can name the processes that hold most of the memory and say whether their size is expected."],
)

RESTART_LEAKING_SERVICE = Action(
    id="restart-leaking-service",
    title="Restart a service that is confirmed to be leaking memory",
    kind="disruptive",
    when="One service grows steadily without a matching growth in its work, and you need memory back before the leak is fixed.",
    why_it_helps="A restart returns the leaked memory at once. It buys time; it does not fix the leak.",
    prerequisites=[
        "Confirm the growth over several checks with `ps`, so you are not restarting a service that is simply busy.",
        "Use the service manager or the program's own restart, so it shuts down cleanly.",
        "Agree the timing with whoever depends on the service; it is unavailable while it restarts.",
    ],
    risks=[
        "Requests in progress fail, and work that was not saved can be lost.",
        "Restarting the wrong process can take down something else that depends on it.",
    ],
    side_effects=[
        "The service starts with empty caches, so it can be slower for a while.",
        "If the leak is not fixed, memory grows again at the same rate.",
    ],
    verify_commands=[PS_TOP_MEMORY, FREE],
    verify=["After the restart the process is much smaller, and later investigations show memory usage back to its usual level."],
)

REDUCE_DEMAND = Action(
    id="reduce-memory-demand",
    title="Run less at once, or move memory-hungry work elsewhere",
    kind="advice",
    when="The memory is used by expected work, such as too many workers, several large services on one machine, or a job that overlaps with busy hours.",
    why_it_helps="Fewer processes competing for the same memory leaves room for the page cache and avoids swapping.",
    verify=["Investigate the same time of day afterwards: memory usage stays below the warning level."],
)

ADD_MEMORY = Action(
    id="add-memory",
    title="Give the machine or container more memory",
    kind="advice",
    when="Normal, expected work needs more memory than the machine or container has, and the demand will not shrink.",
    why_it_helps="More memory, or a higher container limit, is the lasting fix when the workload genuinely needs it.",
    prerequisites=[
        "Check that the memory is used by expected work and not a leak, which would fill any amount given to it.",
        "On a container, find out who sets its limit, for example a compose file, an orchestrator or the platform.",
    ],
    risks=[
        "Raising a container's limit lets it take memory other containers on the same host may need.",
        "On WSL2, a larger `memory=` in .wslconfig leaves less for Windows, and applying it needs `wsl --shutdown`, which stops every running distribution.",
    ],
    side_effects=["Resizing a virtual machine or changing a container's limit usually means restarting it."],
    verify=["Later investigations under the same workload show memory usage below the warning level and no swap-in."],
)

# --- memory.pressure -------------------------------------------------------------------------

PRESSURE_WITH_SWAPPING = Variant(
    id="pressure-with-swapping",
    when=Condition(statuses=["critical"]),
    understand=Understand(
        meaning=[
            "Almost no memory was available for most of the window, and the kernel was reading pages back from swap at the same time.",
            "Both together are what genuine memory pressure looks like: programs were waiting for memory, not just using a lot of it.",
        ],
        measured=PRESSURE_MEASURED,
    ),
    learn=Learn(
        focus=[
            USED_VS_AVAILABLE,
            "When available memory runs out, the kernel first reclaims cache, then moves idle "
            "program memory to swap. Reading those pages back is what makes programs stall. If "
            "even that is not enough, the OOM killer ends a process.",
            "The swap finding for the same window has the swap-in rates behind this finding.",
        ],
        terms=[AVAILABLE, PAGE_CACHE, SWAP_IN, OOM_KILLER],
        lessons=["linux-memory", "swap"],
        related_findings=["memory.swap", "cpu.iowait", "disk.io_activity"],
    ),
    investigate=[AVAILABLE_NOW, PRESSURE_NOW, LARGEST_PROCESSES, OOM_KILLS_SINCE_BOOT, CONTAINER_LIMIT],
    interpret=Interpret(
        hypotheses=[DEMAND_GREW, LEAK, ONE_JOB, CONTAINER_LIMIT_HIT],
        limitations=[PROCESS_LIST_IS_NOW, OOM_NOT_RECORDED, CONTAINER_SEES_HOST, WSL2_VM_MEMORY],
    ),
    resolve=Resolve(
        summary=(
            "Programs were slowed by memory shortage. Find out what holds the memory first: the "
            "remedy for a leak, a recurring job and a workload that has outgrown the machine is "
            "different. Adding swap or changing swappiness does not make more memory available."
        ),
        actions=[FIND_CONSUMERS, RESTART_LEAKING_SERVICE, REDUCE_DEMAND, ADD_MEMORY],
    ),
)

HIGH_USAGE_SWAPPING = Variant(
    id="high-usage-swapping",
    when=Condition(statuses=["warning"], checks={"swap_in.active_fraction": "met"}),
    understand=Understand(
        meaning=[
            "Memory usage stayed high, and the kernel was reading pages back from swap regularly.",
            "Usage stayed below the critical level, but the swap-in shows memory is already tight enough to make programs wait now and then.",
        ],
        measured=PRESSURE_MEASURED,
    ),
    learn=Learn(
        focus=[
            USED_VS_AVAILABLE,
            "Swap-in with some memory still available is possible: the kernel balances dropping "
            "cache against swapping, and pages swapped out earlier have to come back when they are "
            "used again.",
        ],
        terms=[AVAILABLE, SWAP_IN, MAJOR_FAULT],
        lessons=["linux-memory", "swap"],
        related_findings=["memory.swap"],
    ),
    investigate=[AVAILABLE_NOW, PRESSURE_NOW, SWAP_IN_NOW, LARGEST_PROCESSES, CONTAINER_LIMIT],
    interpret=Interpret(
        hypotheses=[DEMAND_GREW, LEAK, ONE_JOB, CONTAINER_LIMIT_HIT],
        limitations=[PROCESS_LIST_IS_NOW, CONTAINER_SEES_HOST, WSL2_VM_MEMORY],
    ),
    resolve=Resolve(
        summary=(
            "Memory is tight and starting to slow programs down. Find what holds it before it gets "
            "worse; the remedy depends on whether it is one program, one job or the workload."
        ),
        actions=[FIND_CONSUMERS, RESTART_LEAKING_SERVICE, REDUCE_DEMAND, ADD_MEMORY],
    ),
)

HIGH_USAGE_SWAP_UNKNOWN = Variant(
    id="high-usage-swap-unknown",
    when=Condition(statuses=["warning"], checks={"swap_in.active_fraction": "not_evaluated"}),
    understand=Understand(
        meaning=[
            "Memory usage stayed high, but Montra had no swap activity readings to tell whether programs were waiting for memory.",
            "So this is judged on usage alone. It could be harmless full use of memory, or the start of genuine pressure.",
        ],
        measured=PRESSURE_MEASURED,
    ),
    learn=Learn(
        focus=[
            USED_VS_AVAILABLE,
            "High usage says memory was nearly all in use, not that programs were slowed. Swap-in "
            "or memory pressure (PSI) is what shows the slowdown, and this finding has neither.",
        ],
        terms=[AVAILABLE, PSI, SWAP_IN],
        lessons=["linux-memory", "evidence-coverage"],
        related_findings=["memory.swap", "evidence.coverage"],
    ),
    investigate=[AVAILABLE_NOW, PRESSURE_NOW, SWAP_IN_NOW, LARGEST_PROCESSES],
    interpret=Interpret(
        hypotheses=[
            DEMAND_GREW,
            LEAK,
            Hypothesis(
                statement="The swap activity readings were missing, for example from an older agent, so a swapping episode would not have been seen.",
                confirm=["The swap finding for the same window is unknown, or the swap activity line of Coverage per metric is low."],
                rule_out=["The swap finding for the same window judged swap activity."],
            ),
        ],
        limitations=[PROCESS_LIST_IS_NOW, CONTAINER_SEES_HOST, COMMANDS_SHOW_NOW],
    ),
    resolve=Resolve(
        summary=(
            "Check whether memory is causing stalls now, and restore swap activity readings so the "
            "next investigation can tell full from overloaded."
        ),
        actions=[FIND_CONSUMERS, REDUCE_DEMAND, ADD_MEMORY],
    ),
)

HIGH_USAGE = Variant(
    id="high-usage",
    when=Condition(statuses=["warning"]),
    understand=Understand(
        meaning=[
            "Memory usage stayed high for most of the window, but the kernel was not regularly reading pages back from swap.",
            "Memory was nearly all in use, but without regular swap-in there is no sign in this finding that programs were waiting for it. Little room was left for new work or a sudden increase.",
        ],
        measured=PRESSURE_MEASURED,
    ),
    learn=Learn(
        focus=[
            USED_VS_AVAILABLE,
            "Without swap-in, high usage most likely means full rather than overloaded, though "
            "reclaim can still stall programs, for example when dropped file cache has to be read "
            "again; memory pressure shows whether it does. The risk is what happens next: a further "
            "increase leads to swapping or, without swap, straight to the OOM killer.",
            "If usage stayed at or above the critical level, very little was left: a short spike "
            "between samples could have ended in an OOM kill.",
        ],
        terms=[AVAILABLE, PAGE_CACHE, OOM_KILLER, SUSTAINED],
        lessons=["linux-memory", "swap"],
        related_findings=["memory.swap"],
    ),
    investigate=[AVAILABLE_NOW, PRESSURE_NOW, LARGEST_PROCESSES, OOM_KILLS_SINCE_BOOT, CONTAINER_LIMIT],
    interpret=Interpret(
        hypotheses=[DEMAND_GREW, LEAK, ONE_JOB, CONTAINER_LIMIT_HIT],
        limitations=[PROCESS_LIST_IS_NOW, SAMPLED_MEMORY, CONTAINER_SEES_HOST, WSL2_VM_MEMORY],
    ),
    resolve=Resolve(
        summary=(
            "There is no sign of swapping yet, so there is time to find out what holds the memory "
            "and whether it keeps growing. Check memory pressure to be sure nothing is stalling."
        ),
        actions=[FIND_CONSUMERS, RESTART_LEAKING_SERVICE, REDUCE_DEMAND, ADD_MEMORY],
    ),
)

AVAILABLE_BUT_SWAPPING = Variant(
    id="available-but-swapping",
    when=Condition(statuses=["ok"], checks={"swap_in.active_fraction": "met"}),
    understand=Understand(
        meaning=[
            "Plenty of memory was available, yet pages were being read back from swap regularly.",
            "That does not fit a machine-wide shortage. More likely, memory was short somewhere this finding cannot see, or pages swapped out earlier were coming back.",
        ],
        measured=["memory_usage_percent.mean", "memory_usage_percent.max", "memory_available_gb.min"],
    ),
    learn=Learn(
        focus=[
            "This finding judges the whole machine. A container or other cgroup with its own limit "
            "swaps when it reaches that limit, even while the machine has memory to spare.",
            "Pages moved to swap during an earlier shortage stay there until used. When a program "
            "touches them again, they are read back, even after the shortage has passed.",
        ],
        terms=[AVAILABLE, SWAP_IN],
        lessons=["linux-memory", "swap"],
        related_findings=["memory.swap"],
    ),
    investigate=[SWAP_IN_NOW, CONTAINER_LIMIT, CONTAINER_EVENTS, WHAT_THE_MEMORY_IS, LARGEST_PROCESSES],
    interpret=Interpret(
        hypotheses=[
            Hypothesis(
                statement="A container or service with its own memory limit was at that limit and swapping, while the machine as a whole was not.",
                confirm=["memory.events for that container shows `max` growing, or its memory.current is close to memory.max."],
                rule_out=["No process on the machine runs under a memory limit."],
            ),
            Hypothesis(
                statement="Memory was short before the window, and programs were reading their swapped-out pages back as they used them again.",
                confirm=["An earlier investigation shows high memory usage or swap-out, and swap-in falls off over time."],
                rule_out=["Swap-in continues at the same rate for hours with memory available."],
            ),
        ],
        limitations=[CONTAINER_SEES_HOST, COMMANDS_SHOW_NOW],
    ),
    resolve=Resolve(summary="No machine-wide shortage to fix. If swap-in continues, find the cgroup or program it comes from."),
)

MEMORY_AVAILABLE = Variant(
    id="memory-available",
    when=Condition(statuses=["ok"]),
    understand=Understand(
        meaning=[
            "Plenty of memory stayed available throughout the window.",
            "Low free memory in `free -h` would not change that, because most reclaimable cache is counted as available.",
        ],
        measured=["memory_usage_percent.mean", "memory_usage_percent.max", "memory_available_gb.min"],
    ),
    learn=Learn(
        focus=[USED_VS_AVAILABLE],
        terms=[AVAILABLE, PAGE_CACHE],
        lessons=["linux-memory"],
    ),
    investigate=[CONTAINER_LIMIT],
    interpret=Interpret(limitations=[CONTAINER_SEES_HOST, SAMPLED_MEMORY]),
    resolve=Resolve(summary="Nothing to fix."),
)

MEMORY_PRESSURE = FindingGuide(
    rule_id="memory.pressure",
    rule_versions=[1],
    version=1,
    statuses=["critical", "warning", "ok", "unknown"],
    variants=[
        PRESSURE_WITH_SWAPPING,
        HIGH_USAGE_SWAPPING,
        HIGH_USAGE_SWAP_UNKNOWN,
        HIGH_USAGE,
        AVAILABLE_BUT_SWAPPING,
        MEMORY_AVAILABLE,
        not_enough_data(
            what="memory usage",
            judge="whether memory was running short",
            lesson="linux-memory",
            source="every-snapshot",
        ),
    ],
)

# --- memory.swap -----------------------------------------------------------------------------

SWAP_COMES_FROM = (
    "Swap-in and swap-out rates come from kernel counters of pages moved, so they are exact over "
    "each interval. They do not say which program the pages belonged to."
)

HEAVY_SWAPPING = Variant(
    id="heavy-swapping",
    when=Condition(statuses=["critical"]),
    understand=Understand(
        meaning=[
            "Pages were read back from swap constantly: the average rate over the window was at or above the critical level.",
            "Every page read back is a program stopped until it arrives. At this rate the machine was most likely thrashing, spending its time moving memory instead of working.",
        ],
        measured=SWAP_ACTIVITY_MEASURED,
    ),
    learn=Learn(
        focus=[
            ALLOCATED_IS_NOT_ACTIVE + " This finding is about swap-in, the clearest sign that programs are waiting.",
            "Swap-in and swap-out together, window after window, means memory is being pushed out "
            "and pulled back repeatedly. The memory pressure finding shows whether available memory "
            "was low at the same time.",
        ],
        terms=[SWAP_IN, THRASHING, MAJOR_FAULT],
        lessons=["swap", "linux-memory"],
        related_findings=["memory.pressure", "cpu.iowait", "disk.io_activity"],
    ),
    investigate=[SWAP_IN_NOW, PRESSURE_NOW, LARGEST_PROCESSES, SWAP_DEVICES, CONTAINER_EVENTS],
    interpret=Interpret(
        hypotheses=[
            Hypothesis(
                statement="The machine needs more memory than it has for its normal workload.",
                confirm=["The memory pressure finding for the same window shows sustained high usage, and the largest processes are the expected services."],
                rule_out=["The memory pressure finding shows plenty of memory available."],
            ),
            LEAK,
            CONTAINER_LIMIT_HIT,
            Hypothesis(
                statement="A recurring job pushed the rest of the workload out to swap, and it was being read back afterwards.",
                confirm=["Swap-out on the chart rises during a known job, and swap-in follows it."],
                rule_out=["Swapping continues at the same rate outside the job's times."],
            ),
        ],
        limitations=[SWAP_COMES_FROM, ZRAM_NOTE, PROCESS_LIST_IS_NOW],
    ),
    resolve=Resolve(
        summary=(
            "The fix is about memory, not swap. More or faster swap, or a lower swappiness, only "
            "changes where the waiting happens. Reduce what is using memory or provide more of it."
        ),
        actions=[FIND_CONSUMERS, RESTART_LEAKING_SERVICE, REDUCE_DEMAND, ADD_MEMORY],
    ),
)

ONGOING_SWAP_IN = Variant(
    id="ongoing-swap-in",
    when=Condition(statuses=["warning"]),
    understand=Understand(
        meaning=[
            "The kernel kept reading pages back from swap in a large share of the samples, though at a lower average rate than heavy swapping.",
            "Programs were waiting for memory now and then. It is a sign memory is tight, not yet a machine that is thrashing.",
        ],
        measured=SWAP_ACTIVITY_MEASURED,
    ),
    learn=Learn(
        focus=[
            ALLOCATED_IS_NOT_ACTIVE,
            "Regular swap-in means pages are needed soon after being moved out: the memory the "
            "workload actively uses no longer fits.",
        ],
        terms=[SWAP_IN, MAJOR_FAULT],
        lessons=["swap", "linux-memory"],
        related_findings=["memory.pressure"],
    ),
    investigate=[SWAP_IN_NOW, PRESSURE_NOW, LARGEST_PROCESSES, CONTAINER_EVENTS],
    interpret=Interpret(
        hypotheses=[
            Hypothesis(
                statement="The memory the workload actively uses is slightly more than the machine has.",
                confirm=["The memory pressure finding shows high usage in the same window."],
                rule_out=["The memory pressure finding shows plenty available."],
            ),
            CONTAINER_LIMIT_HIT,
            Hypothesis(
                statement="Pages swapped out during an earlier shortage were being read back as programs used them again.",
                confirm=["An earlier investigation shows memory pressure, and swap-in declines over this window."],
                rule_out=["Swap-in stays steady over several windows."],
            ),
        ],
        limitations=[SWAP_COMES_FROM, ZRAM_NOTE],
    ),
    resolve=Resolve(
        summary="Find out which programs hold the memory before it becomes heavy swapping.",
        actions=[FIND_CONSUMERS, REDUCE_DEMAND, ADD_MEMORY],
    ),
)

NO_SWAP = Variant(
    id="no-swap-configured",
    when=Condition(statuses=["info"], checks={"swap_total.configured": "not_met"}),
    understand=Understand(
        meaning=[
            "This machine has no swap space.",
            "That is a choice, not a fault. It avoids slow swapping, but when memory runs out the OOM killer acts without the buffer swap would give.",
        ],
        measured=["swap_total_gb.latest"],
    ),
    learn=Learn(
        focus=[
            "Without swap, idle program memory cannot be moved out, so the page cache is squeezed "
            "harder under pressure and the OOM killer acts sooner.",
            "Containers, Kubernetes nodes and some cloud images run without swap on purpose. On "
            "WSL2, swap exists by default unless `swap=0` is set in .wslconfig.",
        ],
        terms=[OOM_KILLER, OOM_SCORE],
        lessons=["swap", "linux-memory"],
        related_findings=["memory.pressure"],
    ),
    investigate=[SWAP_DEVICES, OOM_KILLS_SINCE_BOOT],
    interpret=Interpret(
        hypotheses=[
            Hypothesis(
                statement="Swap was left out on purpose, as is common for containers, Kubernetes nodes and some cloud images.",
                confirm=["The machine's setup or its owner says so."],
                rule_out=["Swap is expected on this machine and was removed or failed to activate."],
            ),
        ],
        limitations=["Montra sees the agent's environment. Inside a container that shows the host's swap, which may differ from what the container can use."],
    ),
    resolve=Resolve(
        summary="Usually nothing to fix. Consider swap only if processes are being killed for lack of memory.",
        actions=[
            Action(
                id="consider-swap",
                title="Consider a small swap area if OOM kills happen",
                kind="advice",
                when="The OOM kill count grows, or the memory pressure finding is a warning, and the workload has idle memory that could be moved out.",
                why_it_helps="Swap gives the kernel somewhere to put rarely used pages, so it can free memory without ending a process.",
                prerequisites=[
                    "Confirm with the machine's owner that swap is not left out on purpose, for example on a Kubernetes node.",
                    "Make sure the disk has room for the swap file or partition.",
                ],
                risks=["If the workload actively needs more memory than the machine has, swap turns OOM kills into slow thrashing."],
                side_effects=["Swap uses disk space, and swapping adds disk I/O."],
                rollback="Turn the swap area off and remove it, which is a disruptive change while pages are in it.",
                verify=["Later investigations show swap configured, no OOM kills, and swap-in staying low."],
            ),
        ],
    ),
)

IDLE_PAGES = Variant(
    id="idle-pages-in-swap",
    when=Condition(statuses=["info"]),
    understand=Understand(
        meaning=[
            "Some swap was in use, but pages were rarely read back.",
            "Idle pages parked in swap slow nothing while they stay there. The kernel moved memory that was not being used out of the way, which leaves more room for cache.",
        ],
        measured=["swap_used_gb.latest", "swap_usage_percent.latest", "swap_in_mb_s.mean", "swap_in_mb_s.fraction_at_or_above_0.1"],
    ),
    learn=Learn(
        focus=[
            ALLOCATED_IS_NOT_ACTIVE,
            "Pages stay in swap until a program needs them, even long after memory is plentiful "
            "again, so used swap often reflects an earlier moment, not the window.",
        ],
        terms=[SWAP_IN, ZRAM],
        lessons=["swap"],
        related_findings=["memory.pressure"],
    ),
    investigate=[SWAP_IN_NOW],
    interpret=Interpret(limitations=[SWAP_COMES_FROM]),
    resolve=Resolve(summary="Nothing to fix. Swap in use matters only if swap-in rises."),
)

SWAP_UNUSED = Variant(
    id="swap-unused",
    when=Condition(statuses=["ok"]),
    understand=Understand(
        meaning=[
            "Swap was configured, nothing was in it, and nothing was read back.",
        ],
        measured=["swap_total_gb.latest", "swap_used_gb.max", "swap_in_mb_s.mean"],
    ),
    learn=Learn(
        focus=["Configured but unused swap costs nothing except the disk space it reserves."],
        terms=[SWAP_IN],
        lessons=["swap"],
    ),
    resolve=Resolve(summary="Nothing to fix."),
)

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
            "Reading pages back from swap, the clearest sign of harm, was judged. How much swap holds "
            "only tells you whether some memory was moved out earlier, and Montra does not guess it "
            "from incomplete readings.",
        ],
        terms=[SWAP_IN, COVERAGE],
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
    statuses=["critical", "warning", "info", "ok", "unknown"],
    variants=[
        HEAVY_SWAPPING,
        ONGOING_SWAP_IN,
        NO_SWAP,
        IDLE_PAGES,
        SWAP_UNUSED,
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

GUIDES = [MEMORY_PRESSURE, MEMORY_SWAP]
