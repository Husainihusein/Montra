"""Lessons: reading investigations (not tied to a single rule)."""

from app.learning.schemas import Command, EnvironmentNote, Lesson, OutputField, Term

READING_FINDINGS = Lesson(
    key="reading-findings",
    version=1,
    title="Reading an investigation",
    category="basics",
    summary="How Montra turns stored measurements into findings, and how to read statuses, percentiles and checks.",
    visuals=["sample-strip"],
    concept=[
        "An investigation looks back over a window of stored samples for one host. Montra expects "
        "the agent to send a sample about every 6 seconds (a configured interval), so it expects "
        "about 150 samples in a 15-minute window. The real number can be lower when the agent "
        "paused or stopped; the evidence coverage finding reports it. Each "
        "check (a rule) looks at a few metrics across the whole window and produces a finding: a "
        "status, what was measured, how the rule decided, and where the evidence is.",
        "Statuses, from most to least severe: `critical` needs attention now; `warning` is probably a "
        "problem or heading towards one; `info` is notable but not a problem by itself; `ok` means the "
        "check was evaluated and nothing was wrong. `unknown` means the check could not be evaluated, "
        "usually because there was not enough data. Unknown never means healthy.",
        "A window is summarised in a few standard ways. The mean is the average. The 95th percentile "
        "(p95) is the value that 95% of samples were at or below: only the highest 5% were above it, "
        "so it describes the busy moments without being dominated by a single spike. The peak is the "
        "single highest sample, and latest is the most recent one.",
        "Sustained means most of the time, not once. Montra calls a level sustained when samples were "
        "at or above it in at least 80% of the window. A CPU that hits 100% for a few seconds is "
        "normal; a CPU that stays there is not.",
        "Every finding lists the checks behind it. A check states one condition, such as "
        "\"average swap-in at or above 1 MB/s\", and compares the measured value with its threshold. "
        "It is shown as Yes (the condition was met), No (it was not) or Not evaluated (its data was "
        "missing). Yes does not mean good: whether a met condition is a problem depends on the "
        "condition. The status follows directly from which conditions were met, so you can always "
        "retrace the decision.",
    ],
    why_it_matters=[
        "A dashboard shows the present. An investigation explains a period: what happened, how bad "
        "it was and for how long. Knowing exactly how a conclusion was reached lets you judge it "
        "yourself, including when a rule does not fit your machine.",
        "The limits are common starting points, not universal truths. A database server that keeps "
        "85% of its memory in use may be perfectly healthy; a laptop at the same level may not be. "
        "Reading the checks tells you which number crossed which line, so you can decide.",
    ],
    how_montra_measures=[
        "Rules are deterministic: the same stored samples always produce the same findings. Each "
        "investigation records the engine version, each finding records its rule version, and the "
        "limits that were used are stored with the evidence summary.",
        "The overall status combines the health findings. It is critical, warning or info if any "
        "health finding is (the most severe wins). Otherwise it is unknown if any health check "
        "could not be evaluated, because a host can only be called healthy when every check could "
        "be evaluated. It is ok only when every health finding is ok. The evidence "
        "coverage finding describes the data rather than the host, so it does not count. The "
        "number of unknown findings is always shown next to the overall status.",
    ],
    commands=[
        Command(
            id="vmstat-overview",
            template="vmstat 1 5",
            purpose=(
                "Prints one line per second for five seconds summarising processes, memory, swap, "
                "disk activity and CPU time. It is a good first look at a Linux machine, and covers "
                "most of what Montra's rules examine."
            ),
            example_output=(
                "procs -----------memory---------- ---swap-- -----io---- -system-- -------cpu-------\n"
                " r  b   swpd   free   buff  cache   si   so    bi    bo   in   cs us sy id wa st gu\n"
                " 1  0      0 812344 143920 2120512    0    0    52    40  310  590  3  2 95  0  0  0\n"
                " 0  0      0 812100 143920 2120540    0    0     0    16  295  571  2  1 97  0  0  0\n"
                " 2  0      0 811876 143928 2120544    0    0     0    84  402  730  6  2 92  0  0  0\n"
                " 0  0      0 811900 143928 2120548    0    0     0     0  280  550  1  1 98  0  0  0\n"
                " 1  0      0 811650 143936 2120552    0    0     0    12  330  610  4  2 94  0  0  0"
            ),
            output_fields=[
                OutputField(field="r", meaning="Tasks that are runnable: running on a CPU or waiting for one.", look_for="Consistently more than the number of CPUs means tasks are queuing for CPU time."),
                OutputField(field="b", meaning="Tasks blocked in uninterruptible sleep, almost always waiting for disk or network storage.", look_for="Non-zero for several seconds points to slow storage."),
                OutputField(field="swpd / free / buff / cache", meaning="Swap in use, unused memory, and memory used for buffers and the page cache, in KiB.", look_for="Low free memory alone is normal: Linux uses spare memory as cache."),
                OutputField(field="si / so", meaning="Memory swapped in from and out to disk per second (KiB/s).", look_for="Sustained non-zero si means programs are waiting for memory to be read back from swap."),
                OutputField(field="bi / bo", meaning="Blocks read from and written to block devices per second.", look_for="Compare with wa: heavy I/O plus high wa suggests storage is the bottleneck."),
                OutputField(field="us / sy / id / wa / st", meaning="Percent of CPU time in user code, the kernel, idle, idle waiting for I/O, and stolen by a hypervisor.", look_for="Low id with high us or sy means busy CPUs; high wa means waiting for storage."),
                OutputField(field="gu", meaning="Time running guest virtual machines (only in newer versions of vmstat).", look_for=None),
            ],
            look_for=[
                "Ignore the first line: it is an average since boot, not the current state.",
                "r much larger than the number of CPUs for every line: CPU saturation.",
                "b above zero together with high wa: processes are waiting for storage.",
                "si and so non-zero line after line: active swapping (memory pressure).",
            ],
            healthy_looks_like="r at or below the number of CPUs, b at 0, si and so at 0, id well above 0 and wa near 0.",
            environment_notes=[
                EnvironmentNote(environment="linux", note="vmstat is part of procps and installed on nearly every distribution. Older versions have no gu column."),
                EnvironmentNote(environment="wsl2", note="Works normally. st (steal) is always 0 on WSL2 because the hypervisor does not report it to the Linux kernel."),
            ],
        ),
    ],
    terms=[
        Term(term="Sample", definition="One snapshot of a host's metrics, sent by the agent about every 6 seconds."),
        Term(term="Window", definition="The period an investigation examines, e.g. the 15 minutes ending now."),
        Term(term="95th percentile (p95)", definition="The value 95% of samples were at or below. Only the highest 5% exceeded it."),
        Term(term="Sustained", definition="At or above a level in at least 80% of samples in the window."),
        Term(term="Threshold", definition="The value at which a check changes status, e.g. CPU usage of 75% for a warning."),
    ],
    related=["evidence-coverage", "cpu-utilisation"],
)

LESSONS = (READING_FINDINGS,)
