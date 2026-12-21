"""Lessons: CPU."""

from app.learning.schemas import Command, EnvironmentNote, Lesson, OutputField, Term

SYSSTAT_ON_WSL2 = EnvironmentNote(
    environment="wsl2",
    note="sysstat is not installed by default on WSL2 Ubuntu. Install it with `sudo apt install sysstat`; it then works normally (steal always reads 0).",
)
UNKNOWN_NEEDS_DATA = (
    "Montra did not have enough samples of this metric to judge it: fewer than 10 values, or less "
    "than half the window covered. This is not a healthy result. The finding's checks show which "
    "requirement failed. An older agent, a gap in reporting or a very short window are the usual causes."
)

CPU_UTILISATION = Lesson(
    key="cpu-utilisation",
    version=1,
    title="CPU utilisation",
    category="cpu",
    summary="How busy the CPUs were, and whether that was sustained or just brief spikes.",
    visuals=["cpu-timeline", "sample-strip"],
    concept=[
        "At any instant a CPU is either running something or idle. CPU utilisation is the share of "
        "time it was not idle during an interval, averaged across all logical CPUs.",
        "Logical CPUs are what Linux schedules on: physical cores multiplied by hardware threads "
        "(SMT, often called hyper-threading). Two hardware threads share one core, so a machine "
        "reporting 50% may have less spare capacity than the number suggests.",
        "Because the figure is an average, it can hide a bottleneck. On 8 logical CPUs, one "
        "single-threaded program running flat out shows as only 12.5%, yet that program cannot go "
        "any faster. Per-CPU and per-process views reveal this.",
    ],
    why_it_matters=[
        "When CPUs stay busy, new work has to wait for a turn. Requests take longer, interactive "
        "programs feel sluggish and background jobs fall behind.",
        "High utilisation alone is not a problem. A batch job using every CPU is doing exactly what "
        "it should. It becomes a problem when demand is higher than capacity and work starts "
        "queuing, which CPU pressure and vmstat's `r` column show more directly.",
    ],
    how_montra_measures=[
        "Each sample measures CPU time over one second (psutil's `cpu_times_percent`, read from "
        "`/proc/stat`). Busy time is everything except idle and iowait. iowait is idle time spent "
        "waiting for storage, so it does not count as busy. Steal time does count as busy.",
        "The rule uses the dashboard's thresholds: 75% for a warning and 90% for critical, but only "
        "when sustained, meaning at or above the level in at least 80% of samples. If the peak "
        "reached 75% without being sustained, the finding is info (brief spikes).",
    ],
    status_guidance={
        "critical": "CPU usage stayed at 90% or more for most of the window. The machine had almost no spare CPU, so work was almost certainly queuing. Find out which processes used it and whether that demand is expected.",
        "warning": "CPU usage stayed at 75% or more for most of the window. There is little headroom left for bursts. Check whether this is a known busy period or a new pattern.",
        "info": "CPU usage was mostly moderate, with short spikes above 75%. Spikes are normal (starting programs, compiling, cron jobs). Only investigate if they line up with a reported slowdown.",
        "ok": "CPU usage stayed below 75% for the whole window, so there was spare CPU capacity.",
        "unknown": UNKNOWN_NEEDS_DATA,
    },
    commands=[
        Command(
            id="mpstat-per-cpu",
            template="mpstat -P ALL 1 3",
            purpose="Shows CPU time for each logical CPU separately, once a second for three seconds, followed by averages.",
            package="sysstat",
            example_output=(
                "Linux 6.8.0-49-generic (web-01)  12/19/2026  _x86_64_  (4 CPU)\n"
                "\n"
                "03:12:01 PM  CPU    %usr   %nice    %sys %iowait    %irq   %soft  %steal  %guest  %gnice   %idle\n"
                "03:12:02 PM  all   27.04    0.00    2.30    0.26    0.00    0.26    0.00    0.00    0.00   70.15\n"
                "03:12:02 PM    0   98.00    0.00    2.00    0.00    0.00    0.00    0.00    0.00    0.00    0.00\n"
                "03:12:02 PM    1    4.04    0.00    3.03    1.01    0.00    1.01    0.00    0.00    0.00   90.91\n"
                "03:12:02 PM    2    3.00    0.00    2.00    0.00    0.00    0.00    0.00    0.00    0.00   95.00\n"
                "03:12:02 PM    3    3.03    0.00    2.02    0.00    0.00    0.00    0.00    0.00    0.00   94.95"
            ),
            output_fields=[
                OutputField(field="CPU", meaning="`all` is the average of every CPU; numbers are individual logical CPUs."),
                OutputField(field="%usr / %sys", meaning="Time running application code / kernel code."),
                OutputField(field="%iowait", meaning="Idle time while waiting for storage."),
                OutputField(field="%steal", meaning="Time a hypervisor gave to something else while this virtual CPU wanted to run."),
                OutputField(field="%idle", meaning="Time with nothing to run.", look_for="Near 0 on one CPU while others are idle points to a single-threaded bottleneck."),
            ],
            look_for=[
                "One CPU near 100% while `all` looks moderate: a single-threaded program is limited by one core.",
                "Every CPU near 0% idle: the whole machine is saturated.",
            ],
            healthy_looks_like="Every CPU has some idle time, and no single CPU stays pinned at 100%.",
            environment_notes=[
                EnvironmentNote(environment="linux", note="Provided by the sysstat package (`apt install sysstat`, `dnf install sysstat`)."),
                SYSSTAT_ON_WSL2,
            ],
        ),
        Command(
            id="pidstat-cpu",
            template="pidstat -u 1 5",
            purpose="Shows which processes used CPU, measured over each one-second interval, for five seconds.",
            package="sysstat",
            example_output=(
                "03:15:11 PM   UID       PID    %usr %system  %guest   %wait    %CPU   CPU  Command\n"
                "03:15:12 PM  1000      4821   97.03    1.98    0.00    0.00   99.01     0  python3\n"
                "03:15:12 PM   999      1290    2.97    0.99    0.00    1.98    3.96     2  postgres\n"
                "03:15:12 PM     0       612    0.00    0.99    0.00    0.00    0.99     1  systemd-journal"
            ),
            output_fields=[
                OutputField(field="%CPU", meaning="Share of one CPU this process used; can exceed 100 for multi-threaded programs.", look_for="The processes responsible for high utilisation."),
                OutputField(field="%wait", meaning="Time the process was ready to run but waiting for a CPU.", look_for="Consistently above a few percent means the process is competing for CPU time."),
                OutputField(field="CPU", meaning="The logical CPU it last ran on."),
            ],
            look_for=[
                "A process near 100 %CPU is using one full core; 400 means four cores.",
                "High %wait across several processes means there are more runnable tasks than CPUs.",
            ],
            healthy_looks_like="No unexpected process near 100 %CPU, and %wait near 0.",
            environment_notes=[
                EnvironmentNote(environment="linux", note="Provided by the sysstat package. Without root it still lists other users' processes."),
                SYSSTAT_ON_WSL2,
            ],
        ),
        Command(
            id="psi-cpu",
            template="cat /proc/pressure/cpu",
            purpose="Shows CPU pressure: how much of the recent time tasks spent waiting for a CPU because all of them were busy.",
            example_output=(
                "some avg10=12.45 avg60=8.30 avg300=3.12 total=184502311\n"
                "full avg10=0.00 avg60=0.00 avg300=0.00 total=0"
            ),
            output_fields=[
                OutputField(field="some avg10 / avg60 / avg300", meaning="Percent of the last 10 s, 60 s and 300 s in which at least one runnable task had to wait for a CPU.", look_for="Values that stay above about 10 show real CPU contention."),
                OutputField(field="total", meaning="Total waiting time since boot, in microseconds."),
                OutputField(field="full", meaning="Time when every non-idle task was waiting. At the whole-system level this is always 0 for CPU; it is meaningful for cgroups."),
            ],
            look_for=[
                "`some` rising from avg300 to avg10: contention is getting worse right now.",
                "High utilisation with `some` near 0: the CPUs are busy but nothing is waiting, so there is no slowdown yet.",
            ],
            healthy_looks_like="`some` values close to 0.",
            environment_notes=[
                EnvironmentNote(environment="linux", note="Pressure stall information needs kernel 4.20 or later with PSI enabled. Some distributions turn it off by default; then the file is missing or reading it fails."),
                EnvironmentNote(environment="wsl2", note="Available on current WSL2 kernels."),
            ],
        ),
    ],
    terms=[
        Term(term="Logical CPU", definition="A CPU the scheduler can run a task on: a core, or one hardware thread of a core with SMT."),
        Term(term="Pressure stall information (PSI)", definition="Kernel accounting of how long tasks waited for CPU, memory or I/O."),
    ],
    environment_notes=[
        EnvironmentNote(environment="container", note="Inside a container, /proc/stat usually shows the whole host's CPUs, not the container's CPU limit."),
    ],
    related=["load-average", "cpu-time-split", "reading-findings"],
)

LOAD_AVERAGE = Lesson(
    key="load-average",
    version=1,
    title="Load average",
    category="cpu",
    summary="How many tasks were running, waiting for a CPU, or blocked in uninterruptible sleep, compared with the number of logical CPUs.",
    visuals=["run-queue", "load-decay"],
    concept=[
        "Linux's load average counts two kinds of tasks. Runnable tasks are running on a CPU or "
        "waiting for one. Tasks in uninterruptible sleep (state D) are blocked inside the kernel, "
        "almost always waiting for disk or network storage. Some kernel threads that sleep this way "
        "on purpose are left out.",
        "These two kinds mean different things. Runnable tasks are CPU demand: when there are more "
        "of them than CPUs, some must wait their turn. D-state tasks use no CPU while they wait; "
        "they add to the load but are not competing for CPU time. A high load can come from CPU "
        "contention, from tasks blocked on I/O, or from both, and the load number alone cannot tell "
        "which.",
        "The three numbers (1, 5 and 15 minutes) are exponentially decaying averages, updated about "
        "every 5 seconds. They are not simple averages over those periods: recent samples weigh "
        "most, and a burst still shows in the 1-minute figure for a while after it ends.",
        "Load per logical CPU (the load divided by the number of logical CPUs) is a comparison, not "
        "a measurement of CPU utilisation. A value of 1 means the average number of runnable and "
        "blocked tasks equalled the number of logical CPUs; it does not mean the CPUs were fully "
        "used. For example, 8 tasks blocked on a slow disk give a load of about 8 on an 8-CPU "
        "machine whose CPUs are almost idle.",
        "Above 1 per CPU, there were on average more runnable or blocked tasks than logical CPUs. "
        "That is CPU contention only if most of them were runnable. vmstat's `r` column counts "
        "runnable tasks and its `b` column counts blocked ones; CPU usage and iowait show the same "
        "split over time.",
    ],
    why_it_matters=[
        "When the runnable part of the load stays above the number of CPUs, tasks queue for CPU "
        "time and everything slows down. When the blocked part dominates, the CPUs may be idle "
        "while programs wait for storage: more CPUs would not help, but faster or less busy storage "
        "would.",
        "Comparing the 1, 5 and 15-minute values shows the direction. A 1-minute value well above "
        "the 15-minute value means load is rising now; well below means it is easing off.",
    ],
    how_montra_measures=[
        "Each sample reads `/proc/loadavg` (via `os.getloadavg`). The rule divides the 1-minute load "
        "by the number of logical CPUs. That per-CPU figure is the comparison described above, not "
        "CPU utilisation, which Montra measures separately.",
        "It is a warning when that is at or above 1 per CPU in at least 80% of samples, and critical "
        "at or above 2 per CPU. It also compares the latest 1-minute and 15-minute values to report "
        "a trend, and notes when CPU usage was not high at the same time, which suggests tasks were "
        "waiting on I/O rather than computing.",
        "Montra cannot tell runnable tasks from D-state tasks in the load figure itself. The iowait "
        "finding and the commands below help separate them.",
    ],
    status_guidance={
        "critical": "Load stayed at twice the number of logical CPUs or more. That alone does not say whether tasks were competing for CPUs or blocked on I/O: high CPU usage at the same time points to CPU contention, while moderate CPU usage with high iowait points to tasks blocked on storage.",
        "warning": "Load stayed at or above the number of logical CPUs: on average there were at least as many runnable or blocked tasks as CPUs. Blocked tasks were waiting for I/O; runnable tasks beyond the CPU count were waiting for a CPU. High CPU usage at the same time points to CPU contention; moderate CPU usage with iowait points to tasks blocked on storage.",
        "ok": "Load stayed below the number of logical CPUs most of the time. That does not prove nothing waited: an average below 1 per CPU can still include short bursts, a few tasks blocked on I/O, or one thread limited by a single CPU. The iowait and CPU findings show those.",
        "unknown": UNKNOWN_NEEDS_DATA + " Load is also unknown when the number of logical CPUs was not reported.",
    },
    commands=[
        Command(
            id="proc-loadavg",
            template="cat /proc/loadavg",
            purpose="Prints the load averages directly from the kernel. Compare them with the number of logical CPUs, which `nproc` prints.",
            example_output="6.12 4.87 2.95 9/812 48213",
            output_fields=[
                OutputField(field="6.12 4.87 2.95", meaning="Load averages over 1, 5 and 15 minutes.", look_for="Divide by the number of logical CPUs to compare. Above 1 per CPU means more runnable or blocked tasks than CPUs on average, not that the CPUs were fully used; vmstat shows which kind dominates."),
                OutputField(field="9/812", meaning="Runnable scheduling entities (threads) right now / total threads. D-state tasks are not in the first number."),
                OutputField(field="48213", meaning="The most recently created process ID."),
            ],
            look_for=[
                "1-minute value well above the 15-minute value: load is rising now.",
                "High load but a small first number in the runnable/total field: the load is probably coming from D-state tasks.",
            ],
            healthy_looks_like="The 1-minute load below the number of logical CPUs, with vmstat's `b` near 0.",
        ),
        Command(
            id="vmstat-run-queue",
            template="vmstat 1 5",
            purpose="Separates the two parts of load. `r` counts runnable tasks (CPU demand) and `b` counts tasks blocked in uninterruptible sleep (usually waiting for I/O), so together they show what a high load average is made of.",
            example_output=(
                "procs -----------memory---------- ---swap-- -----io---- -system-- -------cpu-------\n"
                " r  b   swpd   free   buff  cache   si   so    bi    bo   in   cs us sy id wa st gu\n"
                " 1  6      0 412344 143920 5120512    0    0  9852    40 1310 2590  4  3 55 38  0  0\n"
                " 0  7      0 410100 143920 5120540    0    0 10410    16 1295 2571  3  2 52 43  0  0\n"
                " 1  6      0 409876 143928 5120544    0    0  9766    84 1402 2730  5  3 54 38  0  0"
            ),
            output_fields=[
                OutputField(field="r", meaning="Runnable tasks: running or waiting for a CPU.", look_for="Consistently above the CPU count: tasks are queuing for CPU time."),
                OutputField(field="b", meaning="Tasks in uninterruptible sleep (D state), usually waiting for storage.", look_for="Consistently above 0: tasks are blocked on I/O. They raise the load without using CPU."),
                OutputField(field="wa", meaning="Percent of CPU time idle while waiting for I/O."),
            ],
            look_for=[
                "In the example, `r` is small but `b` is 6 to 7 and `wa` is about 40%: the load comes from tasks blocked on disk, not from a CPU shortage.",
                "`r` well above the CPU count with low `id`: tasks are queuing for CPU time.",
                "Ignore the first line; it is an average since boot.",
            ],
            healthy_looks_like="`r` at or below the CPU count and `b` at 0.",
        ),
        Command(
            id="ps-d-state",
            template="ps -eo stat,pid,comm | grep '^D'",
            purpose="Lists processes that are in uninterruptible sleep right now.",
            example_output=(
                "D       812 jbd2/sdb1-8\n"
                "D      4821 rsync\n"
                "D+     5107 tar"
            ),
            output_fields=[
                OutputField(field="D, D+", meaning="Process state: D is uninterruptible sleep; extra letters are flags (+ means foreground)."),
                OutputField(field="PID / command", meaning="Which process is blocked."),
            ],
            look_for=[
                "The same processes in D state every time you run it: they are stuck waiting, usually on a slow or overloaded disk, or an unresponsive network filesystem.",
                "No output: nothing is blocked at this moment (grep prints nothing).",
            ],
            healthy_looks_like="No output, or a process that appears only briefly.",
        ),
    ],
    terms=[
        Term(term="Runnable task", definition="A task that is running on a CPU or ready to run and waiting for one."),
        Term(term="Uninterruptible sleep (D state)", definition="A task blocked inside the kernel, usually on I/O, that cannot be interrupted until the operation completes."),
        Term(term="Exponentially decaying average", definition="An average in which older values count for progressively less, so it follows changes smoothly."),
    ],
    environment_notes=[
        EnvironmentNote(environment="container", note="The load average inside a container is the whole host's load, not the container's."),
        EnvironmentNote(environment="wsl2", note="Load reflects only the WSL2 virtual machine, compared against the CPUs Windows gives it, not what Windows itself is doing."),
    ],
    related=["cpu-utilisation", "iowait"],
)

IOWAIT = Lesson(
    key="iowait",
    version=1,
    title="I/O wait",
    category="cpu",
    summary="Time the CPUs sat idle while tasks waited for storage.",
    visuals=["cpu-timeline"],
    concept=[
        "iowait is idle time. A CPU is counted as in iowait when it has nothing to run and at least "
        "one task that last ran on it is waiting for a disk operation. The CPU is free: if other "
        "work arrives it runs immediately, and that time stops counting as iowait.",
        "That makes iowait a hint rather than a precise measurement. A busy CPU hides iowait: tasks "
        "may still be waiting for storage, but the CPU is counted as running other work. On machines "
        "with many CPUs, a waiting task is not on any CPU, so the kernel's per-CPU accounting is an "
        "approximation. The kernel documentation itself warns that iowait is unreliable.",
    ],
    why_it_matters=[
        "Programs waiting for storage are not making progress: queries, builds and page loads take "
        "longer even though the CPUs look idle. Sustained iowait usually means storage cannot keep "
        "up with the reads and writes being asked of it.",
        "Low iowait does not prove storage is fine. When the CPUs are also busy, check disk activity "
        "and I/O pressure directly.",
    ],
    how_montra_measures=[
        "Each sample reads the iowait share of CPU time over one second (from `/proc/stat`). Montra's "
        "CPU usage figure treats iowait as idle.",
        "The rule judges the average over the window: 10% or more is a warning and 25% or more is "
        "critical. If the average is low but the 95th percentile reaches 10%, the finding is info "
        "(bursts of waiting).",
    ],
    status_guidance={
        "critical": "The CPUs spent a quarter or more of their time idle, waiting for storage. Storage is very likely the bottleneck. Look at disk activity and which processes are doing I/O.",
        "warning": "The CPUs often waited for storage. Storage may be limiting performance; the disk correlation finding shows whether the root disk's activity rose at the same time.",
        "info": "iowait was mostly low, with short bursts. Brief bursts are normal during backups, updates or large file copies.",
        "ok": "The CPUs rarely waited for storage. If CPUs were also busy, iowait may be hidden, so it is not a guarantee that storage is fast.",
        "unknown": UNKNOWN_NEEDS_DATA,
    },
    commands=[
        Command(
            id="vmstat-iowait",
            template="vmstat 1 5",
            purpose="Shows iowait (`wa`) next to the number of blocked tasks (`b`) and disk traffic (`bi`, `bo`), once a second.",
            example_output=(
                "procs -----------memory---------- ---swap-- -----io---- -system-- -------cpu-------\n"
                " r  b   swpd   free   buff  cache   si   so    bi    bo   in   cs us sy id wa st gu\n"
                " 0  3      0 412344 143920 5120512    0    0   152 48210 1110 1990  2  3 62 33  0  0\n"
                " 0  4      0 410100 143920 5120540    0    0    96 51332 1095 1971  2  2 60 36  0  0"
            ),
            output_fields=[
                OutputField(field="wa", meaning="Percent of CPU time idle while waiting for I/O.", look_for="Sustained double digits."),
                OutputField(field="b", meaning="Tasks blocked waiting, usually for storage."),
                OutputField(field="bi / bo", meaning="Blocks read / written per second.", look_for="Large bo with high wa: heavy writes are the cause."),
            ],
            look_for=[
                "High `wa` together with non-zero `b` and large `bi` or `bo`: storage is struggling with the volume of I/O.",
                "High `wa` with little `bi`/`bo`: each operation is slow (a failing disk, a congested network filesystem or throttled cloud storage).",
            ],
            healthy_looks_like="`wa` in low single digits and `b` at 0.",
            environment_notes=[
                EnvironmentNote(environment="wsl2", note="On WSL2 the disk is a virtual disk file on the Windows drive, so heavy Windows disk activity (updates, antivirus scans) can raise iowait inside WSL."),
            ],
        ),
        Command(
            id="psi-io",
            template="cat /proc/pressure/io",
            purpose="Shows I/O pressure: the share of recent time in which tasks were stalled waiting for I/O. It is more reliable than iowait because it measures the waiting tasks, not idle CPUs.",
            example_output=(
                "some avg10=31.20 avg60=24.84 avg300=9.73 total=912045832\n"
                "full avg10=22.05 avg60=17.11 avg300=6.40 total=640122907"
            ),
            output_fields=[
                OutputField(field="some", meaning="Percent of time at least one task was stalled on I/O.", look_for="Above about 10 for minutes at a time."),
                OutputField(field="full", meaning="Percent of time every non-idle task was stalled on I/O at once: no useful work was done.", look_for="Any sustained value: the machine was effectively stopped while waiting."),
                OutputField(field="avg10 / avg60 / avg300", meaning="Averages over the last 10, 60 and 300 seconds."),
            ],
            look_for=[
                "`full` well above 0: whole stretches of time when nothing could progress because of I/O.",
                "avg10 much higher than avg300: the problem is happening now.",
            ],
            healthy_looks_like="Both lines close to 0.",
            environment_notes=[
                EnvironmentNote(environment="linux", note="Needs kernel 4.20 or later with PSI enabled."),
                EnvironmentNote(environment="wsl2", note="Available on current WSL2 kernels."),
            ],
        ),
        Command(
            id="pidstat-io",
            template="pidstat -d 1 5",
            purpose="Shows which processes are reading and writing, and how long they waited for I/O, once a second.",
            package="sysstat",
            needs_root=True,
            example_output=(
                "03:20:41 PM   UID       PID   kB_rd/s   kB_wr/s kB_ccwr/s iodelay  Command\n"
                "03:20:42 PM     0      4821      0.00  48120.00      0.00      87  rsync\n"
                "03:20:42 PM   999      1290    312.00     96.00      0.00       4  postgres"
            ),
            output_fields=[
                OutputField(field="kB_rd/s / kB_wr/s", meaning="Kilobytes the process read / wrote per second."),
                OutputField(field="iodelay", meaning="Clock ticks the process spent waiting for block I/O during the interval.", look_for="The processes waiting most for storage."),
            ],
            look_for=["The process with the largest throughput or iodelay is the most likely cause of the waiting."],
            healthy_looks_like="No process with sustained high iodelay.",
            environment_notes=[
                EnvironmentNote(environment="linux", note="Provided by sysstat. Run it as root (with sudo) to see I/O of processes owned by other users."),
                SYSSTAT_ON_WSL2,
            ],
        ),
    ],
    terms=[
        Term(term="iowait", definition="CPU idle time during which tasks were waiting for disk I/O."),
        Term(term="I/O pressure", definition="The share of time tasks were stalled waiting for I/O (from /proc/pressure/io)."),
    ],
    related=["iowait-and-disk", "disk-io", "load-average"],
)

CPU_TIME_SPLIT = Lesson(
    key="cpu-time-split",
    version=1,
    title="User and system CPU time",
    category="cpu",
    summary="Whether busy CPU time went to application code or to the kernel.",
    visuals=["cpu-time-split"],
    concept=[
        "Busy CPU time is split by who was running. User time is application code: your program's "
        "own calculations. System time is the kernel doing work on a program's behalf: system calls, "
        "reading and writing files, the network stack, allocating memory and switching between tasks.",
        "Most workloads spend most of their busy time in user space. A large system share means the "
        "programs keep asking the kernel to do things: many small reads or writes, heavy networking, "
        "frequent task switches, or memory management such as page faults.",
    ],
    why_it_matters=[
        "The split tells you where to look. High user time points to the application's own work: "
        "profile or optimise it, or add CPUs. High system time points to how the application uses "
        "the system: batching I/O, connection handling, or memory behaviour.",
        "On an idle machine the split is meaningless, so Montra only interprets it when the CPUs "
        "were busy.",
    ],
    how_montra_measures=[
        "Each sample records user and system time over one second (from `/proc/stat`). Interrupt "
        "handling (irq, softirq) is counted separately and is not part of system time here.",
        "The rule only interprets the split when CPU usage was busy (its 95th percentile reached "
        "75%). It then reports info: kernel-heavy when system time is at least half of user plus "
        "system time, otherwise application-heavy. Otherwise the finding is ok: not busy enough "
        "to matter.",
    ],
    status_guidance={
        "info": "The CPUs were busy, and this tells you where the time went. Kernel-heavy suggests system calls, I/O or networking; application-heavy suggests the programs' own computation. Neither is a fault by itself.",
        "ok": "The CPUs were not busy enough for the split to affect performance.",
        "unknown": UNKNOWN_NEEDS_DATA + " Both user and system time are needed.",
    },
    commands=[
        Command(
            id="mpstat-split",
            template="mpstat 1 5",
            purpose="Shows the whole machine's CPU time split into user, system, interrupt, iowait, steal and idle, once a second.",
            package="sysstat",
            example_output=(
                "03:31:10 PM  CPU    %usr   %nice    %sys %iowait    %irq   %soft  %steal  %guest  %gnice   %idle\n"
                "03:31:11 PM  all   22.40    0.00   51.32    0.25    0.00    9.82    0.00    0.00    0.00   16.21\n"
                "03:31:12 PM  all   21.95    0.00   52.10    0.00    0.00   10.13    0.00    0.00    0.00   15.82"
            ),
            output_fields=[
                OutputField(field="%usr", meaning="Application code."),
                OutputField(field="%sys", meaning="Kernel code run for processes.", look_for="Higher than %usr on a busy machine."),
                OutputField(field="%soft", meaning="Deferred interrupt work, much of it network packet processing.", look_for="High values on a busy network server."),
            ],
            look_for=[
                "In the example, %sys is more than twice %usr and %soft is about 10%: the kernel is doing most of the work, typical of heavy networking or many small I/O operations.",
            ],
            healthy_looks_like="On a busy machine, %usr usually larger than %sys.",
            environment_notes=[SYSSTAT_ON_WSL2],
        ),
        Command(
            id="pidstat-split",
            template="pidstat -u 1 5",
            purpose="Shows user and system time per process, to find which program is making the kernel work.",
            package="sysstat",
            example_output=(
                "03:32:01 PM   UID       PID    %usr %system  %guest   %wait    %CPU   CPU  Command\n"
                "03:32:02 PM    33      2210   18.00   61.00    0.00    0.00   79.00     3  nginx\n"
                "03:32:02 PM  1000      4821   41.00    2.00    0.00    0.00   43.00     1  python3"
            ),
            output_fields=[
                OutputField(field="%usr / %system", meaning="User and kernel time used by each process.", look_for="A process whose %system is much larger than its %usr."),
            ],
            look_for=["A process with high %system is spending its time in system calls; that is where to look first."],
            healthy_looks_like="Busy processes mostly in %usr.",
            environment_notes=[SYSSTAT_ON_WSL2],
        ),
        Command(
            id="vmstat-switches",
            template="vmstat 1 5",
            purpose="Shows interrupts (`in`) and context switches (`cs`) per second next to user (`us`) and system (`sy`) time.",
            example_output=(
                "procs -----------memory---------- ---swap-- -----io---- -system-- -------cpu-------\n"
                " r  b   swpd   free   buff  cache   si   so    bi    bo   in   cs us sy id wa st gu\n"
                " 9  0      0 812344 143920 2120512    0    0     0    40 48310 391590 21 55 24  0  0  0\n"
                " 8  0      0 812100 143920 2120540    0    0     0    16 47295 388571 22 54 24  0  0  0"
            ),
            output_fields=[
                OutputField(field="cs", meaning="Context switches per second: how often CPUs switch between tasks.", look_for="Hundreds of thousands per second together with high sy."),
                OutputField(field="in", meaning="Interrupts per second, e.g. from network cards and timers."),
                OutputField(field="us / sy", meaning="User and system CPU time."),
            ],
            look_for=["Very high `cs` with high `sy`: many threads waking and sleeping, often lock contention or many small requests."],
            healthy_looks_like="`sy` well below `us` on a busy machine.",
        ),
    ],
    terms=[
        Term(term="User time", definition="CPU time spent running application code."),
        Term(term="System time", definition="CPU time spent in the kernel on behalf of processes."),
        Term(term="Context switch", definition="The CPU stopping one task and starting another."),
    ],
    related=["cpu-utilisation"],
)

CPU_STEAL = Lesson(
    key="cpu-steal",
    version=1,
    title="CPU steal",
    category="cpu",
    summary="Time a virtual machine wanted to run but the hypervisor was running something else.",
    visuals=["steal-slices"],
    concept=[
        "A virtual machine's CPUs are not real CPUs. The hypervisor shares physical CPUs between "
        "virtual machines and its own work. Steal time is time when one of this machine's virtual "
        "CPUs had work to do but the hypervisor was giving the physical CPU to something else.",
        "Steal only exists in virtual machines, and only when the hypervisor reports it to the "
        "guest. KVM and Xen do, and so do most clouds. On physical machines it is always 0.",
    ],
    why_it_matters=[
        "Steal makes everything slower without any process inside the machine being responsible. "
        "The usual causes are noisy neighbours (other busy virtual machines on the same host) or an "
        "overcommitted host. Some burstable cloud instance types also show steal when they use up "
        "their CPU allowance.",
        "Nothing inside the machine fixes it. The options are outside: a different instance type, "
        "dedicated CPUs, moving to another host, or talking to the provider.",
    ],
    how_montra_measures=[
        "Each sample records the steal share of CPU time over one second (from `/proc/stat`). "
        "Montra's CPU usage figure counts steal as busy time.",
        "An average of 5% or more is a warning, and 10% or more is critical.",
    ],
    status_guidance={
        "critical": "This machine lost a tenth or more of its CPU time to the hypervisor. Everything ran noticeably slower for reasons outside the machine.",
        "warning": "The hypervisor regularly took CPU time this machine wanted. Watch whether it lines up with slowdowns, and consider the hosting options.",
        "ok": "Little or no steal was recorded. On some hypervisors (WSL2 among them) steal is never reported, so a constant 0 can also mean it is not measured.",
        "unknown": UNKNOWN_NEEDS_DATA,
    },
    commands=[
        Command(
            id="lscpu-hypervisor",
            template="lscpu | grep -i hypervisor",
            purpose="Shows whether Linux is running under a hypervisor, and which one. Steal is only possible if it is.",
            example_output="Hypervisor vendor:                       KVM",
            output_fields=[
                OutputField(field="Hypervisor vendor", meaning="The hypervisor this machine runs on, e.g. KVM, Xen, Microsoft or VMware."),
            ],
            look_for=["No output: probably a physical machine, where steal is always 0."],
            healthy_looks_like="Not applicable: this identifies the environment.",
            environment_notes=[
                EnvironmentNote(environment="wsl2", note="Shows `Hypervisor vendor: Microsoft`, because WSL2 runs as a Hyper-V virtual machine."),
            ],
        ),
        Command(
            id="vmstat-steal",
            template="vmstat 1 5",
            purpose="Shows steal (`st`) as a percentage of CPU time, once a second.",
            example_output=(
                "procs -----------memory---------- ---swap-- -----io---- -system-- -------cpu-------\n"
                " r  b   swpd   free   buff  cache   si   so    bi    bo   in   cs us sy id wa st gu\n"
                " 4  0      0 812344 143920 2120512    0    0     0    40  910 1590 61  6 19  0 14  0\n"
                " 3  0      0 812100 143920 2120540    0    0     0    16  895 1571 63  5 17  0 15  0"
            ),
            output_fields=[
                OutputField(field="st", meaning="Percent of time a virtual CPU waited while the hypervisor ran something else.", look_for="Sustained values of 5 or more."),
            ],
            look_for=["In the example, st is around 15%: the machine is losing about a sixth of its CPU time to other tenants."],
            healthy_looks_like="`st` at 0, or at most occasional low values.",
            environment_notes=[
                EnvironmentNote(environment="wsl2", note="`st` is always 0 on WSL2: the Hyper-V hypervisor does not report steal to the WSL kernel, even when Windows is busy."),
            ],
        ),
        Command(
            id="mpstat-steal",
            template="mpstat -P ALL 1 3",
            purpose="Shows steal for each virtual CPU separately (`%steal`).",
            package="sysstat",
            example_output=(
                "03:40:01 PM  CPU    %usr   %nice    %sys %iowait    %irq   %soft  %steal  %guest  %gnice   %idle\n"
                "03:40:02 PM  all   58.29    0.00    5.53    0.00    0.00    0.50   14.32    0.00    0.00   21.36\n"
                "03:40:02 PM    0   60.00    0.00    6.00    0.00    0.00    1.00   15.00    0.00    0.00   18.00\n"
                "03:40:02 PM    1   56.57    0.00    5.05    0.00    0.00    0.00   13.13    0.00    0.00   25.25"
            ),
            output_fields=[
                OutputField(field="%steal", meaning="Steal time for each virtual CPU.", look_for="Steal spread across all CPUs points to a contended host."),
            ],
            look_for=["Steal on every CPU while this machine is busy: the host does not have enough physical CPU for its guests."],
            healthy_looks_like="`%steal` at or near 0 on every CPU.",
            environment_notes=[SYSSTAT_ON_WSL2],
        ),
    ],
    terms=[
        Term(term="Hypervisor", definition="Software that runs virtual machines and shares physical hardware between them."),
        Term(term="Noisy neighbour", definition="Another virtual machine on the same host whose load slows yours down."),
    ],
    environment_notes=[
        EnvironmentNote(environment="wsl2", note="Steal is not reported on WSL2, so Montra's steal check always reads 0 here. Contention with Windows shows up only as generally slower performance."),
        EnvironmentNote(environment="container", note="Containers see the steal of the virtual machine they run in."),
    ],
    related=["cpu-utilisation"],
)

# Version 2 of cpu-steal separates contention on the host from CPU credit throttling on
# burstable instances, which can also show up as steal. Everything else is as in version 1;
# v1 stays as it was.
def _steal_command_v2(command: Command) -> Command:
    look_for = {
        "vmstat-steal": [
            "In the example, st is around 15%: the machine is losing about a sixth of its CPU time, to other work on the host or, on a burstable instance, to a CPU credit limit.",
        ],
        "mpstat-steal": [
            "Steal on every CPU while this machine is busy: either the host does not have enough physical CPU for its guests, or a burstable instance has used up its CPU credits.",
        ],
    }.get(command.id)
    if look_for is None:
        return command
    return Command(**{**{field: getattr(command, field) for field in Command.model_fields}, "look_for": look_for})


CPU_STEAL_V2 = Lesson(
    **{
        **{field: getattr(CPU_STEAL, field) for field in Lesson.model_fields},
        "version": 2,
        "why_it_matters": [
            "Steal makes everything slower without any process inside the machine being responsible. "
            "The usual causes are noisy neighbours (other busy virtual machines on the same host) or an "
            "overcommitted host. Burstable cloud instance types are a different case: when they run out "
            "of CPU credits, the provider holds them to a baseline share of CPU. That is a limit on this "
            "machine, not contention from others, but on some platforms it also shows up as steal.",
            "Nothing inside the machine fixes contention on the host. The options are outside: a "
            "different instance type, dedicated CPUs, moving to another host, or talking to the "
            "provider. If the steal comes from credit throttling, using less CPU lets credits build up "
            "again; the provider's console shows the credit balance.",
        ],
        "commands": [_steal_command_v2(command) for command in CPU_STEAL.commands],
    }
)

LESSONS = (CPU_UTILISATION, LOAD_AVERAGE, IOWAIT, CPU_TIME_SPLIT, CPU_STEAL, CPU_STEAL_V2)
