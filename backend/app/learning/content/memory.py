"""Lessons: memory and swap."""

from app.learning.schemas import Command, EnvironmentNote, Lesson, OutputField, Term

UNKNOWN_NEEDS_DATA = (
    "Montra did not have enough samples of this metric to judge it: fewer than 10 values, or less "
    "than half the window covered. This is not a healthy result. The finding's checks show which "
    "requirement failed."
)

LINUX_MEMORY = Lesson(
    key="linux-memory",
    version=1,
    title="Linux memory and memory pressure",
    category="memory",
    summary="Why little free memory is normal on Linux, and what genuine memory pressure looks like.",
    visuals=["memory-composition"],
    concept=[
        "Linux puts otherwise unused memory to work as the page cache: copies of files that were "
        "recently read or written. Reading a cached file is far faster than reading it from disk. "
        "Clean cache can be dropped instantly when programs need the memory, so a healthy machine "
        "often shows very little free memory.",
        "The number that matters is available memory: the kernel's estimate of how much memory new "
        "programs could use without swapping. It counts free memory plus the cache and kernel "
        "buffers that can be reclaimed, minus what the kernel keeps in reserve.",
        "When available memory runs low, the kernel has to reclaim memory while programs wait. It "
        "drops clean cache (cheap now, but those files must be read from disk again later), writes "
        "out modified file data, and moves rarely used program memory to swap if swap exists. If "
        "that is still not enough, the out-of-memory (OOM) killer ends a process to free memory.",
        "The OOM killer chooses the process with the highest OOM score. The score is based mainly "
        "on how much memory the process uses (in RAM, in swap and for page tables) and is adjusted "
        "by its `oom_score_adj` setting, which administrators use to protect important services or "
        "mark expendable ones. The largest process is often chosen, but not necessarily. Inside a "
        "container or another memory-limited cgroup, the choice is made among that group's "
        "processes when the group reaches its own limit.",
        "The kernel does not simply empty the cache first and swap afterwards. It balances "
        "reclaiming cache against swapping program memory, guided by how recently each was used and "
        "by the `vm.swappiness` setting. A machine can swap out idle program memory while plenty of "
        "cache remains. The memory illustration is a simplified model of this.",
    ],
    why_it_matters=[
        "Under memory pressure everything slows down: programs stall while the kernel reclaims "
        "memory, files that were cached must be read from disk again, and swapped-out memory has to "
        "be read back. If pressure continues, the OOM killer ends processes, and the one it picks "
        "may be an important service unless its OOM score has been adjusted.",
        "Spotting pressure early leaves time to act: find which processes are growing, add memory, "
        "or limit what runs on the machine.",
    ],
    how_montra_measures=[
        "Memory usage is (total − available) / total, from psutil's `virtual_memory`, which reads "
        "`/proc/meminfo`. Reclaimable cache therefore never counts as used: high usage in Montra "
        "means genuinely little memory left.",
        "The rule gives a warning when usage stays at or above 80% (in at least 80% of samples). "
        "Critical needs two things: usage sustained at or above 90%, and active swap-in (swap-in at "
        "or above 0.1 MB/s in at least a quarter of samples). Without swap "
        "activity it stays a warning. If swap activity was not reported, it is judged on usage "
        "alone.",
    ],
    status_guidance={
        "critical": "Memory was almost exhausted and the kernel kept reading memory back from swap. Programs were waiting for memory: genuine pressure that hurts performance. Find the processes using the most memory.",
        "warning": "Little memory was left for new work. Without swap-in activity the machine is not thrashing yet, but a further increase could lead to heavy swapping or the OOM killer.",
        "ok": "Plenty of memory stayed available. Low free memory alone is normal because Montra does not count reclaimable cache as used.",
        "unknown": UNKNOWN_NEEDS_DATA,
    },
    commands=[
        Command(
            id="free-human",
            template="free -h",
            purpose="Shows total, used, free, cached and available memory, and swap, in readable units.",
            example_output=(
                "               total        used        free      shared  buff/cache   available\n"
                "Mem:            15Gi        11Gi       312Mi       410Mi       3.9Gi       3.6Gi\n"
                "Swap:          4.0Gi       1.2Gi       2.8Gi"
            ),
            output_fields=[
                OutputField(field="used", meaning="Memory used by programs and the kernel, excluding buffers and cache."),
                OutputField(field="free", meaning="Memory not used for anything.", look_for="Small values are normal; do not judge memory by this column."),
                OutputField(field="buff/cache", meaning="Kernel buffers and the page cache. Most of it can be reclaimed."),
                OutputField(field="available", meaning="Estimated memory available to new programs without swapping.", look_for="This is the column that matters. Below about 10% of total is tight."),
                OutputField(field="Swap used", meaning="Program memory currently moved out to swap."),
            ],
            look_for=[
                "`available` close to zero: real memory pressure.",
                "Small `free` but large `available`: healthy; the cache is doing its job.",
            ],
            healthy_looks_like="`available` is a comfortable share of `total`, whatever `free` says.",
            environment_notes=[
                EnvironmentNote(environment="container", note="Inside a container, free shows the host's memory, not the container's limit. The limit is in /sys/fs/cgroup/memory.max (cgroup v2)."),
            ],
        ),
        Command(
            id="psi-memory",
            template="cat /proc/pressure/memory",
            purpose="Shows memory pressure directly: the share of recent time tasks were stalled waiting for memory (reclaim, swap-in, re-reading dropped cache).",
            example_output=(
                "some avg10=18.33 avg60=12.07 avg300=4.15 total=95031822\n"
                "full avg10=6.02 avg60=3.91 avg300=1.20 total=31228410"
            ),
            output_fields=[
                OutputField(field="some", meaning="Percent of time at least one task was stalled waiting for memory.", look_for="Sustained values above a few percent."),
                OutputField(field="full", meaning="Percent of time all non-idle tasks were stalled at once.", look_for="Any sustained value means the machine was losing real work time to memory shortage."),
            ],
            look_for=[
                "`some` and `full` rising together: the kernel is struggling to find memory and programs are visibly slowed.",
                "High memory usage with pressure near 0: memory is full but not yet causing stalls.",
            ],
            healthy_looks_like="Both lines at or near 0.",
            environment_notes=[
                EnvironmentNote(environment="linux", note="Needs kernel 4.20 or later with PSI enabled."),
                EnvironmentNote(environment="wsl2", note="Available on current WSL2 kernels."),
            ],
        ),
        Command(
            id="ps-top-memory",
            template="ps -eo pid,rss,comm --sort=-rss | head -6",
            purpose="Lists the five processes with the most memory in RAM (resident set size).",
            example_output=(
                "    PID     RSS COMMAND\n"
                "   1290 6291456 postgres\n"
                "   4821 2097152 java\n"
                "   2210  524288 node\n"
                "    977  262144 dockerd\n"
                "    612  131072 systemd-journal"
            ),
            output_fields=[
                OutputField(field="RSS", meaning="Resident memory of the process, in KiB.", look_for="The largest consumers, and whether they keep growing between runs."),
            ],
            look_for=[
                "A process that grows every time you check may have a memory leak.",
                "RSS counts shared memory in every process that uses it, so the total can exceed the machine's memory.",
            ],
            healthy_looks_like="The largest processes are the ones you expect, at stable sizes.",
        ),
    ],
    terms=[
        Term(term="Page cache", definition="Memory holding recently used file contents, reclaimable when programs need memory."),
        Term(term="Available memory", definition="The kernel's estimate of memory new programs can use without swapping."),
        Term(term="OOM killer", definition="The kernel mechanism that ends the process with the highest OOM score when memory cannot be freed any other way."),
        Term(term="OOM score", definition="A per-process value, mainly based on memory use and adjusted by oom_score_adj, that decides which process the OOM killer ends."),
    ],
    environment_notes=[
        EnvironmentNote(environment="wsl2", note="WSL2 runs in a virtual machine that by default gets about half of Windows' memory (configurable with `memory=` in .wslconfig). Montra measures the virtual machine's memory, not Windows'."),
        EnvironmentNote(environment="container", note="Containers can be killed for exceeding their own memory limit even when the host has memory to spare."),
    ],
    related=["swap"],
)

SWAP = Lesson(
    key="swap",
    version=1,
    title="Swap",
    category="memory",
    summary="Why swap in use is often harmless, and why reading pages back from swap is not.",
    visuals=["swap-flow"],
    concept=[
        "Swap is disk space (a partition or a file) where the kernel can move program memory that "
        "has not been used recently, freeing RAM for something more useful. Only program memory "
        "goes to swap; cached files are simply dropped, because they already exist on disk.",
        "Swap in use is not a problem by itself. Memory pages that a program touched once at "
        "startup and never again can sit in swap indefinitely at no cost.",
        "The cost comes when a program needs a swapped-out page: it stops until the page is read "
        "back from disk (a major page fault). Swap-in is therefore the signal to watch. When the "
        "kernel keeps swapping pages out and reading them back in, the machine is thrashing: it "
        "spends its time moving memory instead of doing work.",
        "`vm.swappiness` tells the kernel how willing it is to swap program memory rather than drop "
        "cache. A common default is 60, but the actual default depends on the distribution and "
        "configuration. It is not a percentage of RAM at which swapping starts, a common "
        "misunderstanding.",
    ],
    why_it_matters=[
        "Disk is thousands of times slower than RAM, even on fast SSDs. Steady swap-in makes "
        "programs stall unpredictably, which is often felt as the whole machine freezing.",
        "A machine without swap is not wrong, but under memory pressure it has fewer options: the "
        "page cache is squeezed harder and the OOM killer acts sooner.",
    ],
    how_montra_measures=[
        "Swap size and usage come from psutil's `swap_memory`. Swap-in and swap-out rates come from "
        "the kernel's `pswpin` and `pswpout` counters in `/proc/vmstat`, converted to MB/s between "
        "samples using the system's page size.",
        "Every swap metric the rule relies on needs at least 10 values covering at least half the "
        "expected samples; a missing value is never treated as zero. The rule first needs swap size: "
        "without it the finding is unknown. No swap configured (latest size 0) is info. If swap is "
        "configured, it needs swap-in data, otherwise unknown.",
        "Average swap-in of 1 MB/s or more is critical, and swap-in at or above 0.1 MB/s in at least "
        "a quarter of samples is a warning. Those two are judged even when swap usage is missing, "
        "because harmful swapping does not depend on it. Below them, telling idle pages in swap "
        "(info) from unused swap (ok) needs swap usage data; without it the finding is unknown.",
    ],
    status_guidance={
        "critical": "Pages were constantly read back from swap: the machine was thrashing. Programs repeatedly stopped and waited for disk. Reduce memory use or add RAM.",
        "warning": "The kernel kept reading pages back from swap. Memory is tight enough to slow programs down; check memory pressure and the largest processes.",
        "info": "Either no swap is configured, or swap holds idle pages that are rarely read back. Idle pages in swap are harmless. Without swap, memory pressure leads to the OOM killer sooner.",
        "ok": "No swap was in use and nothing was read back from it.",
        "unknown": "Montra did not have enough swap data to judge it, where too sparse means fewer than 10 values or under half the window. Either swap size data was missing or too sparse; or swap is configured but swap-in data was missing or too sparse, so Montra cannot tell whether swap is being read back; or swap-in was low but swap usage data was missing or too sparse, so Montra cannot tell whether swap holds idle pages or is unused. An older agent is the usual cause. This is not a healthy result.",
    },
    commands=[
        Command(
            id="swapon-show",
            template="swapon --show",
            purpose="Lists the swap devices and files, their size and how much of each is in use.",
            example_output=(
                "NAME       TYPE      SIZE USED PRIO\n"
                "/swap.img  file        4G 1.2G   -2\n"
                "/dev/zram0 partition 3.8G   0B  100"
            ),
            output_fields=[
                OutputField(field="NAME / TYPE", meaning="The swap file or partition. `zram` devices are compressed swap in RAM, not on disk."),
                OutputField(field="SIZE / USED", meaning="Capacity and current use.", look_for="Usage alone does not indicate a problem."),
                OutputField(field="PRIO", meaning="Priority: higher-priority swap is used first."),
            ],
            look_for=["No output: no swap is configured."],
            healthy_looks_like="Any amount used is fine as long as swap-in stays low (see vmstat).",
            environment_notes=[
                EnvironmentNote(environment="wsl2", note="WSL2 adds a swap disk by default (about a quarter of Windows' memory, configurable with `swap=` in .wslconfig). It appears as a disk such as /dev/sdc."),
            ],
        ),
        Command(
            id="vmstat-swap",
            template="vmstat 1 5",
            purpose="Shows swap-in (`si`) and swap-out (`so`) every second, the clearest view of whether swapping is happening now.",
            example_output=(
                "procs -----------memory---------- ---swap-- -----io---- -system-- -------cpu-------\n"
                " r  b   swpd   free   buff  cache   si   so    bi    bo   in   cs us sy id wa st gu\n"
                " 2  3 1258291  98312   2104 210512 4120 3890  4410  3990 1810 3120 12 18 31 39  0  0\n"
                " 1  4 1262040  97120   2104 209880 3980 4210  4102  4300 1795 3044 10 19 30 41  0  0"
            ),
            output_fields=[
                OutputField(field="si", meaning="KiB per second read back from swap.", look_for="Non-zero line after line."),
                OutputField(field="so", meaning="KiB per second written out to swap."),
                OutputField(field="swpd", meaning="KiB of swap in use."),
            ],
            look_for=[
                "In the example, `si` and `so` are both about 4 MB/s, the cache is small and `wa` is high: classic thrashing.",
                "`swpd` large but `si` and `so` at 0: idle pages parked in swap, which is harmless.",
            ],
            healthy_looks_like="`si` and `so` at 0 in nearly every line.",
        ),
        Command(
            id="swappiness",
            template="cat /proc/sys/vm/swappiness",
            purpose="Prints vm.swappiness: how willing the kernel is to swap program memory instead of dropping cache.",
            example_output="60",
            output_fields=[
                OutputField(field="60", meaning="The current setting: 0 to 200 on kernels 5.8 and later, 0 to 100 before. Lower values prefer dropping cache; higher values swap more readily."),
            ],
            look_for=["Not a threshold: 60 does not mean swapping starts at 60% memory use."],
            healthy_looks_like="Whatever value the distribution or administrator configured is usually fine; change it only for a measured reason.",
        ),
    ],
    terms=[
        Term(term="Swap-in", definition="Reading a page back from swap into RAM because a program needs it."),
        Term(term="Major page fault", definition="A memory access that has to wait for data to be read from disk."),
        Term(term="Thrashing", definition="Continuous swapping out and in, where the machine spends its time moving memory instead of working."),
        Term(term="zram", definition="Compressed swap held in RAM; swapping costs CPU time instead of disk I/O."),
    ],
    environment_notes=[
        EnvironmentNote(environment="linux", note="Some distributions use zram (compressed swap in RAM) by default. Montra counts it as swap activity, but swapping to zram costs CPU time rather than disk I/O."),
    ],
    related=["linux-memory"],
)

LESSONS = (LINUX_MEMORY, SWAP)
