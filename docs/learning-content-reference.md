# Montra lessons: learning content reference

This is a readable copy of the latest version of every Montra lesson, in learning order. It is a reference, not the source of truth.

**Source of truth.** The lessons are written as versioned Python objects in `backend/app/learning/content/` (`basics.py`, `evidence.py`, `cpu.py`, `memory.py`, `disk.py`, `network.py`). Each module's `LESSONS` lists every version of its lessons. A correction is published as a new version, and earlier versions stay in the module unchanged.

**Registry.** `backend/app/learning/registry.py` does not hold lesson content. It collects every version from those modules, indexes them by lesson key and version, and checks that each lesson's versions run 1..N without gaps and that related lessons exist. It serves the highest version of each lesson by default, orders lessons by category (basics, evidence, CPU, memory, disk, network), and can still return any earlier version when asked for it.

**Example output.** Every "Example output" block below was written by hand to illustrate a typical result. None of it was captured from a real machine, and real output varies by distribution, tool version and hardware.

This copy was last brought up to date with the lesson modules on 2026-12-21. When a lesson gets a new version, update the matching section here.

## Lesson versions

| # | Lesson | Shown here | Earlier versions (still served on request) |
|---|---|---|---|
| 1 | `reading-findings` | v1 | — |
| 2 | `evidence-coverage` | v1 | — |
| 3 | `cpu-utilisation` | v1 | — |
| 4 | `load-average` | v1 | — |
| 5 | `iowait` | v1 | — |
| 6 | `cpu-time-split` | v1 | — |
| 7 | `cpu-steal` | v2 | v1 |
| 8 | `linux-memory` | v3 | v1, v2 |
| 9 | `swap` | v2 | v1 |
| 10 | `disk-space` | v1 | — |
| 11 | `inodes` | v1 | — |
| 12 | `disk-io` | v1 | — |
| 13 | `iowait-and-disk` | v3 | v1, v2 |
| 14 | `network-errors` | v3 | v1, v2 |


---

## 1. Reading an investigation  
`reading-findings` · v1 · basics · visuals: sample-strip

*How Montra turns stored measurements into findings, and how to read statuses, percentiles and checks.*

### What it is

An investigation looks back over a window of stored samples for one host. Montra expects the agent to send a sample about every 6 seconds (a configured interval), so it expects about 150 samples in a 15-minute window. The real number can be lower when the agent paused or stopped; the evidence coverage finding reports it. Each check (a rule) looks at a few metrics across the whole window and produces a finding: a status, what was measured, how the rule decided, and where the evidence is.

Statuses, from most to least severe: `critical` needs attention now; `warning` is probably a problem or heading towards one; `info` is notable but not a problem by itself; `ok` means the check was evaluated and nothing was wrong. `unknown` means the check could not be evaluated, usually because there was not enough data. Unknown never means healthy.

A window is summarised in a few standard ways. The mean is the average. The 95th percentile (p95) is the value that 95% of samples were at or below: only the highest 5% were above it, so it describes the busy moments without being dominated by a single spike. The peak is the single highest sample, and latest is the most recent one.

Sustained means most of the time, not once. Montra calls a level sustained when samples were at or above it in at least 80% of the window. A CPU that hits 100% for a few seconds is normal; a CPU that stays there is not.

Every finding lists the checks behind it. A check states one condition, such as "average swap-in at or above 1 MB/s", and compares the measured value with its threshold. It is shown as Yes (the condition was met), No (it was not) or Not evaluated (its data was missing). Yes does not mean good: whether a met condition is a problem depends on the condition. The status follows directly from which conditions were met, so you can always retrace the decision.

### Why it matters

A dashboard shows the present. An investigation explains a period: what happened, how bad it was and for how long. Knowing exactly how a conclusion was reached lets you judge it yourself, including when a rule does not fit your machine.

The limits are common starting points, not universal truths. A database server that keeps 85% of its memory in use may be perfectly healthy; a laptop at the same level may not be. Reading the checks tells you which number crossed which line, so you can decide.

### How Montra measures it

Rules are deterministic: the same stored samples always produce the same findings. Each investigation records the engine version, each finding records its rule version, and the limits that were used are stored with the evidence summary.

The overall status combines the health findings. It is critical, warning or info if any health finding is (the most severe wins). Otherwise it is unknown if any health check could not be evaluated, because a host can only be called healthy when every check could be evaluated. It is ok only when every health finding is ok. The evidence coverage finding describes the data rather than the host, so it does not count. The number of unknown findings is always shown next to the overall status.

### Command: `vmstat 1 5`

Prints one line per second for five seconds summarising processes, memory, swap, disk activity and CPU time. It is a good first look at a Linux machine, and covers most of what Montra's rules examine.

Example output (illustrative, written by hand; not captured from a real machine):

```
procs -----------memory---------- ---swap-- -----io---- -system-- -------cpu-------
 r  b   swpd   free   buff  cache   si   so    bi    bo   in   cs us sy id wa st gu
 1  0      0 812344 143920 2120512    0    0    52    40  310  590  3  2 95  0  0  0
 0  0      0 812100 143920 2120540    0    0     0    16  295  571  2  1 97  0  0  0
 2  0      0 811876 143928 2120544    0    0     0    84  402  730  6  2 92  0  0  0
 0  0      0 811900 143928 2120548    0    0     0     0  280  550  1  1 98  0  0  0
 1  0      0 811650 143936 2120552    0    0     0    12  330  610  4  2 94  0  0  0
```

| Field | Meaning | Look for |
|---|---|---|
| r | Tasks that are runnable: running on a CPU or waiting for one. | Consistently more than the number of CPUs means tasks are queuing for CPU time. |
| b | Tasks blocked in uninterruptible sleep, almost always waiting for disk or network storage. | Non-zero for several seconds points to slow storage. |
| swpd / free / buff / cache | Swap in use, unused memory, and memory used for buffers and the page cache, in KiB. | Low free memory alone is normal: Linux uses spare memory as cache. |
| si / so | Memory swapped in from and out to disk per second (KiB/s). | Sustained non-zero si means programs are waiting for memory to be read back from swap. |
| bi / bo | Blocks read from and written to block devices per second. | Compare with wa: heavy I/O plus high wa suggests storage is the bottleneck. |
| us / sy / id / wa / st | Percent of CPU time in user code, the kernel, idle, idle waiting for I/O, and stolen by a hypervisor. | Low id with high us or sy means busy CPUs; high wa means waiting for storage. |
| gu | Time running guest virtual machines (only in newer versions of vmstat). |  |

What to look for:

- Ignore the first line: it is an average since boot, not the current state.
- r much larger than the number of CPUs for every line: CPU saturation.
- b above zero together with high wa: processes are waiting for storage.
- si and so non-zero line after line: active swapping (memory pressure).

Healthy: r at or below the number of CPUs, b at 0, si and so at 0, id well above 0 and wa near 0.

- *Standard Linux:* vmstat is part of procps and installed on nearly every distribution. Older versions have no gu column.
- *WSL2:* Works normally. st (steal) is always 0 on WSL2 because the hypervisor does not report it to the Linux kernel.

### Terms

- **Sample**: One snapshot of a host's metrics, sent by the agent about every 6 seconds.
- **Window**: The period an investigation examines, e.g. the 15 minutes ending now.
- **95th percentile (p95)**: The value 95% of samples were at or below. Only the highest 5% exceeded it.
- **Sustained**: At or above a level in at least 80% of samples in the window.
- **Threshold**: The value at which a check changes status, e.g. CPU usage of 75% for a warning.

Related: `evidence-coverage`, `cpu-utilisation`


---

## 2. Evidence coverage and gaps  
`evidence-coverage` · v1 · evidence · visuals: coverage-strip

*Whether Montra received enough samples to judge the window, and where data is missing.*

### What it is

Coverage is the share of expected samples that actually arrived. The expected number comes from the configured expected interval of 6 seconds: a 15-minute window (900 seconds) is expected to hold about 150 samples (900 ÷ 6). That is a reference for measuring coverage, not a guaranteed count: the agent's real spacing varies slightly, and outages mean fewer samples. If 120 arrived, coverage is 120 ÷ 150 = 80%. Coverage never exceeds 100%, even if a few extra samples arrive.

A gap is a stretch of time with no samples, longer than three expected intervals (18 seconds). Gaps before the first sample and after the last one count too: if the agent started halfway through the window, the first half is a gap.

Coverage is also tracked per metric. The basic metrics (CPU, memory, disk and network usage) come from every agent version. The detailed ones (load average, CPU time breakdown, swap activity, disk I/O, inodes and per-interface errors) need a newer agent, so samples from an older agent leave them missing.

### Why it matters

A conclusion is only as good as its evidence. With 10% coverage, a two-minute CPU saturation could fall entirely into a gap and the investigation would never see it.

Gaps are evidence in themselves. The agent may have been stopped, the host may have rebooted or slept, the network to the Montra backend may have failed, or the host may have been so overloaded that the agent could not run. If a gap lines up with the time of a problem, that is worth investigating.

### How Montra measures it

Coverage is measured against a configured expected interval of 6 seconds, set in the backend's investigation limits and stored in every investigation's evidence summary. Expected samples are the window length divided by that interval. The interval is never inferred from the spacing of the samples that arrived, because an outage would stretch that spacing and make sparse data look complete.

Gaps are also measured against the configured interval (more than 3 × 6 = 18 seconds without a sample). The observed spacing is only used to report the typical interval and to note when the agent reported at a rate more than 50% away from the expected one.

Each metric needs at least 10 values covering at least 50% of the expected samples before a rule may judge it. Below that, the rule's finding is unknown and its checks say exactly which requirement was not met.

No samples gives a warning, coverage below 50% gives a warning (sparse evidence), and gaps, missing detailed metrics or a reporting interval more than 50% off the expected one give info. This finding describes the data, so it never affects the host's overall status.

### What each status means

- **ok**: The agent reported steadily through the whole window, so the other findings rest on complete data.
- **info**: The data is mostly complete, but there were gaps or some detailed metrics were missing. Findings for missing metrics are unknown. Check whether the gaps coincide with the time you are interested in.
- **warning**: There is too little data to rely on. Several findings are probably unknown, and short events may have been missed entirely. Check that the agent is running, then investigate again once more samples have arrived.

### Command: `pgrep -a -f system_info.py`

Lists running processes whose command line contains system_info.py: the Montra agent. It only lists processes; it never signals them.

Example output (illustrative, written by hand; not captured from a real machine):

```
48213 python system_info.py
```

| Field | Meaning | Look for |
|---|---|---|
| 48213 | The process ID (PID) of the agent. |  |
| python system_info.py | The command line it was started with. |  |

What to look for:

- No output at all: the agent is not running on this machine, so no new samples are being sent.
- More than one line: two agents are running, which sends duplicate samples for the same host.

Healthy: Exactly one line.

- *Standard Linux:* pgrep is part of procps and installed by default on most distributions.

### Command: `uptime -s`

Prints the date and time the system last booted.

Example output (illustrative, written by hand; not captured from a real machine):

```
2026-12-19 13:32:04
```

| Field | Meaning | Look for |
|---|---|---|
| 2026-12-19 13:32:04 | Boot time, in the machine's local time zone. |  |

What to look for:

- A boot time inside the window you investigated: the host restarted, which explains a gap.

Healthy: A boot time well before the window.

- *WSL2:* This is when the WSL2 virtual machine started, not when Windows booted. WSL shuts the VM down when nothing is running in it, so it restarts often.

### Terms

- **Expected interval**: How often the agent should report: about every 6 seconds (5 s pause plus a 1 s CPU measurement).
- **Coverage**: Samples received divided by samples expected for the window.
- **Gap**: A period longer than three expected intervals with no samples.

### Environment notes

- *WSL2:* When Windows sleeps or hibernates, the WSL2 virtual machine is paused and the agent stops reporting, which shows up as a gap. Closing the terminal that runs the agent also stops it.
- *Standard Linux:* After a reboot the agent only reports again once it is restarted, unless it runs as a service.

Related: `reading-findings`


---

## 3. CPU utilisation  
`cpu-utilisation` · v1 · cpu · visuals: cpu-timeline, sample-strip

*How busy the CPUs were, and whether that was sustained or just brief spikes.*

### What it is

At any instant a CPU is either running something or idle. CPU utilisation is the share of time it was not idle during an interval, averaged across all logical CPUs.

Logical CPUs are what Linux schedules on: physical cores multiplied by hardware threads (SMT, often called hyper-threading). Two hardware threads share one core, so a machine reporting 50% may have less spare capacity than the number suggests.

Because the figure is an average, it can hide a bottleneck. On 8 logical CPUs, one single-threaded program running flat out shows as only 12.5%, yet that program cannot go any faster. Per-CPU and per-process views reveal this.

### Why it matters

When CPUs stay busy, new work has to wait for a turn. Requests take longer, interactive programs feel sluggish and background jobs fall behind.

High utilisation alone is not a problem. A batch job using every CPU is doing exactly what it should. It becomes a problem when demand is higher than capacity and work starts queuing, which CPU pressure and vmstat's `r` column show more directly.

### How Montra measures it

Each sample measures CPU time over one second (psutil's `cpu_times_percent`, read from `/proc/stat`). Busy time is everything except idle and iowait. iowait is idle time spent waiting for storage, so it does not count as busy. Steal time does count as busy.

The rule uses the dashboard's thresholds: 75% for a warning and 90% for critical, but only when sustained, meaning at or above the level in at least 80% of samples. If the peak reached 75% without being sustained, the finding is info (brief spikes).

### What each status means

- **critical**: CPU usage stayed at 90% or more for most of the window. The machine had almost no spare CPU, so work was almost certainly queuing. Find out which processes used it and whether that demand is expected.
- **warning**: CPU usage stayed at 75% or more for most of the window. There is little headroom left for bursts. Check whether this is a known busy period or a new pattern.
- **info**: CPU usage was mostly moderate, with short spikes above 75%. Spikes are normal (starting programs, compiling, cron jobs). Only investigate if they line up with a reported slowdown.
- **ok**: CPU usage stayed below 75% for the whole window, so there was spare CPU capacity.
- **unknown**: Montra did not have enough samples of this metric to judge it: fewer than 10 values, or less than half the window covered. This is not a healthy result. The finding's checks show which requirement failed. An older agent, a gap in reporting or a very short window are the usual causes.

### Command: `mpstat -P ALL 1 3`  (package: sysstat)

Shows CPU time for each logical CPU separately, once a second for three seconds, followed by averages.

Example output (illustrative, written by hand; not captured from a real machine):

```
Linux 6.8.0-49-generic (web-01)  12/19/2026  _x86_64_  (4 CPU)

03:12:01 PM  CPU    %usr   %nice    %sys %iowait    %irq   %soft  %steal  %guest  %gnice   %idle
03:12:02 PM  all   27.04    0.00    2.30    0.26    0.00    0.26    0.00    0.00    0.00   70.15
03:12:02 PM    0   98.00    0.00    2.00    0.00    0.00    0.00    0.00    0.00    0.00    0.00
03:12:02 PM    1    4.04    0.00    3.03    1.01    0.00    1.01    0.00    0.00    0.00   90.91
03:12:02 PM    2    3.00    0.00    2.00    0.00    0.00    0.00    0.00    0.00    0.00   95.00
03:12:02 PM    3    3.03    0.00    2.02    0.00    0.00    0.00    0.00    0.00    0.00   94.95
```

| Field | Meaning | Look for |
|---|---|---|
| CPU | `all` is the average of every CPU; numbers are individual logical CPUs. |  |
| %usr / %sys | Time running application code / kernel code. |  |
| %iowait | Idle time while waiting for storage. |  |
| %steal | Time a hypervisor gave to something else while this virtual CPU wanted to run. |  |
| %idle | Time with nothing to run. | Near 0 on one CPU while others are idle points to a single-threaded bottleneck. |

What to look for:

- One CPU near 100% while `all` looks moderate: a single-threaded program is limited by one core.
- Every CPU near 0% idle: the whole machine is saturated.

Healthy: Every CPU has some idle time, and no single CPU stays pinned at 100%.

- *Standard Linux:* Provided by the sysstat package (`apt install sysstat`, `dnf install sysstat`).
- *WSL2:* sysstat is not installed by default on WSL2 Ubuntu. Install it with `sudo apt install sysstat`; it then works normally (steal always reads 0).

### Command: `pidstat -u 1 5`  (package: sysstat)

Shows which processes used CPU, measured over each one-second interval, for five seconds.

Example output (illustrative, written by hand; not captured from a real machine):

```
03:15:11 PM   UID       PID    %usr %system  %guest   %wait    %CPU   CPU  Command
03:15:12 PM  1000      4821   97.03    1.98    0.00    0.00   99.01     0  python3
03:15:12 PM   999      1290    2.97    0.99    0.00    1.98    3.96     2  postgres
03:15:12 PM     0       612    0.00    0.99    0.00    0.00    0.99     1  systemd-journal
```

| Field | Meaning | Look for |
|---|---|---|
| %CPU | Share of one CPU this process used; can exceed 100 for multi-threaded programs. | The processes responsible for high utilisation. |
| %wait | Time the process was ready to run but waiting for a CPU. | Consistently above a few percent means the process is competing for CPU time. |
| CPU | The logical CPU it last ran on. |  |

What to look for:

- A process near 100 %CPU is using one full core; 400 means four cores.
- High %wait across several processes means there are more runnable tasks than CPUs.

Healthy: No unexpected process near 100 %CPU, and %wait near 0.

- *Standard Linux:* Provided by the sysstat package. Without root it still lists other users' processes.
- *WSL2:* sysstat is not installed by default on WSL2 Ubuntu. Install it with `sudo apt install sysstat`; it then works normally (steal always reads 0).

### Command: `cat /proc/pressure/cpu`

Shows CPU pressure: how much of the recent time tasks spent waiting for a CPU because all of them were busy.

Example output (illustrative, written by hand; not captured from a real machine):

```
some avg10=12.45 avg60=8.30 avg300=3.12 total=184502311
full avg10=0.00 avg60=0.00 avg300=0.00 total=0
```

| Field | Meaning | Look for |
|---|---|---|
| some avg10 / avg60 / avg300 | Percent of the last 10 s, 60 s and 300 s in which at least one runnable task had to wait for a CPU. | Values that stay above about 10 show real CPU contention. |
| total | Total waiting time since boot, in microseconds. |  |
| full | Time when every non-idle task was waiting. At the whole-system level this is always 0 for CPU; it is meaningful for cgroups. |  |

What to look for:

- `some` rising from avg300 to avg10: contention is getting worse right now.
- High utilisation with `some` near 0: the CPUs are busy but nothing is waiting, so there is no slowdown yet.

Healthy: `some` values close to 0.

- *Standard Linux:* Pressure stall information needs kernel 4.20 or later with PSI enabled. Some distributions turn it off by default; then the file is missing or reading it fails.
- *WSL2:* Available on current WSL2 kernels.

### Terms

- **Logical CPU**: A CPU the scheduler can run a task on: a core, or one hardware thread of a core with SMT.
- **Pressure stall information (PSI)**: Kernel accounting of how long tasks waited for CPU, memory or I/O.

### Environment notes

- *Containers:* Inside a container, /proc/stat usually shows the whole host's CPUs, not the container's CPU limit.

Related: `load-average`, `cpu-time-split`, `reading-findings`


---

## 4. Load average  
`load-average` · v1 · cpu · visuals: run-queue, load-decay

*How many tasks were running, waiting for a CPU, or blocked in uninterruptible sleep, compared with the number of logical CPUs.*

### What it is

Linux's load average counts two kinds of tasks. Runnable tasks are running on a CPU or waiting for one. Tasks in uninterruptible sleep (state D) are blocked inside the kernel, almost always waiting for disk or network storage. Some kernel threads that sleep this way on purpose are left out.

These two kinds mean different things. Runnable tasks are CPU demand: when there are more of them than CPUs, some must wait their turn. D-state tasks use no CPU while they wait; they add to the load but are not competing for CPU time. A high load can come from CPU contention, from tasks blocked on I/O, or from both, and the load number alone cannot tell which.

The three numbers (1, 5 and 15 minutes) are exponentially decaying averages, updated about every 5 seconds. They are not simple averages over those periods: recent samples weigh most, and a burst still shows in the 1-minute figure for a while after it ends.

Load per logical CPU (the load divided by the number of logical CPUs) is a comparison, not a measurement of CPU utilisation. A value of 1 means the average number of runnable and blocked tasks equalled the number of logical CPUs; it does not mean the CPUs were fully used. For example, 8 tasks blocked on a slow disk give a load of about 8 on an 8-CPU machine whose CPUs are almost idle.

Above 1 per CPU, there were on average more runnable or blocked tasks than logical CPUs. That is CPU contention only if most of them were runnable. vmstat's `r` column counts runnable tasks and its `b` column counts blocked ones; CPU usage and iowait show the same split over time.

### Why it matters

When the runnable part of the load stays above the number of CPUs, tasks queue for CPU time and everything slows down. When the blocked part dominates, the CPUs may be idle while programs wait for storage: more CPUs would not help, but faster or less busy storage would.

Comparing the 1, 5 and 15-minute values shows the direction. A 1-minute value well above the 15-minute value means load is rising now; well below means it is easing off.

### How Montra measures it

Each sample reads `/proc/loadavg` (via `os.getloadavg`). The rule divides the 1-minute load by the number of logical CPUs. That per-CPU figure is the comparison described above, not CPU utilisation, which Montra measures separately.

It is a warning when that is at or above 1 per CPU in at least 80% of samples, and critical at or above 2 per CPU. It also compares the latest 1-minute and 15-minute values to report a trend, and notes when CPU usage was not high at the same time, which suggests tasks were waiting on I/O rather than computing.

Montra cannot tell runnable tasks from D-state tasks in the load figure itself. The iowait finding and the commands below help separate them.

### What each status means

- **critical**: Load stayed at twice the number of logical CPUs or more. That alone does not say whether tasks were competing for CPUs or blocked on I/O: high CPU usage at the same time points to CPU contention, while moderate CPU usage with high iowait points to tasks blocked on storage.
- **warning**: Load stayed at or above the number of logical CPUs: on average there were at least as many runnable or blocked tasks as CPUs. Blocked tasks were waiting for I/O; runnable tasks beyond the CPU count were waiting for a CPU. High CPU usage at the same time points to CPU contention; moderate CPU usage with iowait points to tasks blocked on storage.
- **ok**: Load stayed below the number of logical CPUs most of the time. That does not prove nothing waited: an average below 1 per CPU can still include short bursts, a few tasks blocked on I/O, or one thread limited by a single CPU. The iowait and CPU findings show those.
- **unknown**: Montra did not have enough samples of this metric to judge it: fewer than 10 values, or less than half the window covered. This is not a healthy result. The finding's checks show which requirement failed. An older agent, a gap in reporting or a very short window are the usual causes. Load is also unknown when the number of logical CPUs was not reported.

### Command: `cat /proc/loadavg`

Prints the load averages directly from the kernel. Compare them with the number of logical CPUs, which `nproc` prints.

Example output (illustrative, written by hand; not captured from a real machine):

```
6.12 4.87 2.95 9/812 48213
```

| Field | Meaning | Look for |
|---|---|---|
| 6.12 4.87 2.95 | Load averages over 1, 5 and 15 minutes. | Divide by the number of logical CPUs to compare. Above 1 per CPU means more runnable or blocked tasks than CPUs on average, not that the CPUs were fully used; vmstat shows which kind dominates. |
| 9/812 | Runnable scheduling entities (threads) right now / total threads. D-state tasks are not in the first number. |  |
| 48213 | The most recently created process ID. |  |

What to look for:

- 1-minute value well above the 15-minute value: load is rising now.
- High load but a small first number in the runnable/total field: the load is probably coming from D-state tasks.

Healthy: The 1-minute load below the number of logical CPUs, with vmstat's `b` near 0.


### Command: `vmstat 1 5`

Separates the two parts of load. `r` counts runnable tasks (CPU demand) and `b` counts tasks blocked in uninterruptible sleep (usually waiting for I/O), so together they show what a high load average is made of.

Example output (illustrative, written by hand; not captured from a real machine):

```
procs -----------memory---------- ---swap-- -----io---- -system-- -------cpu-------
 r  b   swpd   free   buff  cache   si   so    bi    bo   in   cs us sy id wa st gu
 1  6      0 412344 143920 5120512    0    0  9852    40 1310 2590  4  3 55 38  0  0
 0  7      0 410100 143920 5120540    0    0 10410    16 1295 2571  3  2 52 43  0  0
 1  6      0 409876 143928 5120544    0    0  9766    84 1402 2730  5  3 54 38  0  0
```

| Field | Meaning | Look for |
|---|---|---|
| r | Runnable tasks: running or waiting for a CPU. | Consistently above the CPU count: tasks are queuing for CPU time. |
| b | Tasks in uninterruptible sleep (D state), usually waiting for storage. | Consistently above 0: tasks are blocked on I/O. They raise the load without using CPU. |
| wa | Percent of CPU time idle while waiting for I/O. |  |

What to look for:

- In the example, `r` is small but `b` is 6 to 7 and `wa` is about 40%: the load comes from tasks blocked on disk, not from a CPU shortage.
- `r` well above the CPU count with low `id`: tasks are queuing for CPU time.
- Ignore the first line; it is an average since boot.

Healthy: `r` at or below the CPU count and `b` at 0.


### Command: `ps -eo stat,pid,comm | grep '^D'`

Lists processes that are in uninterruptible sleep right now.

Example output (illustrative, written by hand; not captured from a real machine):

```
D       812 jbd2/sdb1-8
D      4821 rsync
D+     5107 tar
```

| Field | Meaning | Look for |
|---|---|---|
| D, D+ | Process state: D is uninterruptible sleep; extra letters are flags (+ means foreground). |  |
| PID / command | Which process is blocked. |  |

What to look for:

- The same processes in D state every time you run it: they are stuck waiting, usually on a slow or overloaded disk, or an unresponsive network filesystem.
- No output: nothing is blocked at this moment (grep prints nothing).

Healthy: No output, or a process that appears only briefly.


### Terms

- **Runnable task**: A task that is running on a CPU or ready to run and waiting for one.
- **Uninterruptible sleep (D state)**: A task blocked inside the kernel, usually on I/O, that cannot be interrupted until the operation completes.
- **Exponentially decaying average**: An average in which older values count for progressively less, so it follows changes smoothly.

### Environment notes

- *Containers:* The load average inside a container is the whole host's load, not the container's.
- *WSL2:* Load reflects only the WSL2 virtual machine, compared against the CPUs Windows gives it, not what Windows itself is doing.

Related: `cpu-utilisation`, `iowait`


---

## 5. I/O wait  
`iowait` · v1 · cpu · visuals: cpu-timeline

*Time the CPUs sat idle while tasks waited for storage.*

### What it is

iowait is idle time. A CPU is counted as in iowait when it has nothing to run and at least one task that last ran on it is waiting for a disk operation. The CPU is free: if other work arrives it runs immediately, and that time stops counting as iowait.

That makes iowait a hint rather than a precise measurement. A busy CPU hides iowait: tasks may still be waiting for storage, but the CPU is counted as running other work. On machines with many CPUs, a waiting task is not on any CPU, so the kernel's per-CPU accounting is an approximation. The kernel documentation itself warns that iowait is unreliable.

### Why it matters

Programs waiting for storage are not making progress: queries, builds and page loads take longer even though the CPUs look idle. Sustained iowait usually means storage cannot keep up with the reads and writes being asked of it.

Low iowait does not prove storage is fine. When the CPUs are also busy, check disk activity and I/O pressure directly.

### How Montra measures it

Each sample reads the iowait share of CPU time over one second (from `/proc/stat`). Montra's CPU usage figure treats iowait as idle.

The rule judges the average over the window: 10% or more is a warning and 25% or more is critical. If the average is low but the 95th percentile reaches 10%, the finding is info (bursts of waiting).

### What each status means

- **critical**: The CPUs spent a quarter or more of their time idle, waiting for storage. Storage is very likely the bottleneck. Look at disk activity and which processes are doing I/O.
- **warning**: The CPUs often waited for storage. Storage may be limiting performance; the disk correlation finding shows whether the root disk's activity rose at the same time.
- **info**: iowait was mostly low, with short bursts. Brief bursts are normal during backups, updates or large file copies.
- **ok**: The CPUs rarely waited for storage. If CPUs were also busy, iowait may be hidden, so it is not a guarantee that storage is fast.
- **unknown**: Montra did not have enough samples of this metric to judge it: fewer than 10 values, or less than half the window covered. This is not a healthy result. The finding's checks show which requirement failed. An older agent, a gap in reporting or a very short window are the usual causes.

### Command: `vmstat 1 5`

Shows iowait (`wa`) next to the number of blocked tasks (`b`) and disk traffic (`bi`, `bo`), once a second.

Example output (illustrative, written by hand; not captured from a real machine):

```
procs -----------memory---------- ---swap-- -----io---- -system-- -------cpu-------
 r  b   swpd   free   buff  cache   si   so    bi    bo   in   cs us sy id wa st gu
 0  3      0 412344 143920 5120512    0    0   152 48210 1110 1990  2  3 62 33  0  0
 0  4      0 410100 143920 5120540    0    0    96 51332 1095 1971  2  2 60 36  0  0
```

| Field | Meaning | Look for |
|---|---|---|
| wa | Percent of CPU time idle while waiting for I/O. | Sustained double digits. |
| b | Tasks blocked waiting, usually for storage. |  |
| bi / bo | Blocks read / written per second. | Large bo with high wa: heavy writes are the cause. |

What to look for:

- High `wa` together with non-zero `b` and large `bi` or `bo`: storage is struggling with the volume of I/O.
- High `wa` with little `bi`/`bo`: each operation is slow (a failing disk, a congested network filesystem or throttled cloud storage).

Healthy: `wa` in low single digits and `b` at 0.

- *WSL2:* On WSL2 the disk is a virtual disk file on the Windows drive, so heavy Windows disk activity (updates, antivirus scans) can raise iowait inside WSL.

### Command: `cat /proc/pressure/io`

Shows I/O pressure: the share of recent time in which tasks were stalled waiting for I/O. It is more reliable than iowait because it measures the waiting tasks, not idle CPUs.

Example output (illustrative, written by hand; not captured from a real machine):

```
some avg10=31.20 avg60=24.84 avg300=9.73 total=912045832
full avg10=22.05 avg60=17.11 avg300=6.40 total=640122907
```

| Field | Meaning | Look for |
|---|---|---|
| some | Percent of time at least one task was stalled on I/O. | Above about 10 for minutes at a time. |
| full | Percent of time every non-idle task was stalled on I/O at once: no useful work was done. | Any sustained value: the machine was effectively stopped while waiting. |
| avg10 / avg60 / avg300 | Averages over the last 10, 60 and 300 seconds. |  |

What to look for:

- `full` well above 0: whole stretches of time when nothing could progress because of I/O.
- avg10 much higher than avg300: the problem is happening now.

Healthy: Both lines close to 0.

- *Standard Linux:* Needs kernel 4.20 or later with PSI enabled.
- *WSL2:* Available on current WSL2 kernels.

### Command: `pidstat -d 1 5`  (package: sysstat, needs root)

Shows which processes are reading and writing, and how long they waited for I/O, once a second.

Example output (illustrative, written by hand; not captured from a real machine):

```
03:20:41 PM   UID       PID   kB_rd/s   kB_wr/s kB_ccwr/s iodelay  Command
03:20:42 PM     0      4821      0.00  48120.00      0.00      87  rsync
03:20:42 PM   999      1290    312.00     96.00      0.00       4  postgres
```

| Field | Meaning | Look for |
|---|---|---|
| kB_rd/s / kB_wr/s | Kilobytes the process read / wrote per second. |  |
| iodelay | Clock ticks the process spent waiting for block I/O during the interval. | The processes waiting most for storage. |

What to look for:

- The process with the largest throughput or iodelay is the most likely cause of the waiting.

Healthy: No process with sustained high iodelay.

- *Standard Linux:* Provided by sysstat. Run it as root (with sudo) to see I/O of processes owned by other users.
- *WSL2:* sysstat is not installed by default on WSL2 Ubuntu. Install it with `sudo apt install sysstat`; it then works normally (steal always reads 0).

### Terms

- **iowait**: CPU idle time during which tasks were waiting for disk I/O.
- **I/O pressure**: The share of time tasks were stalled waiting for I/O (from /proc/pressure/io).

Related: `iowait-and-disk`, `disk-io`, `load-average`


---

## 6. User and system CPU time  
`cpu-time-split` · v1 · cpu · visuals: cpu-time-split

*Whether busy CPU time went to application code or to the kernel.*

### What it is

Busy CPU time is split by who was running. User time is application code: your program's own calculations. System time is the kernel doing work on a program's behalf: system calls, reading and writing files, the network stack, allocating memory and switching between tasks.

Most workloads spend most of their busy time in user space. A large system share means the programs keep asking the kernel to do things: many small reads or writes, heavy networking, frequent task switches, or memory management such as page faults.

### Why it matters

The split tells you where to look. High user time points to the application's own work: profile or optimise it, or add CPUs. High system time points to how the application uses the system: batching I/O, connection handling, or memory behaviour.

On an idle machine the split is meaningless, so Montra only interprets it when the CPUs were busy.

### How Montra measures it

Each sample records user and system time over one second (from `/proc/stat`). Interrupt handling (irq, softirq) is counted separately and is not part of system time here.

The rule only interprets the split when CPU usage was busy (its 95th percentile reached 75%). It then reports info: kernel-heavy when system time is at least half of user plus system time, otherwise application-heavy. Otherwise the finding is ok: not busy enough to matter.

### What each status means

- **info**: The CPUs were busy, and this tells you where the time went. Kernel-heavy suggests system calls, I/O or networking; application-heavy suggests the programs' own computation. Neither is a fault by itself.
- **ok**: The CPUs were not busy enough for the split to affect performance.
- **unknown**: Montra did not have enough samples of this metric to judge it: fewer than 10 values, or less than half the window covered. This is not a healthy result. The finding's checks show which requirement failed. An older agent, a gap in reporting or a very short window are the usual causes. Both user and system time are needed.

### Command: `mpstat 1 5`  (package: sysstat)

Shows the whole machine's CPU time split into user, system, interrupt, iowait, steal and idle, once a second.

Example output (illustrative, written by hand; not captured from a real machine):

```
03:31:10 PM  CPU    %usr   %nice    %sys %iowait    %irq   %soft  %steal  %guest  %gnice   %idle
03:31:11 PM  all   22.40    0.00   51.32    0.25    0.00    9.82    0.00    0.00    0.00   16.21
03:31:12 PM  all   21.95    0.00   52.10    0.00    0.00   10.13    0.00    0.00    0.00   15.82
```

| Field | Meaning | Look for |
|---|---|---|
| %usr | Application code. |  |
| %sys | Kernel code run for processes. | Higher than %usr on a busy machine. |
| %soft | Deferred interrupt work, much of it network packet processing. | High values on a busy network server. |

What to look for:

- In the example, %sys is more than twice %usr and %soft is about 10%: the kernel is doing most of the work, typical of heavy networking or many small I/O operations.

Healthy: On a busy machine, %usr usually larger than %sys.

- *WSL2:* sysstat is not installed by default on WSL2 Ubuntu. Install it with `sudo apt install sysstat`; it then works normally (steal always reads 0).

### Command: `pidstat -u 1 5`  (package: sysstat)

Shows user and system time per process, to find which program is making the kernel work.

Example output (illustrative, written by hand; not captured from a real machine):

```
03:32:01 PM   UID       PID    %usr %system  %guest   %wait    %CPU   CPU  Command
03:32:02 PM    33      2210   18.00   61.00    0.00    0.00   79.00     3  nginx
03:32:02 PM  1000      4821   41.00    2.00    0.00    0.00   43.00     1  python3
```

| Field | Meaning | Look for |
|---|---|---|
| %usr / %system | User and kernel time used by each process. | A process whose %system is much larger than its %usr. |

What to look for:

- A process with high %system is spending its time in system calls; that is where to look first.

Healthy: Busy processes mostly in %usr.

- *WSL2:* sysstat is not installed by default on WSL2 Ubuntu. Install it with `sudo apt install sysstat`; it then works normally (steal always reads 0).

### Command: `vmstat 1 5`

Shows interrupts (`in`) and context switches (`cs`) per second next to user (`us`) and system (`sy`) time.

Example output (illustrative, written by hand; not captured from a real machine):

```
procs -----------memory---------- ---swap-- -----io---- -system-- -------cpu-------
 r  b   swpd   free   buff  cache   si   so    bi    bo   in   cs us sy id wa st gu
 9  0      0 812344 143920 2120512    0    0     0    40 48310 391590 21 55 24  0  0  0
 8  0      0 812100 143920 2120540    0    0     0    16 47295 388571 22 54 24  0  0  0
```

| Field | Meaning | Look for |
|---|---|---|
| cs | Context switches per second: how often CPUs switch between tasks. | Hundreds of thousands per second together with high sy. |
| in | Interrupts per second, e.g. from network cards and timers. |  |
| us / sy | User and system CPU time. |  |

What to look for:

- Very high `cs` with high `sy`: many threads waking and sleeping, often lock contention or many small requests.

Healthy: `sy` well below `us` on a busy machine.


### Terms

- **User time**: CPU time spent running application code.
- **System time**: CPU time spent in the kernel on behalf of processes.
- **Context switch**: The CPU stopping one task and starting another.

Related: `cpu-utilisation`


---

## 7. CPU steal  
`cpu-steal` · v2 · cpu · visuals: steal-slices

*Time a virtual machine wanted to run but the hypervisor was running something else.*

### What it is

A virtual machine's CPUs are not real CPUs. The hypervisor shares physical CPUs between virtual machines and its own work. Steal time is time when one of this machine's virtual CPUs had work to do but the hypervisor was giving the physical CPU to something else.

Steal only exists in virtual machines, and only when the hypervisor reports it to the guest. KVM and Xen do, and so do most clouds. On physical machines it is always 0.

### Why it matters

Steal makes everything slower without any process inside the machine being responsible. The usual causes are noisy neighbours (other busy virtual machines on the same host) or an overcommitted host. Burstable cloud instance types are a different case: when they run out of CPU credits, the provider holds them to a baseline share of CPU. That is a limit on this machine, not contention from others, but on some platforms it also shows up as steal.

Nothing inside the machine fixes contention on the host. The options are outside: a different instance type, dedicated CPUs, moving to another host, or talking to the provider. If the steal comes from credit throttling, using less CPU lets credits build up again; the provider's console shows the credit balance.

### How Montra measures it

Each sample records the steal share of CPU time over one second (from `/proc/stat`). Montra's CPU usage figure counts steal as busy time.

An average of 5% or more is a warning, and 10% or more is critical.

### What each status means

- **critical**: This machine lost a tenth or more of its CPU time to the hypervisor. Everything ran noticeably slower for reasons outside the machine.
- **warning**: The hypervisor regularly took CPU time this machine wanted. Watch whether it lines up with slowdowns, and consider the hosting options.
- **ok**: Little or no steal was recorded. On some hypervisors (WSL2 among them) steal is never reported, so a constant 0 can also mean it is not measured.
- **unknown**: Montra did not have enough samples of this metric to judge it: fewer than 10 values, or less than half the window covered. This is not a healthy result. The finding's checks show which requirement failed. An older agent, a gap in reporting or a very short window are the usual causes.

### Command: `lscpu | grep -i hypervisor`

Shows whether Linux is running under a hypervisor, and which one. Steal is only possible if it is.

Example output (illustrative, written by hand; not captured from a real machine):

```
Hypervisor vendor:                       KVM
```

| Field | Meaning | Look for |
|---|---|---|
| Hypervisor vendor | The hypervisor this machine runs on, e.g. KVM, Xen, Microsoft or VMware. |  |

What to look for:

- No output: probably a physical machine, where steal is always 0.

Healthy: Not applicable: this identifies the environment.

- *WSL2:* Shows `Hypervisor vendor: Microsoft`, because WSL2 runs as a Hyper-V virtual machine.

### Command: `vmstat 1 5`

Shows steal (`st`) as a percentage of CPU time, once a second.

Example output (illustrative, written by hand; not captured from a real machine):

```
procs -----------memory---------- ---swap-- -----io---- -system-- -------cpu-------
 r  b   swpd   free   buff  cache   si   so    bi    bo   in   cs us sy id wa st gu
 4  0      0 812344 143920 2120512    0    0     0    40  910 1590 61  6 19  0 14  0
 3  0      0 812100 143920 2120540    0    0     0    16  895 1571 63  5 17  0 15  0
```

| Field | Meaning | Look for |
|---|---|---|
| st | Percent of time a virtual CPU waited while the hypervisor ran something else. | Sustained values of 5 or more. |

What to look for:

- In the example, st is around 15%: the machine is losing about a sixth of its CPU time, to other work on the host or, on a burstable instance, to a CPU credit limit.

Healthy: `st` at 0, or at most occasional low values.

- *WSL2:* `st` is always 0 on WSL2: the Hyper-V hypervisor does not report steal to the WSL kernel, even when Windows is busy.

### Command: `mpstat -P ALL 1 3`  (package: sysstat)

Shows steal for each virtual CPU separately (`%steal`).

Example output (illustrative, written by hand; not captured from a real machine):

```
03:40:01 PM  CPU    %usr   %nice    %sys %iowait    %irq   %soft  %steal  %guest  %gnice   %idle
03:40:02 PM  all   58.29    0.00    5.53    0.00    0.00    0.50   14.32    0.00    0.00   21.36
03:40:02 PM    0   60.00    0.00    6.00    0.00    0.00    1.00   15.00    0.00    0.00   18.00
03:40:02 PM    1   56.57    0.00    5.05    0.00    0.00    0.00   13.13    0.00    0.00   25.25
```

| Field | Meaning | Look for |
|---|---|---|
| %steal | Steal time for each virtual CPU. | Steal spread across all CPUs points to a contended host. |

What to look for:

- Steal on every CPU while this machine is busy: either the host does not have enough physical CPU for its guests, or a burstable instance has used up its CPU credits.

Healthy: `%steal` at or near 0 on every CPU.

- *WSL2:* sysstat is not installed by default on WSL2 Ubuntu. Install it with `sudo apt install sysstat`; it then works normally (steal always reads 0).

### Terms

- **Hypervisor**: Software that runs virtual machines and shares physical hardware between them.
- **Noisy neighbour**: Another virtual machine on the same host whose load slows yours down.

### Environment notes

- *WSL2:* Steal is not reported on WSL2, so Montra's steal check always reads 0 here. Contention with Windows shows up only as generally slower performance.
- *Containers:* Containers see the steal of the virtual machine they run in.

Related: `cpu-utilisation`


---

## 8. Linux memory and memory pressure  
`linux-memory` · v3 · memory · visuals: memory-composition

*Why little free memory is normal on Linux, and what genuine memory pressure looks like.*

### What it is

Linux puts otherwise unused memory to work as the page cache: copies of files that were recently read or written. Reading a cached file is far faster than reading it from disk. Clean cache can be dropped instantly when programs need the memory, so a healthy machine often shows very little free memory.

The number that matters is available memory: the kernel's estimate of how much memory new programs could use without swapping. It counts free memory, minus what the kernel keeps in reserve, plus the page cache and reclaimable kernel caches, holding back a share of each that it assumes cannot be freed without slowing the machine down.

When available memory runs low, the kernel reclaims memory. A background thread (kswapd) normally does this before memory runs out; programs only have to wait when it cannot keep up and they must reclaim memory themselves. That waiting is memory pressure, which `/proc/pressure/memory` measures. Reclaim drops clean cache (cheap now, but those files must be read from disk again later), writes out modified file data, and moves rarely used memory with no file behind it, mostly program memory, to swap if swap exists. If that is still not enough, the out-of-memory (OOM) killer ends a process to free memory.

The OOM killer chooses the process with the highest OOM score. The score is based mainly on how much memory the process uses (in RAM, in swap and for page tables) and is adjusted by its `oom_score_adj` setting, which administrators use to protect important services or mark expendable ones. The largest process is often chosen, but not necessarily. Inside a container or another memory-limited cgroup, the choice is made among that group's processes when the group reaches its own limit.

The kernel does not simply empty the cache first and swap afterwards. It balances reclaiming cache against swapping program memory, guided by how recently each was used and by the `vm.swappiness` setting. A machine can swap out idle program memory while plenty of cache remains. The memory illustration is a simplified model of this.

### Why it matters

Under memory pressure everything slows down: programs stall while the kernel reclaims memory, files that were cached must be read from disk again, and swapped-out memory has to be read back. If pressure continues, the OOM killer ends processes, and the one it picks may be an important service unless its OOM score has been adjusted.

Spotting pressure early leaves time to act: find which processes are growing, add memory, or limit what runs on the machine.

### How Montra measures it

Memory usage is (total − available) / total, from psutil's `virtual_memory`, which reads `/proc/meminfo`. Available memory (`MemAvailable`) already includes much of the page cache the kernel could reclaim, so cache mostly does not show up as used. Not all of it: the estimate keeps some cache back, and shared memory and tmpfs files count as cache yet cannot be dropped, so they stay in used. High usage in Montra therefore means little memory left, not a full cache.

The rule gives a warning when usage stays at or above 80% (in at least 80% of samples). Critical needs two things: usage sustained at or above 90%, and active swap-in (swap-in at or above 0.1 MB/s in at least a quarter of samples). Without swap activity it stays a warning. If swap activity was not reported, it is judged on usage alone.

### What each status means

- **critical**: Memory was almost exhausted and the kernel kept reading memory back from swap. Programs were waiting for memory: genuine pressure that hurts performance. Find the processes using the most memory.
- **warning**: Little memory was left for new work. Without swap-in activity the machine is not thrashing yet, but a further increase could lead to heavy swapping or the OOM killer.
- **ok**: Plenty of memory stayed available. Low free memory alone is normal, because available memory already includes most of the cache the kernel can reclaim.
- **unknown**: Montra did not have enough samples of this metric to judge it: fewer than 10 values, or less than half the window covered. This is not a healthy result. The finding's checks show which requirement failed.

### Command: `free -h`

Shows total, used, free, cached and available memory, and swap, in readable units.

Example output (illustrative, written by hand; not captured from a real machine):

```
               total        used        free      shared  buff/cache   available
Mem:            15Gi        11Gi       312Mi       410Mi       3.9Gi       3.6Gi
Swap:          4.0Gi       1.2Gi       2.8Gi
```

| Field | Meaning | Look for |
|---|---|---|
| used | Memory used by programs and the kernel, excluding buffers and cache. |  |
| free | Memory not used for anything. | Small values are normal; do not judge memory by this column. |
| buff/cache | Kernel buffers and the page cache. Most of it can be reclaimed. |  |
| available | Estimated memory available to new programs without swapping. | This is the column that matters. Below about 10% of total is tight. |
| Swap used | Memory currently moved out to swap: mostly program memory, plus any shared memory or tmpfs files. |  |

What to look for:

- `available` close to zero: real memory pressure.
- Small `free` but large `available`: healthy; the cache is doing its job.

Healthy: `available` is a comfortable share of `total`, whatever `free` says.

- *Containers:* Inside a container, free shows the host's memory, not the container's limit. The limit is in /sys/fs/cgroup/memory.max (cgroup v2).

### Command: `cat /proc/pressure/memory`

Shows memory pressure directly: the share of recent time tasks were stalled waiting for memory (reclaim, swap-in, re-reading dropped cache).

Example output (illustrative, written by hand; not captured from a real machine):

```
some avg10=18.33 avg60=12.07 avg300=4.15 total=95031822
full avg10=6.02 avg60=3.91 avg300=1.20 total=31228410
```

| Field | Meaning | Look for |
|---|---|---|
| some | Percent of time at least one task was stalled waiting for memory. | Sustained values above a few percent. |
| full | Percent of time all non-idle tasks were stalled at once. | Any sustained value means the machine was losing real work time to memory shortage. |

What to look for:

- `some` and `full` rising together: the kernel is struggling to find memory and programs are visibly slowed.
- High memory usage with pressure near 0: memory is full but not yet causing stalls.

Healthy: Both lines at or near 0.

- *Standard Linux:* Needs kernel 4.20 or later with PSI enabled.
- *WSL2:* Available on current WSL2 kernels.

### Command: `ps -eo pid,rss,comm --sort=-rss | head -6`

Lists the five processes with the most memory in RAM (resident set size).

Example output (illustrative, written by hand; not captured from a real machine):

```
    PID     RSS COMMAND
   1290 6291456 postgres
   4821 2097152 java
   2210  524288 node
    977  262144 dockerd
    612  131072 systemd-journal
```

| Field | Meaning | Look for |
|---|---|---|
| RSS | Resident memory of the process, in KiB. | The largest consumers, and whether they keep growing between runs. |

What to look for:

- A process that grows every time you check may have a memory leak.
- RSS counts shared memory in every process that uses it, so the total can exceed the machine's memory.

Healthy: The largest processes are the ones you expect, at stable sizes.


### Command: `grep oom_kill /proc/vmstat`

Prints the kernel's running total of OOM kills since the machine started.

Example output (illustrative, written by hand; not captured from a real machine):

```
oom_kill 3
```

| Field | Meaning | Look for |
|---|---|---|
| oom_kill | A cumulative count of OOM kills since boot, for the whole system, including kills caused by a container's own limit. It records no times and no process names. | A number that has grown since you last checked. |

What to look for:

- 0: no process has been killed for lack of memory since boot.
- Above 0: at least one OOM kill happened at some point since boot, not necessarily in the window you are investigating. The kernel log, for example `journalctl -k` or `dmesg`, has the time and process of each kill; run those yourself, they are not shown here as commands.

Healthy: 0, or a number that does not change.

- *Standard Linux:* Needs kernel 4.13 or later. The count restarts at 0 after a reboot.
- *Containers:* /proc/vmstat is not specific to the container: the count covers the whole host or virtual machine. memory.events shows the kills inside one cgroup.
- *WSL2:* Counts OOM kills inside the WSL2 virtual machine since it started. Windows itself is not included.

### Command: `cat /proc/self/cgroup`

Prints which cgroup this shell belongs to, and whether the system uses cgroup v2 or v1.

Example output (illustrative, written by hand; not captured from a real machine):

```
0::/system.slice/docker-4f1c2a9e.scope
```

| Field | Meaning | Look for |
|---|---|---|
| 0::path | A single line starting `0::` means cgroup v2. The path is where this process sits below the top of the hierarchy. | `0::/` inside a container: the container is the top of what it can see, so /sys/fs/cgroup holds its own files. |
| N:controller:path | Several numbered lines, one per controller such as `memory`, mean cgroup v1. |  |

What to look for:

- On a host, the path shows where a process's files live, for example /sys/fs/cgroup/system.slice/docker-4f1c2a9e.scope/memory.max. To look at a container from the host, read /proc/PID/cgroup for one of its processes instead of /proc/self/cgroup.

Healthy: Not applicable: this identifies the cgroup.

- *Containers:* On cgroup v1, /proc/self/cgroup has one line per controller, and memory files are under /sys/fs/cgroup/memory/ plus the path on the memory line, with other names: memory.limit_in_bytes, memory.usage_in_bytes, memory.oom_control (which includes an oom_kill count) and a memory.stat with different fields, such as cache and rss.

### Command: `cat /sys/fs/cgroup/memory.max /sys/fs/cgroup/memory.current`

Prints the memory limit and current usage, in bytes, of the cgroup at the top of /sys/fs/cgroup (cgroup v2): inside a container, usually the container itself.

Example output (illustrative, written by hand; not captured from a real machine):

```
2147483648
2093056000
```

| Field | Meaning | Look for |
|---|---|---|
| First line (memory.max) | The memory limit in bytes, or `max` for no limit. | A number: this cgroup, often a container, has its own limit. |
| Second line (memory.current) | Memory charged to the cgroup now, in bytes, including page cache used by its processes. | Close to memory.max: the cgroup is at its limit. |

What to look for:

- memory.current close to memory.max: the kernel reclaims within the cgroup, and kills inside it if reclaim is not enough, even if the host has memory to spare.
- memory.current includes file cache, so being near the limit is only a problem if reclaim cannot keep up; memory.events and memory.stat show whether it can.

Healthy: `max`, or memory.current comfortably below memory.max.

- *Standard Linux:* /sys/fs/cgroup is the top of the cgroup hierarchy this shell can see. Inside a container with its own cgroup namespace, common with Docker and Podman on cgroup v2, that is the container's own cgroup. On a host it is the root cgroup, which covers the whole machine and has no limit; a container's files are further down, at /sys/fs/cgroup followed by the path `cat /proc/PID/cgroup` shows for one of its processes.
- *Standard Linux:* The root cgroup has no memory.max, memory.current or memory.events, so on a host shell cat reports No such file or directory. That means you are reading the root, not that memory is unlimited everywhere.
- *Containers:* On cgroup v1, /proc/self/cgroup has one line per controller, and memory files are under /sys/fs/cgroup/memory/ plus the path on the memory line, with other names: memory.limit_in_bytes, memory.usage_in_bytes, memory.oom_control (which includes an oom_kill count) and a memory.stat with different fields, such as cache and rss.

### Command: `cat /sys/fs/cgroup/memory.events`

Prints how often a cgroup and the cgroups below it hit their memory limits, and how many OOM kills happened in them.

Example output (illustrative, written by hand; not captured from a real machine):

```
low 0
high 0
max 1824
oom 6
oom_kill 6
```

| Field | Meaning | Look for |
|---|---|---|
| max | Times usage reached memory.max and the kernel had to reclaim before it could continue. | Growing between runs: something keeps running into its limit. |
| oom | Times reclaim at the limit failed and the cgroup ran out of memory. |  |
| oom_kill | Processes killed by the OOM killer in this cgroup or below it. | Any increase: a cgroup limit caused a kill. |
| high / low | Times usage went above memory.high or below memory.low, softer limits that are often not set. |  |

What to look for:

- In the example, the limit was hit 1824 times and six processes were killed: the limit is too small for the workload or something in it is growing.
- The counts are hierarchical: they include every cgroup below this one, such as the services or nested containers inside it. memory.events.local, in the same directory, has the same fields for this cgroup alone.

Healthy: `oom` and `oom_kill` at 0, and `max` not growing.

- *Standard Linux:* /sys/fs/cgroup is the top of the cgroup hierarchy this shell can see. Inside a container with its own cgroup namespace, common with Docker and Podman on cgroup v2, that is the container's own cgroup. On a host it is the root cgroup, which covers the whole machine and has no limit; a container's files are further down, at /sys/fs/cgroup followed by the path `cat /proc/PID/cgroup` shows for one of its processes.
- *Standard Linux:* The root cgroup has no memory.max, memory.current or memory.events, so on a host shell cat reports No such file or directory. That means you are reading the root, not that memory is unlimited everywhere.
- *Standard Linux:* Older kernels, before memory.events.local existed, counted only the cgroup itself in memory.events.
- *Containers:* On cgroup v1, /proc/self/cgroup has one line per controller, and memory files are under /sys/fs/cgroup/memory/ plus the path on the memory line, with other names: memory.limit_in_bytes, memory.usage_in_bytes, memory.oom_control (which includes an oom_kill count) and a memory.stat with different fields, such as cache and rss.

### Command: `grep -E '^(anon|file|inactive_file|shmem|pgmajfault) ' /sys/fs/cgroup/memory.stat`

Prints the main parts of a cgroup's memory, in bytes: program memory, file cache and how much of the cache is easy to reclaim, plus major page faults.

Example output (illustrative, written by hand; not captured from a real machine):

```
anon 1503238553
file 541065216
shmem 8388608
inactive_file 402653184
pgmajfault 18342
```

| Field | Meaning | Look for |
|---|---|---|
| anon | Program memory (heap, stacks) that has no file behind it. It can only be freed by the program or moved to swap. | Most of memory.current: the programs themselves need the memory. |
| file | Page cache charged to this cgroup. |  |
| inactive_file | The part of the cache not used recently, the easiest to reclaim. | Large: there is still cache to drop before the programs are squeezed. |
| shmem | Shared memory and tmpfs files. Counted as cache, but it cannot be dropped, only swapped. |  |
| pgmajfault | Major page faults since the cgroup started: reads from disk or swap that a program had to wait for. | Growing quickly between runs. |

What to look for:

- Large `anon` with little `file` left: the cache has already been squeezed and further demand leads to swapping or OOM kills.
- Large `file` and `inactive_file`: usage looks high, but much of it is cache the kernel can drop.

Healthy: Room between memory.current and memory.max, or plenty of `inactive_file` to reclaim.

- *Standard Linux:* /sys/fs/cgroup is the top of the cgroup hierarchy this shell can see. Inside a container with its own cgroup namespace, common with Docker and Podman on cgroup v2, that is the container's own cgroup. On a host it is the root cgroup, which covers the whole machine and has no limit; a container's files are further down, at /sys/fs/cgroup followed by the path `cat /proc/PID/cgroup` shows for one of its processes.
- *Standard Linux:* memory.stat may not exist at the root cgroup: older kernels only provide it in child cgroups, so on a host shell grep can report No such file or directory. Where the root has it, it covers the whole machine.
- *Containers:* On cgroup v1, /proc/self/cgroup has one line per controller, and memory files are under /sys/fs/cgroup/memory/ plus the path on the memory line, with other names: memory.limit_in_bytes, memory.usage_in_bytes, memory.oom_control (which includes an oom_kill count) and a memory.stat with different fields, such as cache and rss.

### Terms

- **Page cache**: Memory holding recently used file contents, reclaimable when programs need memory.
- **Available memory**: The kernel's estimate of memory new programs can use without swapping.
- **OOM killer**: The kernel mechanism that ends the process with the highest OOM score when memory cannot be freed any other way.
- **OOM score**: A per-process value, mainly based on memory use and adjusted by oom_score_adj, that decides which process the OOM killer ends.

### Environment notes

- *WSL2:* WSL2 runs in a virtual machine that by default gets about half of Windows' memory (configurable with `memory=` in .wslconfig). Montra measures the virtual machine's memory, not Windows'.
- *Containers:* Containers can be killed for exceeding their own memory limit even when the host has memory to spare.

Related: `swap`


---

## 9. Swap  
`swap` · v2 · memory · visuals: swap-flow

*Why swap in use is often harmless, and why reading pages back from swap is not.*

### What it is

Swap is disk space (a partition or a file) where the kernel can move memory that has not been used recently and has no file of its own to go back to, freeing RAM for something more useful. That is mostly program memory, but also shared memory and files in tmpfs, which count as cache yet cannot be dropped. Ordinary cached files are never swapped: clean ones are simply dropped, because they already exist on disk, and modified ones are written back to their file.

Swap in use is not a problem by itself. Memory pages that a program touched once at startup and never again can sit in swap indefinitely at no cost.

The cost comes when a program needs a swapped-out page: it stops until the page is read back from swap. That wait is a major page fault, but not every major page fault is a swap-in: reading part of a memory-mapped file or program code from disk is one too. Swap-in, which Montra measures directly, is therefore the signal to watch. When the kernel keeps swapping pages out and reading them back in, the machine is thrashing: it spends its time moving memory instead of doing work.

`vm.swappiness` tells the kernel how willing it is to swap program memory rather than drop cache. A common default is 60, but the actual default depends on the distribution and configuration. It is not a percentage of RAM at which swapping starts, a common misunderstanding.

### Why it matters

Disk is thousands of times slower than RAM, even on fast SSDs. Steady swap-in makes programs stall unpredictably, which is often felt as the whole machine freezing.

A machine without swap is not wrong, but under memory pressure it has fewer options: the page cache is squeezed harder and the OOM killer acts sooner.

### How Montra measures it

Swap size and usage come from psutil's `swap_memory`. Swap-in and swap-out rates come from the kernel's `pswpin` and `pswpout` counters in `/proc/vmstat`, converted to MB/s between samples using the system's page size.

Every swap metric the rule relies on needs at least 10 values covering at least half the expected samples; a missing value is never treated as zero. The rule first needs swap size: without it the finding is unknown. No swap configured (latest size 0) is info. If swap is configured, it needs swap-in data, otherwise unknown.

Average swap-in of 1 MB/s or more is critical, and swap-in at or above 0.1 MB/s in at least a quarter of samples is a warning. Those two are judged even when swap usage is missing, because harmful swapping does not depend on it. Below them, telling idle pages in swap (info) from unused swap (ok) needs swap usage data; without it the finding is unknown.

### What each status means

- **critical**: Pages were constantly read back from swap: the machine was thrashing. Programs repeatedly stopped and waited for disk. Reduce memory use or add RAM.
- **warning**: The kernel kept reading pages back from swap. Memory is tight enough to slow programs down; check memory pressure and the largest processes.
- **info**: Either no swap is configured, or swap holds idle pages that are rarely read back. Idle pages in swap are harmless. Without swap, memory pressure leads to the OOM killer sooner.
- **ok**: No swap was in use and nothing was read back from it.
- **unknown**: Montra did not have enough swap data to judge it, where too sparse means fewer than 10 values or under half the window. Either swap size data was missing or too sparse; or swap is configured but swap-in data was missing or too sparse, so Montra cannot tell whether swap is being read back; or swap-in was low but swap usage data was missing or too sparse, so Montra cannot tell whether swap holds idle pages or is unused. An older agent is the usual cause. This is not a healthy result.

### Command: `swapon --show`

Lists the swap devices and files, their size and how much of each is in use.

Example output (illustrative, written by hand; not captured from a real machine):

```
NAME       TYPE      SIZE USED PRIO
/swap.img  file        4G 1.2G   -2
/dev/zram0 partition 3.8G   0B  100
```

| Field | Meaning | Look for |
|---|---|---|
| NAME / TYPE | The swap file or partition. `zram` devices are compressed swap in RAM, not on disk. |  |
| SIZE / USED | Capacity and current use. | Usage alone does not indicate a problem. |
| PRIO | Priority: higher-priority swap is used first. |  |

What to look for:

- No output: no swap is configured.

Healthy: Any amount used is fine as long as swap-in stays low (see vmstat).

- *WSL2:* WSL2 adds a swap disk by default (about a quarter of Windows' memory, configurable with `swap=` in .wslconfig). It appears as a disk such as /dev/sdc.

### Command: `vmstat 1 5`

Shows swap-in (`si`) and swap-out (`so`) every second, the clearest view of whether swapping is happening now.

Example output (illustrative, written by hand; not captured from a real machine):

```
procs -----------memory---------- ---swap-- -----io---- -system-- -------cpu-------
 r  b   swpd   free   buff  cache   si   so    bi    bo   in   cs us sy id wa st gu
 2  3 1258291  98312   2104 210512 4120 3890  4410  3990 1810 3120 12 18 31 39  0  0
 1  4 1262040  97120   2104 209880 3980 4210  4102  4300 1795 3044 10 19 30 41  0  0
```

| Field | Meaning | Look for |
|---|---|---|
| si | KiB per second read back from swap. | Non-zero line after line. |
| so | KiB per second written out to swap. |  |
| swpd | KiB of swap in use. |  |

What to look for:

- In the example, `si` and `so` are both about 4 MB/s, the cache is small and `wa` is high: classic thrashing.
- `swpd` large but `si` and `so` at 0: idle pages parked in swap, which is harmless.

Healthy: `si` and `so` at 0 in nearly every line.


### Command: `cat /proc/sys/vm/swappiness`

Prints vm.swappiness: how willing the kernel is to swap program memory instead of dropping cache.

Example output (illustrative, written by hand; not captured from a real machine):

```
60
```

| Field | Meaning | Look for |
|---|---|---|
| 60 | The current setting: 0 to 200 on kernels 5.8 and later, 0 to 100 before. Lower values prefer dropping cache; higher values swap more readily. |  |

What to look for:

- Not a threshold: 60 does not mean swapping starts at 60% memory use.

Healthy: Whatever value the distribution or administrator configured is usually fine; change it only for a measured reason.


### Terms

- **Swap-in**: Reading a page back from swap into RAM because a program needs it.
- **Major page fault**: A memory access that has to wait for data to be read from disk or swap, such as a swapped-out page or part of a memory-mapped file.
- **Thrashing**: Continuous swapping out and in, where the machine spends its time moving memory instead of working.
- **zram**: Compressed swap held in RAM; swapping costs CPU time instead of disk I/O.

### Environment notes

- *Standard Linux:* Some distributions use zram (compressed swap in RAM) by default. Montra counts it as swap activity, but swapping to zram costs CPU time rather than disk I/O.

Related: `linux-memory`


---

## 10. Disk space  
`disk-space` · v1 · disk · visuals: none

*How full the filesystem is, how fast it is filling, and why a full disk breaks so much.*

### What it is

A filesystem's usage is the space used by files divided by the space available to them. ext4 reserves about 5% of the space for the root user by default, so ordinary programs hit 100% while root still has a little room. `df` and Montra both report usage relative to the space ordinary programs can use.

Space is only freed when a file is deleted and no process still has it open. A deleted log file that a running program keeps writing to still uses space until the program closes it or restarts. This is why `du` (which adds up files it can find) and `df` (which asks the filesystem) sometimes disagree.

Growth rate matters as much as the current level. A disk at 70% growing by 5 GB an hour is more urgent than one at 85% that has not changed for months.

### Why it matters

When the root filesystem is full, almost everything that writes fails: logs stop, databases refuse writes or crash, package updates break halfway, and some services will not even start. Recovering is much harder than preventing it.

### How Montra measures it

Each sample reads the usage of the filesystem holding `/` with psutil's `disk_usage`, the same calculation `df` uses. Montra watches only this one filesystem.

The status comes from the latest sample, using the dashboard's thresholds: 80% is a warning and 90% is critical. For windows of 30 minutes or more, Montra also fits a straight line (least squares) to the used space over the window and reports the growth rate in GB per hour. If used space grew, it also reports the hours until full at that rate: free space divided by the growth rate. This is a straight-line projection from one window, and real growth is rarely steady. Neither number changes the status, because short windows are too noisy to rely on.

### What each status means

- **critical**: The filesystem is 90% or more full. Free space soon, before writes start failing: find the largest directories and any deleted files still held open.
- **warning**: The filesystem is 80% or more full. Check how fast it is growing and plan a clean-up or more space.
- **ok**: There is enough free space. If a growth rate is shown, check that the time until full is comfortably long.
- **unknown**: Montra did not have enough samples of this metric to judge it: fewer than 10 values, or less than half the window covered. This is not a healthy result. The finding's checks show which requirement failed.

### Command: `df -h {mount}`

Shows the size, used and available space of the filesystem holding the path.

Example output (illustrative, written by hand; not captured from a real machine):

```
Filesystem      Size  Used Avail Use% Mounted on
/dev/nvme0n1p2  234G  201G   21G  91% /
```

| Field | Meaning | Look for |
|---|---|---|
| Size / Used / Avail | Filesystem size, space used, and space available to ordinary users (reserved blocks excluded). |  |
| Use% | Used as a share of Used + Avail. | 80% and above deserves attention; 90% and above needs action. |
| Mounted on | Where the filesystem appears in the directory tree. |  |

What to look for:

- Used + Avail is less than Size: the difference is the space reserved for root.

Healthy: Use% comfortably below 80%.

- *WSL2:* Size is the virtual disk's maximum (often 1 TB), not the free space on the Windows drive that stores it. The Windows drive can fill up long before df shows the WSL disk as full.

### Command: `du -xh -d 1 {mount} | sort -h | tail -10`  (needs root)

Adds up the space used by each directory directly under the path, staying on the same filesystem, and shows the ten largest.

Example output (illustrative, written by hand; not captured from a real machine):

```
1.2G	/opt
3.4G	/home
8.9G	/usr
174G	/var
201G	/
```

| Field | Meaning | Look for |
|---|---|---|
| Size | Total space used by the directory and everything in it. |  |
| Path | The directory; the last line is the total for the path itself. |  |

What to look for:

- One directory much larger than expected; repeat the command on it to drill down (in the example, /var).
- On a large filesystem this can take minutes and reads many files.

Healthy: Sizes that match what you expect the machine to store.

- *Standard Linux:* Run it as root (with sudo), otherwise unreadable directories are skipped and the totals are too low.

### Command: `lsof +L1`  (package: lsof, needs root)

Lists files that have been deleted but are still held open by a process. Their space is not freed until the process closes them.

Example output (illustrative, written by hand; not captured from a real machine):

```
COMMAND   PID   USER  FD   TYPE DEVICE    SIZE/OFF NLINK    NODE NAME
java     4821    app   12w  REG  259,2 41875931136     0 1048601 /var/log/app/server.log (deleted)
```

| Field | Meaning | Look for |
|---|---|---|
| COMMAND / PID | The process holding the deleted file open. |  |
| SIZE/OFF | Size of the file in bytes. | Large values: space that will only return when this process closes the file. |
| NLINK | 0 means the file no longer has a name on disk. |  |

What to look for:

- In the example, a deleted 39 GB log is still open: restarting the process (or making it reopen its logs) frees the space.

Healthy: No large deleted files.

- *Standard Linux:* Run as root to see files held by every user's processes.

### Terms

- **Filesystem**: The structure that stores files on a device, e.g. ext4 or XFS.
- **Reserved blocks**: Space ext4 keeps for the root user so the system can keep working when users fill the disk.

Related: `inodes`, `disk-io`


---

## 11. Inodes  
`inodes` · v1 · disk · visuals: none

*Why a disk can report "No space left on device" while it still has free space.*

### What it is

Every file, directory and symbolic link needs an inode: a small record of its owner, permissions, timestamps and where its data is stored. The file's name lives in its directory; the inode holds everything else.

On ext4 the number of inodes is fixed when the filesystem is created, by default one for every 16 KiB of space. Millions of tiny files can use up every inode while plenty of space remains. Creating a file then fails with the same "No space left on device" error as a full disk.

Not every filesystem works this way. XFS creates inodes as needed, up to a limit. btrfs has no fixed count and reports 0 inodes, which means not reported rather than none left.

### Why it matters

Running out of inodes looks like a full disk to every program, but freeing large files does not help: only deleting files does. Typical culprits are session or cache directories, mail queues, build artefacts and package caches holding huge numbers of small files.

### How Montra measures it

Each sample reads the inode counts of the filesystem holding `/` with `statvfs`, the same numbers `df -i` shows. A filesystem that reports 0 inodes is treated as not reported, so the finding is unknown rather than 0%.

The status comes from the latest sample: 80% of inodes used is a warning and 90% is critical.

### What each status means

- **critical**: 90% or more of the inodes are used. Soon no new files can be created. Find the directories with the most files.
- **warning**: 80% or more of the inodes are used. Look for directories accumulating small files.
- **ok**: Plenty of inodes remain for new files.
- **unknown**: Montra had no inode data. Either the filesystem does not report inode counts (btrfs, many network and FUSE filesystems), or the samples came from an older agent. This is not a healthy result.

### Command: `df -i {mount}`

Shows the total, used and free inodes of the filesystem holding the path.

Example output (illustrative, written by hand; not captured from a real machine):

```
Filesystem      Inodes   IUsed  IFree IUse% Mounted on
/dev/sda1      6553600 6291402 262198   96% /
```

| Field | Meaning | Look for |
|---|---|---|
| Inodes / IUsed / IFree | Total, used and free inodes. |  |
| IUse% | Share of inodes in use. | Above 80%, especially if disk space Use% is much lower. |

What to look for:

- IUse% far higher than the space Use% from `df -h`: many small files.

Healthy: IUse% well below 80%.

- *Standard Linux:* btrfs shows 0 inodes; that means the count is not tracked, not that none are left.
- *WSL2:* WSL2's root filesystem is ext4 and reports inodes normally. Windows drives under /mnt (such as /mnt/c) are 9p mounts whose inode numbers are meaningless.

### Command: `du --inodes -x -d 1 {mount} | sort -n | tail -10`  (needs root)

Counts the files and directories under each directory directly below the path, staying on the same filesystem, and shows the ten with the most.

Example output (illustrative, written by hand; not captured from a real machine):

```
8120	/usr
15377	/home
6201544	/var
6291402	/
```

| Field | Meaning | Look for |
|---|---|---|
| Count | Number of inodes (files, directories, links) in the directory. |  |
| Path | The directory; the last line is the total. |  |

What to look for:

- One directory holding most of the inodes; repeat the command on it to drill down.

Healthy: No single directory holding millions of files unexpectedly.

- *Standard Linux:* Needs GNU du 8.22 or later for --inodes. Run as root for complete counts; it can take a while on large filesystems.

### Terms

- **Inode**: The record that describes one file or directory: owner, permissions, timestamps and data location.

Related: `disk-space`


---

## 12. Disk I/O  
`disk-io` · v1 · disk · visuals: io-path, io-queue

*How much the root disk read and wrote, and why the same numbers can be light for one device and overwhelming for another.*

### What it is

Disk work has two dimensions. Throughput (MB/s) is how much data moves. Operations per second (IOPS) is how many separate requests are made. Copying a large file needs high throughput but few operations; a database reading scattered rows needs many small operations but little throughput.

Devices differ enormously. A spinning hard disk manages roughly 100 to 200 random operations per second; an NVMe SSD can manage hundreds of thousands. The same 500 IOPS is trivial for one and overwhelming for the other.

When requests arrive faster than the device completes them, they queue. Each request then waits longer (higher latency, shown as await by iostat), tasks block in D state and iowait rises. The queue illustration is a simplified model: real devices serve several requests at once and reorder them.

Writes usually go to the page cache first and are written to disk later in batches, so write activity can appear after the program that caused it has moved on.

### Why it matters

Storage is often the slowest part of a system. When it saturates, everything that touches the disk slows down: queries, logins, builds, even starting programs.

Knowing whether the load is many small operations or large transfers tells you what would help: caching and faster random I/O for the first, more bandwidth for the second.

### How Montra measures it

The agent finds the block device holding `/` and reads its cumulative read and write counters (psutil's per-disk counters, from `/proc/diskstats`). It sends MB/s and IOPS calculated between samples. Only this one device is measured.

Average throughput of 50 MB/s or more, or 300 IOPS or more, is reported as info (heavy I/O); otherwise ok. This rule never gives a warning, because Montra does not know the device's capacity. The iowait correlation finding judges whether the activity hurt.

### What each status means

- **info**: The root disk was busy. Whether that is a problem depends on the device: check its latency and utilisation with iostat, and the iowait correlation finding.
- **ok**: Disk activity was light. If programs were still slow, the bottleneck is elsewhere or on a device Montra does not measure.
- **unknown**: Montra did not have enough samples of this metric to judge it: fewer than 10 values, or less than half the window covered. This is not a healthy result. The finding's checks show which requirement failed. Disk I/O is also unknown when the root filesystem has no block device of its own (for example overlay or network filesystems).

### Command: `iostat -d -x -y {device} 1 3`  (package: sysstat)

Shows extended statistics for one device every second, three times: operations, throughput, latency, queue size and utilisation. -y skips the first report, which would be an average since boot.

Example output (illustrative, written by hand; not captured from a real machine):

```
Device            r/s     rkB/s   rrqm/s  %rrqm r_await rareq-sz     w/s     wkB/s   wrqm/s  %wrqm w_await wareq-sz  aqu-sz  %util
sda             142.00   1136.00     0.00   0.00   18.42     8.00   61.00   9216.00    12.00  16.44   41.10   151.08    5.12  98.40
```

| Field | Meaning | Look for |
|---|---|---|
| r/s / w/s | Read and write operations per second (IOPS). |  |
| rkB/s / wkB/s | Kilobytes read and written per second. |  |
| r_await / w_await | Average time in milliseconds a read or write took, including time queued. | Tens of milliseconds on an SSD, or sharply rising values, mean requests are waiting. |
| aqu-sz | Average number of requests queued or in progress. | Persistently above 1 on a hard disk: requests are queuing. |
| %util | Share of time the device had at least one request in progress. | Near 100% on a hard disk means saturated. SSDs and NVMe serve many requests in parallel, so 100% there does not necessarily mean full. |

What to look for:

- In the example, a hard disk doing only 200 operations per second is at 98% utilisation with 18 to 41 ms latency: it is saturated.
- High await with low r/s and w/s: each operation is slow (a failing disk, or a cloud disk at its provisioned limit).

Healthy: Low await for the device type (a few ms for SSDs) and aqu-sz near 0.

- *Standard Linux:* Column names vary between sysstat versions; older versions show await and svctm instead of r_await and w_await. Recent versions add discard and flush columns, left out of the example.
- *WSL2:* sysstat is not installed by default on WSL2 Ubuntu. Install it with `sudo apt install sysstat`.
- *Virtual machines:* Cloud disks often have provisioned IOPS and throughput limits. At the limit, latency rises even though the numbers look modest.

### Command: `grep -w {device} /proc/diskstats`

Prints the kernel's raw counters for one device. No extra package is needed: run it twice and compare to see the rate.

Example output (illustrative, written by hand; not captured from a real machine):

```
   8       0 sda 26081 5782 3724658 57760 12716 15945 1600904 201595 0 54092 274704 819 124 1435968 309 3114 15038
```

| Field | Meaning | Look for |
|---|---|---|
| Field 4 (26081) | Reads completed since boot. |  |
| Field 6 (3724658) | Sectors read (512 bytes each). |  |
| Field 8 (12716) | Writes completed since boot. |  |
| Field 10 (1600904) | Sectors written. |  |
| Field 12 (0) | Requests in progress right now. | Persistently above 0: requests are outstanding. |
| Field 13 (54092) | Milliseconds spent doing I/O; its growth per second gives utilisation. |  |

What to look for:

- Run it twice a few seconds apart: the change in fields 4 and 8 divided by the seconds elapsed is the IOPS.

Healthy: Requests in progress (field 12) usually 0 or small.

- *WSL2:* WSL2's disks are virtual disk files on the Windows drive, named sda, sdb, sdc … Every one reports itself as rotational (ROTA 1) even when the Windows drive is an SSD, and its speed depends on the Windows drive and on what Windows is doing.

### Command: `lsblk -o NAME,TYPE,ROTA,SIZE,MOUNTPOINTS`

Lists block devices with whether they are rotational (spinning disks) and where they are mounted.

Example output (illustrative, written by hand; not captured from a real machine):

```
NAME        TYPE ROTA   SIZE MOUNTPOINTS
sda         disk    1   3.6T 
└─sda1      part    1   3.6T /srv/backup
nvme0n1     disk    0 476.9G 
├─nvme0n1p1 part    0     1G /boot/efi
└─nvme0n1p2 part    0 475.9G /
```

| Field | Meaning | Look for |
|---|---|---|
| ROTA | 1 for a rotational (spinning) disk, 0 for an SSD or NVMe. | A busy filesystem on a ROTA 1 device has far less I/O capacity. |
| MOUNTPOINTS | Where each partition is mounted. |  |

What to look for:

- Which physical device holds the filesystem you care about, and what kind of device it is.

Healthy: Not applicable: this identifies the hardware.

- *WSL2:* WSL2's disks are virtual disk files on the Windows drive, named sda, sdb, sdc … Every one reports itself as rotational (ROTA 1) even when the Windows drive is an SSD, and its speed depends on the Windows drive and on what Windows is doing.

### Terms

- **IOPS**: Input/output operations per second: how many separate read or write requests a device completes.
- **Throughput**: How much data is read or written per second.
- **Latency (await)**: How long a request takes to complete, including time waiting in the queue.

Related: `iowait-and-disk`, `iowait`, `disk-space`


---

## 13. Linking iowait to the disk  
`iowait-and-disk` · v3 · disk · visuals: correlation-scatter, io-path

*Whether the root disk was busy at the moments the CPUs were waiting for storage.*

### What it is

iowait says the CPUs were waiting for storage, but not which storage. If the root disk's activity rose and fell together with iowait, the root disk is a likely cause.

The correlation coefficient measures how closely two values move together, from -1 to 1. Near 1, high iowait and high disk activity happen at the same moments. Near 0, there is no consistent link. If one of the values never changes, the correlation cannot be calculated.

Correlation is not proof. Both could be driven by something else, such as a backup that also uses the network. And iowait can come from storage Montra does not measure: another disk, a network filesystem such as NFS (SMB waits may not be counted as iowait) or swap on a different device. That is why Montra reports a likely bottleneck, never a confirmed cause.

### Why it matters

Knowing which device the system waits on decides the fix: a faster or less busy disk, moving data elsewhere, or finding the process that hammers it. If the root disk was quiet, look elsewhere before buying faster storage.

### How Montra measures it

The rule only looks further when average iowait reached 10%; otherwise there is no bottleneck to explain (ok). It then pairs every sample that has both iowait and root-disk IOPS, and needs at least 10 pairs (otherwise unknown).

It computes the correlation between iowait and IOPS, and compares the average IOPS in samples with iowait of 10% or more against the others. It reports a likely bottleneck (warning) if the disk was busy (300 IOPS or 50 MB/s on average), the correlation was 0.5 or more, or IOPS were at least 1.5 times higher while waiting. Otherwise it reports info: iowait without matching root-disk activity. Every number used is kept in the finding.

### What each status means

- **warning**: The root disk was busy while the CPUs waited for storage, so it is a likely bottleneck. Confirm it with per-device statistics (iostat) before acting: this is a correlation, not proof.
- **info**: The CPUs waited for storage, but the root disk stayed quiet. The waiting most likely comes from storage Montra does not measure: another disk, a network filesystem or swap on another device.
- **ok**: iowait stayed low, so the CPUs were not held back waiting for storage.
- **unknown**: There were not enough samples with both iowait and disk I/O to compare them (at least 10 are needed), or iowait itself was missing. This is not a healthy result.

### Command: `iostat -d -x -y 1 3`  (package: sysstat)

Shows extended statistics for every device at once, to see which one is busy while iowait is high.

Example output (illustrative, written by hand; not captured from a real machine):

```
Device            r/s     rkB/s r_await     w/s     wkB/s w_await  aqu-sz  %util
nvme0n1          12.00    192.00    0.21    8.00     64.00    0.35    0.00   0.80
sda             188.00  24064.00   42.70    3.00     12.00   11.33    8.03  99.20
```

| Field | Meaning | Look for |
|---|---|---|
| Device | Each block device, including disks Montra does not measure. |  |
| r_await / w_await | Average latency per read or write, in milliseconds. | The device with high latency and high %util is where the waiting happens. |
| %util | Share of time the device was busy. |  |

What to look for:

- In the example, the root NVMe device is idle while sda (a backup disk) is saturated: the iowait comes from sda, which Montra does not measure.

Healthy: No device with sustained high latency while iowait is high.

- *Standard Linux:* The real output has more columns; the example shows the most useful ones.
- *WSL2:* sysstat is not installed by default on WSL2 Ubuntu. Install it with `sudo apt install sysstat`.

### Command: `findmnt -t nfs,nfs4,cifs,smb3,9p`

Lists mounted network and shared filesystems. No local disk shows waits on them, and whether those waits count as iowait depends on the filesystem and the kernel.

Example output (illustrative, written by hand; not captured from a real machine):

```
TARGET       SOURCE                  FSTYPE OPTIONS
/mnt/shared  files01:/export/shared  nfs4   rw,relatime,vers=4.2,hard,proto=tcp
```

| Field | Meaning | Look for |
|---|---|---|
| TARGET | Where the network filesystem is mounted. |  |
| SOURCE | The server and export it comes from. |  |
| OPTIONS | Mount options. `hard` means programs wait indefinitely if the server stops responding. |  |

What to look for:

- A network mount in use by the slow programs: a slow or unreachable server shows up as D-state processes, and for NFS usually as iowait too.
- `9p` mounts: on 6.x and older kernels their waits are not counted as iowait, so they can slow programs and raise the load average without raising iowait.

Healthy: No output, or network mounts whose servers respond quickly.

- *WSL2:* Windows drives (/mnt/c and others) are 9p mounts. Programs working on files under /mnt/c are much slower than on the Linux filesystem. That waiting does not appear on the root disk, and on WSL2's 6.x kernels it is not counted as iowait either.

### Command: `lsblk -o NAME,TYPE,ROTA,SIZE,MOUNTPOINTS`

Maps device names from iostat to the filesystems mounted on them, including swap.

Example output (illustrative, written by hand; not captured from a real machine):

```
NAME        TYPE ROTA   SIZE MOUNTPOINTS
sda         disk    1   3.6T 
└─sda1      part    1   3.6T /srv/backup
nvme0n1     disk    0 476.9G 
└─nvme0n1p2 part    0 475.9G /
```

| Field | Meaning | Look for |
|---|---|---|
| NAME | Device and partition names, as iostat shows them. |  |
| MOUNTPOINTS | Where each one is mounted; [SWAP] marks swap space. |  |

What to look for:

- Which filesystem lives on the busy device from iostat.

Healthy: Not applicable: this identifies the layout.

- *WSL2:* WSL2's disks are virtual disk files on the Windows drive, named sda, sdb, sdc … Every one reports itself as rotational (ROTA 1) even when the Windows drive is an SSD, and its speed depends on the Windows drive and on what Windows is doing.

### Terms

- **Correlation coefficient**: A number from -1 to 1 describing how consistently two measurements rise and fall together.
- **Network filesystem**: Files stored on another machine and accessed over the network, such as NFS or SMB.

Related: `iowait`, `disk-io`


---

## 14. Network errors and dropped packets  
`network-errors` · v3 · network · visuals: packet-path

*The difference between damaged packets (errors) and discarded packets (drops), and what each points to.*

### What it is

Every network interface keeps counters since boot. Two of them tell you about trouble, and they usually point to different causes.

Errors count packets the interface could not receive or send correctly. Typical examples are failed checksums (CRC errors), frames of the wrong length, lost carrier signal and collisions, so errors most often point to the physical layer: a faulty cable or connector, a failing card or switch port, Wi-Fi interference, or mismatched speed or duplex.

Drops count packets that were discarded, usually not because they were damaged. The most common reason is that packets arrived faster than the system took them from the card, so its receive buffer was full. Some kernels and drivers also count packets nobody wanted (for example a protocol nothing on the machine listens to) as drops, so a slow trickle can be harmless.

Exactly what goes into each counter depends on the kernel and the driver. In `/proc/net/dev`, which Montra reads, the receive drop count also includes missed packets (`missed` or `rx_missed_errors`): packets the card itself had no room for, a sign the machine is not keeping up with incoming traffic.

### Why it matters

Every lost packet has a cost. For TCP connections, lost packets are re-sent after a delay, so transfers slow down and requests take longer. For UDP (DNS, video, games, many metrics systems) the data is simply gone.

Errors rarely fix themselves: a bad cable or port gets worse. Frequent drops mean the machine or the interface is overloaded and needs tuning or more capacity.

### How Montra measures it

The agent reads error and drop counters for each interface (psutil's per-interface counters, from `/proc/net/dev`) and sends how much they increased since the previous sample, for receive and transmit. It skips loopback (lo) and veth container links, and sends at most 16 interfaces. The first sample after the agent starts has no previous reading, so its counts are unknown.

For each interface the rule adds up errors and drops over the intervals where both directions were known. Errors in at least 25% of intervals are critical; any errors are a warning; drops in at least 25% of intervals are a warning; any drops are info. The finding takes the worst interface and lists every interface.

### What each status means

- **critical**: Errors happened in a quarter or more of the intervals on at least one interface. That is a persistent fault: check cabling, the switch port, the network card and its speed and duplex settings.
- **warning**: Either some errors occurred (damaged packets, worth checking even when rare), or packets were dropped frequently because the interface or host could not keep up.
- **info**: A few packets were dropped. Occasional drops are common during traffic bursts or from unwanted packets and are not a problem by themselves.
- **ok**: No errors or drops on any reported interface during the window.
- **unknown**: Montra had no usable per-interface counters: the agent did not report them (an older agent), too few samples had them (fewer than 10, or under half the window), it reported no interfaces, or no complete interval was measured yet. This is not a healthy result.

### Command: `ip -s -s link show {interface}`

Shows the interface's packet counters since boot, with errors broken down by type.

Example output (illustrative, written by hand; not captured from a real machine):

```
2: eth0: <BROADCAST,MULTICAST,UP,LOWER_UP> mtu 1500 qdisc mq state UP mode DEFAULT group default qlen 1000
    link/ether 00:00:5e:00:53:01 brd ff:ff:ff:ff:ff:ff
    RX:  bytes  packets errors dropped  missed   mcast
    9182736451 7741203   1204     318       0   20114
    RX errors:  length    crc   frame    fifo overrun
                     0   1197       7       0       0
    TX:  bytes  packets errors dropped carrier collsns
    1203948112 3301228      0       0       0       0
    TX errors: aborted   fifo  window heartbt transns
                     0      0       0       0       2
```

| Field | Meaning | Look for |
|---|---|---|
| RX / TX errors | Receive and transmit errors as the driver reports them, such as damaged frames or failed transmissions. | Any value that keeps increasing. |
| RX / TX dropped | Packets discarded, usually for lack of buffer space. | A count rising quickly during busy periods. |
| missed | Packets the network card had no room for. |  |
| crc / frame / length | Kinds of receive errors: corrupted, misaligned or wrong-sized frames. | CRC errors point to cabling, connectors or interference. |
| carrier / collsns | Lost link signal / collisions. | Collisions on a full-duplex link mean a duplex mismatch. |

What to look for:

- In the example, almost all receive errors are CRC errors: a classic sign of a bad cable or port.
- Run it twice a minute apart: only counters that increase matter. Old errors may date from a problem fixed long ago.

Healthy: errors, dropped and missed at 0, or not increasing between runs.

- *WSL2:* WSL2's eth0 is a Hyper-V virtual network card (driver hv_netvsc). Cable, signal and duplex problems happen on Windows' physical adapter and never appear inside WSL; errors or drops here point to the virtual link or an overloaded host.

### Command: `ethtool {interface}`

Shows the negotiated link speed and duplex, and whether a link is detected.

Example output (illustrative, written by hand; not captured from a real machine):

```
Settings for eth0:
	Supported link modes:   1000baseT/Full
	Speed: 100Mb/s
	Duplex: Half
	Auto-negotiation: on
	Link detected: yes
```

| Field | Meaning | Look for |
|---|---|---|
| Speed | The speed the link negotiated. | Lower than the card and switch support (e.g. 100Mb/s on gigabit hardware) often means a damaged cable. |
| Duplex | Full: both directions at once. Half: one direction at a time. | Half duplex on a modern wired link usually means a negotiation problem and causes collisions. |
| Link detected | Whether there is a physical connection. |  |

What to look for:

- In the example, gigabit hardware has fallen back to 100Mb/s half duplex: replace the cable or check the switch port.

Healthy: Full duplex at the speed both ends support.

- *Standard Linux:* Some details need root; without it ethtool may print a permission error and show the rest. Wi-Fi interfaces report little here.
- *WSL2:* The virtual card reports a nominal speed (10000Mb/s, full duplex) that says nothing about the real network.

### Command: `ethtool -S {interface}`

Shows statistics the network driver keeps itself, when it provides them. Names and meanings vary between drivers; many virtual interfaces report few or none.

Example output (illustrative, written by hand; not captured from a real machine):

```
NIC statistics:
     rx_packets: 7741203
     rx_crc_errors: 1197
     rx_missed_errors: 0
     rx_no_buffer_count: 318
     tx_timeout_count: 0
```

| Field | Meaning | Look for |
|---|---|---|
| Counter names | Specific to each driver; they vary between network cards. |  |
| *_crc_errors | Corrupted frames received. | Physical-layer problems. |
| *no_buffer* / *missed* | Packets lost because receive buffers were full. | Overload: traffic arriving faster than it is processed. |

What to look for:

- Counters with non-zero values that grow between runs; search the driver name with the counter to learn exactly what it means.

Healthy: Error and buffer counters at 0 or not increasing.

- *WSL2:* Shows Hyper-V virtual card counters (tx_no_space, rx_comp_busy, …) instead of physical ones.

### Command: `nstat -a -s -z | grep -E 'TcpOutSegs|TcpRetransSegs|UdpInErrors|UdpRcvbufErrors'`

`nstat` reports the kernel's network statistics: IP, TCP, UDP and other protocol counters. This command keeps four of them, totals since boot for this network namespace: TCP segments sent and re-sent, and UDP receive errors.

Example output (illustrative, written by hand; not captured from a real machine):

```
TcpOutSegs                      48213004           0.0
TcpRetransSegs                  913552             0.0
UdpInErrors                     1840               0.0
UdpRcvbufErrors                 1840               0.0
```

| Field | Meaning | Look for |
|---|---|---|
| TcpRetransSegs | TCP segments sent again because they were lost or not acknowledged in time. | Compare with TcpOutSegs: above about 1% suggests packets are being lost, though some retransmissions are unnecessary (a timer firing too early, or packets reordered on the way). |
| UdpRcvbufErrors | UDP packets dropped because the receiving program did not read them fast enough. | Increasing values: a program cannot keep up with incoming UDP traffic. |

What to look for:

- In the example, about 1.9% of TCP segments were re-sent since boot: a sign that packets may be lost somewhere on the path. Check whether the count is still growing, and which peers it affects (`ss -tin`).

Healthy: Retransmissions well under 1% of sent segments, and no UDP buffer errors.

- *Standard Linux:* -s stops nstat from saving a history file, so it only reads. The last column is a rate estimate that usually reads 0.0 here and can be ignored.

### Command: `cat /proc/net/dev`

Lists every interface in this network namespace with its counters since boot, receive and transmit side by side.

Example output (illustrative, written by hand; not captured from a real machine):

```
Inter-|   Receive                                                |  Transmit
 face |bytes    packets errs drop fifo frame compressed multicast|bytes    packets errs drop fifo colls carrier compressed
    lo: 52113   601    0    0    0     0          0         0    52113     601    0    0    0     0       0          0
  eth0: 9182736451 7741203 1204 318 0  7          0     20114 1203948112 3301228    0    0    0     0       0          0
docker0: 81230  1022    0   12    0     0          0         0   402116    1630    0    0    0     0       0          0
```

| Field | Meaning | Look for |
|---|---|---|
| Interface names | Every interface this shell can see: physical cards, loopback, bridges, VPN and tunnel interfaces, and container links. | Which of them Montra reports: the agent leaves out `lo` and `veth*`, and lists at most 16. |
| Receive errs / drop | Receive errors as the driver reports them, such as damaged frames, and received packets discarded. The drop column also adds the packets the card missed (`rx_missed_errors`). | Receive problems point to the link, the sender or this machine not keeping up. |
| Transmit errs / drop | Transmit errors as the driver reports them, and packets discarded before sending, for example because a queue was full. | Transmit problems point to this machine's side: driver, queue or link. |
| frame / carrier | Sums of several kinds: frame adds length, overrun, CRC and frame errors; carrier adds carrier, aborted, window and heartbeat errors. | `ip -s -s link` shows each kind separately. |
| bytes / packets | Traffic since boot in each direction. | Run it twice and subtract to get a rate; there is no rate here. |

What to look for:

- Montra adds receive and transmit together. This file shows which direction the errors or drops were in.
- Run it twice a minute apart: only counters that grow matter now.

Healthy: errs and drop at 0, or not growing, on the interfaces that carry traffic.

- *Containers:* Inside a container this shows the container's own network namespace, usually eth0 and lo. With host networking it shows the host's interfaces instead.
- *WSL2:* In WSL2's default NAT mode this shows the virtual eth0, not Windows' adapters. Other networking modes can show different interfaces.

### Command: `ip -d link show {interface}`

Shows what kind of interface it is, such as a physical card, bridge, veth container link or tunnel, along with its state and MTU.

Example output (illustrative, written by hand; not captured from a real machine):

```
5: wg0: <POINTOPOINT,NOARP,UP,LOWER_UP> mtu 1420 qdisc noqueue state UNKNOWN mode DEFAULT group default qlen 1000
    link/none  promiscuity 0 allmulti 0 minmtu 0 maxmtu 2147483552
    wireguard addrgenmode none numtxqueues 1 numrxqueues 1
```

| Field | Meaning | Look for |
|---|---|---|
| Type on the third line | The kind of virtual interface, such as `bridge`, `veth`, `vlan`, `vxlan`, `tun` or `wireguard`. A physical card usually has no such word. | A virtual type: its counters describe software, not a cable. |
| state | Whether the link is up. `UNKNOWN` is normal for loopback and many tunnels. |  |
| mtu | The largest packet the interface sends. | A smaller MTU than the path needs can cause drops or stalls on tunnels. |
| parentbus / parentdev | The bus a card hangs off. `vmbus` means a Hyper-V virtual card, as on WSL2. |  |

What to look for:

- In the example, wg0 is a WireGuard tunnel: its errors and drops come from the tunnel software and the path beneath it, not a cable.

Healthy: Not applicable: this identifies the interface.

- *WSL2:* WSL2's eth0 shows `parentbus vmbus`: a Hyper-V virtual card.

### Command: `ss -tin`

Shows each open TCP connection with its round-trip time and how many segments it had to send again. TCP only: UDP traffic is not shown.

Example output (illustrative, written by hand; not captured from a real machine):

```
State  Recv-Q Send-Q    Local Address:Port      Peer Address:Port
ESTAB  0      0           192.0.2.10:52814    198.51.100.7:443
	 cubic wscale:7,7 rto:248 rtt:44.1/9.8 mss:1448 cwnd:10 bytes_sent:812004 retrans:0/37 segs_out:1260 segs_in:930
```

| Field | Meaning | Look for |
|---|---|---|
| rtt | Smoothed round-trip time and its variation, in milliseconds. | Much higher than usual for the same peer: delay somewhere on the path. |
| retrans | Segments being re-sent now / re-sent in total on this connection. | A total that is a noticeable share of segs_out: packets to or from that peer are probably being lost or badly delayed. |
| Send-Q / Recv-Q | Data waiting to be acknowledged by the peer, or waiting for the program to read it. | A growing Send-Q: the path or the peer is not keeping up. |

What to look for:

- Retransmissions to one peer only: the problem is most likely on the path to that peer or at its end, not this machine's interface.
- Retransmissions to every peer: look closer to this machine, at its interface, link or first router.

Healthy: rtt steady for each peer, and retrans small compared with segs_out.

- *Standard Linux:* Shows connections in this network namespace only. Without root, details of other users' connections may be missing.

### Terms

- **CRC error**: A received frame whose checksum does not match its contents: it was damaged on the way.
- **Duplex**: Whether a link can send and receive at the same time (full) or only one at a time (half).
- **Ring buffer**: Memory where the network card places incoming packets until the kernel collects them.
- **Retransmission**: TCP sending a segment again because the first copy was lost or not acknowledged in time.

### Environment notes

- *WSL2:* WSL2's eth0 is a Hyper-V virtual network card (driver hv_netvsc). Cable, signal and duplex problems happen on Windows' physical adapter and never appear inside WSL; errors or drops here point to the virtual link or an overloaded host.
- *Containers:* Inside a container the interface is one end of a virtual link (veth); errors there usually reflect the host's networking, not a cable.

Related: `reading-findings`

