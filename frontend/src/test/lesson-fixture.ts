import type { Lesson, LessonSummary } from "@/api/types"

/**
 * Lesson responses exactly as the backend returns them (recorded from GET /api/v1/lessons and
 * GET /api/v1/lessons/load-average), typed as object literals so TypeScript reports any field
 * the frontend types lack or do not expect.
 */

/** All 14 lessons, in learning order. */
export const REAL_LESSONS: LessonSummary[] = [
  {
    "key": "reading-findings",
    "version": 1,
    "title": "Reading an investigation",
    "category": "basics",
    "summary": "How Montra turns stored measurements into findings, and how to read statuses, percentiles and checks.",
    "visuals": [
      "sample-strip"
    ]
  },
  {
    "key": "evidence-coverage",
    "version": 1,
    "title": "Evidence coverage and gaps",
    "category": "evidence",
    "summary": "Whether Montra received enough samples to judge the window, and where data is missing.",
    "visuals": [
      "coverage-strip"
    ]
  },
  {
    "key": "cpu-utilisation",
    "version": 1,
    "title": "CPU utilisation",
    "category": "cpu",
    "summary": "How busy the CPUs were, and whether that was sustained or just brief spikes.",
    "visuals": [
      "cpu-timeline",
      "sample-strip"
    ]
  },
  {
    "key": "load-average",
    "version": 1,
    "title": "Load average",
    "category": "cpu",
    "summary": "How many tasks were running, waiting for a CPU, or blocked in uninterruptible sleep, compared with the number of logical CPUs.",
    "visuals": [
      "run-queue",
      "load-decay"
    ]
  },
  {
    "key": "iowait",
    "version": 1,
    "title": "I/O wait",
    "category": "cpu",
    "summary": "Time the CPUs sat idle while tasks waited for storage.",
    "visuals": [
      "cpu-timeline"
    ]
  },
  {
    "key": "cpu-time-split",
    "version": 1,
    "title": "User and system CPU time",
    "category": "cpu",
    "summary": "Whether busy CPU time went to application code or to the kernel.",
    "visuals": [
      "cpu-time-split"
    ]
  },
  {
    "key": "cpu-steal",
    "version": 1,
    "title": "CPU steal",
    "category": "cpu",
    "summary": "Time a virtual machine wanted to run but the hypervisor was running something else.",
    "visuals": [
      "steal-slices"
    ]
  },
  {
    "key": "linux-memory",
    "version": 1,
    "title": "Linux memory and memory pressure",
    "category": "memory",
    "summary": "Why little free memory is normal on Linux, and what genuine memory pressure looks like.",
    "visuals": [
      "memory-composition"
    ]
  },
  {
    "key": "swap",
    "version": 1,
    "title": "Swap",
    "category": "memory",
    "summary": "Why swap in use is often harmless, and why reading pages back from swap is not.",
    "visuals": [
      "swap-flow"
    ]
  },
  {
    "key": "disk-space",
    "version": 1,
    "title": "Disk space",
    "category": "disk",
    "summary": "How full the filesystem is, how fast it is filling, and why a full disk breaks so much.",
    "visuals": []
  },
  {
    "key": "inodes",
    "version": 1,
    "title": "Inodes",
    "category": "disk",
    "summary": "Why a disk can report \"No space left on device\" while it still has free space.",
    "visuals": []
  },
  {
    "key": "disk-io",
    "version": 1,
    "title": "Disk I/O",
    "category": "disk",
    "summary": "How much the root disk read and wrote, and why the same numbers can be light for one device and overwhelming for another.",
    "visuals": [
      "io-path",
      "io-queue"
    ]
  },
  {
    "key": "iowait-and-disk",
    "version": 1,
    "title": "Linking iowait to the disk",
    "category": "disk",
    "summary": "Whether the root disk was busy at the moments the CPUs were waiting for storage.",
    "visuals": [
      "correlation-scatter",
      "io-path"
    ]
  },
  {
    "key": "network-errors",
    "version": 1,
    "title": "Network errors and dropped packets",
    "category": "network",
    "summary": "The difference between damaged packets (errors) and discarded packets (drops), and what each points to.",
    "visuals": [
      "packet-path"
    ]
  }
]

/** Load average (v1): every section, including status guidance, commands, terms and environment notes. */
export const REAL_LOAD_AVERAGE_LESSON: Lesson = {
  "key": "load-average",
  "version": 1,
  "title": "Load average",
  "category": "cpu",
  "summary": "How many tasks were running, waiting for a CPU, or blocked in uninterruptible sleep, compared with the number of logical CPUs.",
  "visuals": [
    "run-queue",
    "load-decay"
  ],
  "concept": [
    "Linux's load average counts two kinds of tasks. Runnable tasks are running on a CPU or waiting for one. Tasks in uninterruptible sleep (state D) are blocked inside the kernel, almost always waiting for disk or network storage. Some kernel threads that sleep this way on purpose are left out.",
    "These two kinds mean different things. Runnable tasks are CPU demand: when there are more of them than CPUs, some must wait their turn. D-state tasks use no CPU while they wait; they add to the load but are not competing for CPU time. A high load can come from CPU contention, from tasks blocked on I/O, or from both, and the load number alone cannot tell which.",
    "The three numbers (1, 5 and 15 minutes) are exponentially decaying averages, updated about every 5 seconds. They are not simple averages over those periods: recent samples weigh most, and a burst still shows in the 1-minute figure for a while after it ends.",
    "Load per logical CPU (the load divided by the number of logical CPUs) is a comparison, not a measurement of CPU utilisation. A value of 1 means the average number of runnable and blocked tasks equalled the number of logical CPUs; it does not mean the CPUs were fully used. For example, 8 tasks blocked on a slow disk give a load of about 8 on an 8-CPU machine whose CPUs are almost idle.",
    "Above 1 per CPU, there were on average more runnable or blocked tasks than logical CPUs. That is CPU contention only if most of them were runnable. vmstat's `r` column counts runnable tasks and its `b` column counts blocked ones; CPU usage and iowait show the same split over time."
  ],
  "why_it_matters": [
    "When the runnable part of the load stays above the number of CPUs, tasks queue for CPU time and everything slows down. When the blocked part dominates, the CPUs may be idle while programs wait for storage: more CPUs would not help, but faster or less busy storage would.",
    "Comparing the 1, 5 and 15-minute values shows the direction. A 1-minute value well above the 15-minute value means load is rising now; well below means it is easing off."
  ],
  "how_montra_measures": [
    "Each sample reads `/proc/loadavg` (via `os.getloadavg`). The rule divides the 1-minute load by the number of logical CPUs. That per-CPU figure is the comparison described above, not CPU utilisation, which Montra measures separately.",
    "It is a warning when that is at or above 1 per CPU in at least 80% of samples, and critical at or above 2 per CPU. It also compares the latest 1-minute and 15-minute values to report a trend, and notes when CPU usage was not high at the same time, which suggests tasks were waiting on I/O rather than computing.",
    "Montra cannot tell runnable tasks from D-state tasks in the load figure itself. The iowait finding and the commands below help separate them."
  ],
  "status_guidance": {
    "critical": "Load stayed at twice the number of logical CPUs or more. That alone does not say whether tasks were competing for CPUs or blocked on I/O: high CPU usage at the same time points to CPU contention, while moderate CPU usage with high iowait points to tasks blocked on storage.",
    "warning": "Load stayed at or above the number of logical CPUs: on average there were at least as many runnable or blocked tasks as CPUs. Blocked tasks were waiting for I/O; runnable tasks beyond the CPU count were waiting for a CPU. High CPU usage at the same time points to CPU contention; moderate CPU usage with iowait points to tasks blocked on storage.",
    "ok": "Load stayed below the number of logical CPUs most of the time. That does not prove nothing waited: an average below 1 per CPU can still include short bursts, a few tasks blocked on I/O, or one thread limited by a single CPU. The iowait and CPU findings show those.",
    "unknown": "Montra did not have enough samples of this metric to judge it: fewer than 10 values, or less than half the window covered. This is not a healthy result. The finding's checks show which requirement failed. An older agent, a gap in reporting or a very short window are the usual causes. Load is also unknown when the number of logical CPUs was not reported."
  },
  "commands": [
    {
      "id": "proc-loadavg",
      "template": "cat /proc/loadavg",
      "purpose": "Prints the load averages directly from the kernel. Compare them with the number of logical CPUs, which `nproc` prints.",
      "package": null,
      "needs_root": false,
      "example_output": "6.12 4.87 2.95 9/812 48213",
      "output_fields": [
        {
          "field": "6.12 4.87 2.95",
          "meaning": "Load averages over 1, 5 and 15 minutes.",
          "look_for": "Divide by the number of logical CPUs to compare. Above 1 per CPU means more runnable or blocked tasks than CPUs on average, not that the CPUs were fully used; vmstat shows which kind dominates."
        },
        {
          "field": "9/812",
          "meaning": "Runnable scheduling entities (threads) right now / total threads. D-state tasks are not in the first number.",
          "look_for": null
        },
        {
          "field": "48213",
          "meaning": "The most recently created process ID.",
          "look_for": null
        }
      ],
      "look_for": [
        "1-minute value well above the 15-minute value: load is rising now.",
        "High load but a small first number in the runnable/total field: the load is probably coming from D-state tasks."
      ],
      "healthy_looks_like": "The 1-minute load below the number of logical CPUs, with vmstat's `b` near 0.",
      "environment_notes": [],
      "placeholders": []
    },
    {
      "id": "vmstat-run-queue",
      "template": "vmstat 1 5",
      "purpose": "Separates the two parts of load. `r` counts runnable tasks (CPU demand) and `b` counts tasks blocked in uninterruptible sleep (usually waiting for I/O), so together they show what a high load average is made of.",
      "package": null,
      "needs_root": false,
      "example_output": "procs -----------memory---------- ---swap-- -----io---- -system-- -------cpu-------\n r  b   swpd   free   buff  cache   si   so    bi    bo   in   cs us sy id wa st gu\n 1  6      0 412344 143920 5120512    0    0  9852    40 1310 2590  4  3 55 38  0  0\n 0  7      0 410100 143920 5120540    0    0 10410    16 1295 2571  3  2 52 43  0  0\n 1  6      0 409876 143928 5120544    0    0  9766    84 1402 2730  5  3 54 38  0  0",
      "output_fields": [
        {
          "field": "r",
          "meaning": "Runnable tasks: running or waiting for a CPU.",
          "look_for": "Consistently above the CPU count: tasks are queuing for CPU time."
        },
        {
          "field": "b",
          "meaning": "Tasks in uninterruptible sleep (D state), usually waiting for storage.",
          "look_for": "Consistently above 0: tasks are blocked on I/O. They raise the load without using CPU."
        },
        {
          "field": "wa",
          "meaning": "Percent of CPU time idle while waiting for I/O.",
          "look_for": null
        }
      ],
      "look_for": [
        "In the example, `r` is small but `b` is 6 to 7 and `wa` is about 40%: the load comes from tasks blocked on disk, not from a CPU shortage.",
        "`r` well above the CPU count with low `id`: tasks are queuing for CPU time.",
        "Ignore the first line; it is an average since boot."
      ],
      "healthy_looks_like": "`r` at or below the CPU count and `b` at 0.",
      "environment_notes": [],
      "placeholders": []
    },
    {
      "id": "ps-d-state",
      "template": "ps -eo stat,pid,comm | grep '^D'",
      "purpose": "Lists processes that are in uninterruptible sleep right now.",
      "package": null,
      "needs_root": false,
      "example_output": "D       812 jbd2/sdb1-8\nD      4821 rsync\nD+     5107 tar",
      "output_fields": [
        {
          "field": "D, D+",
          "meaning": "Process state: D is uninterruptible sleep; extra letters are flags (+ means foreground).",
          "look_for": null
        },
        {
          "field": "PID / command",
          "meaning": "Which process is blocked.",
          "look_for": null
        }
      ],
      "look_for": [
        "The same processes in D state every time you run it: they are stuck waiting, usually on a slow or overloaded disk, or an unresponsive network filesystem.",
        "No output: nothing is blocked at this moment (grep prints nothing)."
      ],
      "healthy_looks_like": "No output, or a process that appears only briefly.",
      "environment_notes": [],
      "placeholders": []
    }
  ],
  "terms": [
    {
      "term": "Runnable task",
      "definition": "A task that is running on a CPU or ready to run and waiting for one."
    },
    {
      "term": "Uninterruptible sleep (D state)",
      "definition": "A task blocked inside the kernel, usually on I/O, that cannot be interrupted until the operation completes."
    },
    {
      "term": "Exponentially decaying average",
      "definition": "An average in which older values count for progressively less, so it follows changes smoothly."
    }
  ],
  "environment_notes": [
    {
      "environment": "container",
      "note": "The load average inside a container is the whole host's load, not the container's."
    },
    {
      "environment": "wsl2",
      "note": "Load reflects only the WSL2 virtual machine, compared against the CPUs Windows gives it, not what Windows itself is doing."
    }
  ],
  "related": [
    "cpu-utilisation",
    "iowait"
  ]
}
