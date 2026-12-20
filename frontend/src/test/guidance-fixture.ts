import type { FindingGuidance } from "@/api/types"

/**
 * Guidance responses exactly as the backend returns them, typed as object literals so
 * TypeScript reports any field the frontend types lack or do not expect.
 *
 * The first three were recorded from GET /api/v1/investigations/{id}/findings/{finding_id}/guidance
 * on a WSL2 dev machine (guidance version 1). The responses contain no host name.
 */

/** Investigation 2, finding 16: cpu.load, ok (the same finding as in REAL_INVESTIGATION). */
export const REAL_OK_GUIDANCE: FindingGuidance = {
  "investigation_id": 2,
  "finding_id": 16,
  "rule_id": "cpu.load",
  "rule_version": 1,
  "status": "ok",
  "window_start": "2026-12-19T07:52:02.071201Z",
  "window_end": "2026-12-19T08:07:02.071201Z",
  "current_state_note": "These commands show the system as it is now. They cannot show what happened during the investigation window, so their output is not evidence about that window: use it to check whether the condition is still present.",
  "lesson": {
    "key": "load-average",
    "version": 1,
    "title": "Load average",
    "category": "cpu",
    "summary": "How many tasks were running, waiting for a CPU, or blocked in uninterruptible sleep, compared with the number of logical CPUs."
  },
  "guidance": {
    "version": 1,
    "variant": "within-capacity",
    "understand": {
      "meaning": [
        "Most of the time, fewer tasks were running, waiting for a CPU or blocked on I/O than this machine has logical CPUs.",
        "That is a healthy load. It does not rule out short bursts, a few tasks blocked on I/O, or one program limited by a single CPU; the CPU usage and iowait findings show those."
      ],
      "measured": [
        {
          "key": "load_1_per_core.mean",
          "metric": "load_1_per_core",
          "label": "1-minute load per CPU (average)",
          "value": 0.06,
          "unit": "per cpu",
          "aggregation": "mean"
        },
        {
          "key": "load_1_per_core.max",
          "metric": "load_1_per_core",
          "label": "1-minute load per CPU (peak)",
          "value": 0.28,
          "unit": "per cpu",
          "aggregation": "max"
        },
        {
          "key": "logical_cores.latest",
          "metric": "logical_cores",
          "label": "Logical CPUs",
          "value": 8,
          "unit": "cpus",
          "aggregation": "latest"
        }
      ]
    },
    "learn": {
      "focus": [
        "Load per logical CPU below 1 means the average number of runnable and blocked tasks stayed below the number of CPUs. It is a comparison with capacity, not a measure of how busy the CPUs were."
      ],
      "terms": [
        {
          "term": "Runnable task",
          "definition": "A task that is running on a CPU or ready to run and waiting for one.",
          "lesson": "load-average"
        },
        {
          "term": "Exponentially decaying average",
          "definition": "An average in which older values count for progressively less, so it follows changes smoothly.",
          "lesson": "load-average"
        }
      ],
      "lessons": [
        {
          "key": "load-average",
          "version": 1,
          "title": "Load average",
          "category": "cpu",
          "summary": "How many tasks were running, waiting for a CPU, or blocked in uninterruptible sleep, compared with the number of logical CPUs."
        },
        {
          "key": "cpu-utilisation",
          "version": 1,
          "title": "CPU utilisation",
          "category": "cpu",
          "summary": "How busy the CPUs were, and whether that was sustained or just brief spikes."
        }
      ],
      "related_findings": []
    },
    "investigate": [
      {
        "id": "check-now",
        "why": "If programs feel slow now, this shows whether tasks are waiting for CPUs or I/O at this moment.",
        "command": {
          "lesson": "load-average",
          "command": {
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
          "values": {}
        },
        "readings": [
          {
            "if_you_see": "`r` at or below the number of logical CPUs and `b` at 0.",
            "it_could_mean": "Load is still within capacity.",
            "next": null
          },
          {
            "if_you_see": "`r` or `b` consistently high.",
            "it_could_mean": "Something has changed since the window. Investigate the last few minutes to capture it.",
            "next": null
          }
        ]
      }
    ],
    "interpret": {
      "hypotheses": [],
      "limitations": [
        "Load averages respond slowly, so a burst shorter than a minute barely raises them."
      ]
    },
    "resolve": {
      "summary": "Nothing to fix.",
      "actions": []
    }
  },
  "lesson_guidance": null
}

/** Investigation 2, finding 20: memory.pressure, which has no guidance yet (lesson fallback). */
export const REAL_FALLBACK_GUIDANCE: FindingGuidance = {
  "investigation_id": 2,
  "finding_id": 20,
  "rule_id": "memory.pressure",
  "rule_version": 1,
  "status": "ok",
  "window_start": "2026-12-19T07:52:02.071201Z",
  "window_end": "2026-12-19T08:07:02.071201Z",
  "current_state_note": "These commands show the system as it is now. They cannot show what happened during the investigation window, so their output is not evidence about that window: use it to check whether the condition is still present.",
  "lesson": {
    "key": "linux-memory",
    "version": 1,
    "title": "Linux memory and memory pressure",
    "category": "memory",
    "summary": "Why little free memory is normal on Linux, and what genuine memory pressure looks like."
  },
  "guidance": null,
  "lesson_guidance": "Plenty of memory stayed available. Low free memory alone is normal because Montra does not count reclaimable cache as used."
}

/** Investigation 3, finding 32: cpu.load, unknown (an old-agent window without load readings). */
export const REAL_UNKNOWN_GUIDANCE: FindingGuidance = {
  "investigation_id": 3,
  "finding_id": 32,
  "rule_id": "cpu.load",
  "rule_version": 1,
  "status": "unknown",
  "window_start": "2026-12-19T06:15:00Z",
  "window_end": "2026-12-19T06:30:00Z",
  "current_state_note": "These commands show the system as it is now. They cannot show what happened during the investigation window, so their output is not evidence about that window: use it to check whether the condition is still present.",
  "lesson": {
    "key": "load-average",
    "version": 1,
    "title": "Load average",
    "category": "cpu",
    "summary": "How many tasks were running, waiting for a CPU, or blocked in uninterruptible sleep, compared with the number of logical CPUs."
  },
  "guidance": {
    "version": 1,
    "variant": "not-enough-data",
    "understand": {
      "meaning": [
        "Montra did not receive enough load readings in this window to judge it.",
        "This is neither a healthy result nor a confirmed problem: there is too little evidence. The evidence coverage finding shows how much data arrived."
      ],
      "measured": []
    },
    "learn": {
      "focus": [
        "Montra judges a metric only when it has at least 10 values covering at least half of the window, so that a handful of samples cannot decide a finding."
      ],
      "terms": [
        {
          "term": "Coverage",
          "definition": "Samples received divided by samples expected for the window.",
          "lesson": "evidence-coverage"
        },
        {
          "term": "Gap",
          "definition": "A period longer than three expected intervals with no samples.",
          "lesson": "evidence-coverage"
        }
      ],
      "lessons": [
        {
          "key": "evidence-coverage",
          "version": 1,
          "title": "Evidence coverage and gaps",
          "category": "evidence",
          "summary": "Whether Montra received enough samples to judge the window, and where data is missing."
        }
      ],
      "related_findings": [
        {
          "finding_id": 27,
          "rule_id": "evidence.coverage",
          "title": "Some metrics are missing",
          "status": "info"
        }
      ]
    },
    "investigate": [
      {
        "id": "agent-running",
        "why": "Checks whether the agent is running now.",
        "command": {
          "lesson": "evidence-coverage",
          "command": {
            "id": "pgrep-agent",
            "template": "pgrep -a -f system_info.py",
            "purpose": "Lists running processes whose command line contains system_info.py: the Montra agent. It only lists processes; it never signals them.",
            "package": null,
            "needs_root": false,
            "example_output": "48213 python system_info.py",
            "output_fields": [
              {
                "field": "48213",
                "meaning": "The process ID (PID) of the agent.",
                "look_for": null
              },
              {
                "field": "python system_info.py",
                "meaning": "The command line it was started with.",
                "look_for": null
              }
            ],
            "look_for": [
              "No output at all: the agent is not running on this machine, so no new samples are being sent.",
              "More than one line: two agents are running, which sends duplicate samples for the same host."
            ],
            "healthy_looks_like": "Exactly one line.",
            "environment_notes": [
              {
                "environment": "linux",
                "note": "pgrep is part of procps and installed by default on most distributions."
              }
            ],
            "placeholders": []
          },
          "values": {}
        },
        "readings": [
          {
            "if_you_see": "Exactly one line.",
            "it_could_mean": "The agent is running now. It may have stopped, or the machine may have been off, during the window.",
            "next": "Check when the machine last started."
          },
          {
            "if_you_see": "No output.",
            "it_could_mean": "The agent is not running, so no new samples are arriving.",
            "next": null
          }
        ]
      },
      {
        "id": "last-boot",
        "why": "Shows when the machine last started. A restart inside the window explains missing samples.",
        "command": {
          "lesson": "evidence-coverage",
          "command": {
            "id": "uptime-since",
            "template": "uptime -s",
            "purpose": "Prints the date and time the system last booted.",
            "package": null,
            "needs_root": false,
            "example_output": "2026-12-19 13:32:04",
            "output_fields": [
              {
                "field": "2026-12-19 13:32:04",
                "meaning": "Boot time, in the machine's local time zone.",
                "look_for": null
              }
            ],
            "look_for": [
              "A boot time inside the window you investigated: the host restarted, which explains a gap."
            ],
            "healthy_looks_like": "A boot time well before the window.",
            "environment_notes": [
              {
                "environment": "wsl2",
                "note": "This is when the WSL2 virtual machine started, not when Windows booted. WSL shuts the VM down when nothing is running in it, so it restarts often."
              }
            ],
            "placeholders": []
          },
          "values": {}
        },
        "readings": [
          {
            "if_you_see": "A start time inside the investigated window.",
            "it_could_mean": "The machine restarted during the window, so samples are missing for that time.",
            "next": null
          },
          {
            "if_you_see": "A start time well before the window.",
            "it_could_mean": "The machine was up. The gap more likely came from the agent or from its connection to Montra.",
            "next": null
          }
        ]
      }
    ],
    "interpret": {
      "hypotheses": [
        {
          "statement": "The agent was not running for part of the window.",
          "confirm": [
            "The evidence coverage finding shows a gap during the window, and the machine was up at the time."
          ],
          "rule_out": [
            "The evidence coverage finding shows samples throughout the window."
          ]
        },
        {
          "statement": "The machine was off or restarting during the window.",
          "confirm": [
            "`uptime -s` shows a start time inside the window."
          ],
          "rule_out": [
            "The machine started well before the window."
          ]
        }
      ],
      "limitations": [
        "These commands show the agent and machine as they are now, not during the window."
      ]
    },
    "resolve": {
      "summary": "There is nothing to fix on the machine based on this finding. Get the evidence flowing, then investigate again.",
      "actions": [
        {
          "id": "restore-evidence",
          "title": "Get samples flowing again, then investigate again",
          "kind": "advice",
          "when": "The agent is not running, or was stopped during the window.",
          "why_it_helps": "Montra can only judge load from samples it received. The finding can be evaluated once enough samples cover a window.",
          "prerequisites": [],
          "risks": [],
          "side_effects": [],
          "rollback": null,
          "verify_commands": [
            {
              "lesson": "evidence-coverage",
              "command": {
                "id": "pgrep-agent",
                "template": "pgrep -a -f system_info.py",
                "purpose": "Lists running processes whose command line contains system_info.py: the Montra agent. It only lists processes; it never signals them.",
                "package": null,
                "needs_root": false,
                "example_output": "48213 python system_info.py",
                "output_fields": [
                  {
                    "field": "48213",
                    "meaning": "The process ID (PID) of the agent.",
                    "look_for": null
                  },
                  {
                    "field": "python system_info.py",
                    "meaning": "The command line it was started with.",
                    "look_for": null
                  }
                ],
                "look_for": [
                  "No output at all: the agent is not running on this machine, so no new samples are being sent.",
                  "More than one line: two agents are running, which sends duplicate samples for the same host."
                ],
                "healthy_looks_like": "Exactly one line.",
                "environment_notes": [
                  {
                    "environment": "linux",
                    "note": "pgrep is part of procps and installed by default on most distributions."
                  }
                ],
                "placeholders": []
              },
              "values": {}
            }
          ],
          "verify": [
            "Investigate a window that starts after the agent was running again: the evidence coverage finding should be OK."
          ],
          "example_command": null,
          "placeholders": {},
          "needs_root": false
        }
      ]
    }
  },
  "lesson_guidance": null
}

/**
 * No stored investigation has a warning-level cpu.load finding, so this one was produced by the
 * backend itself: the real cpu.load rule on generated evidence (load 12 on 8 CPUs, CPU usage 95%)
 * resolved by the real guidance resolver (investigation 7, finding ids from 100). It is the only
 * fixture with actions: advice, a runtime example (renice) and a disruptive action.
 */
export const GENERATED_WARNING_GUIDANCE: FindingGuidance = {
  "investigation_id": 7,
  "finding_id": 101,
  "rule_id": "cpu.load",
  "rule_version": 1,
  "status": "warning",
  "window_start": "2026-12-19T10:00:00Z",
  "window_end": "2026-12-19T10:15:00Z",
  "current_state_note": "These commands show the system as it is now. They cannot show what happened during the investigation window, so their output is not evidence about that window: use it to check whether the condition is still present.",
  "lesson": {
    "key": "load-average",
    "version": 1,
    "title": "Load average",
    "category": "cpu",
    "summary": "How many tasks were running, waiting for a CPU, or blocked in uninterruptible sleep, compared with the number of logical CPUs."
  },
  "guidance": {
    "version": 1,
    "variant": "cpu-contention",
    "understand": {
      "meaning": [
        "For most of the window, there were at least as many tasks running, waiting for a CPU or blocked on I/O as this machine has logical CPUs.",
        "CPU usage stayed high for most of the window too, so the extra tasks were most likely waiting for a turn on a CPU. Work still gets done, but each task waits longer, so programs respond more slowly."
      ],
      "measured": [
        {
          "key": "load_1_per_core.mean",
          "metric": "load_1_per_core",
          "label": "1-minute load per CPU (average)",
          "value": 1.5,
          "unit": "per cpu",
          "aggregation": "mean"
        },
        {
          "key": "load_1_per_core.max",
          "metric": "load_1_per_core",
          "label": "1-minute load per CPU (peak)",
          "value": 1.5,
          "unit": "per cpu",
          "aggregation": "max"
        },
        {
          "key": "logical_cores.latest",
          "metric": "logical_cores",
          "label": "Logical CPUs",
          "value": 8,
          "unit": "cpus",
          "aggregation": "latest"
        },
        {
          "key": "load.trend",
          "metric": null,
          "label": "Load trend",
          "value": "rising",
          "unit": null,
          "aggregation": "value"
        }
      ]
    },
    "learn": {
      "focus": [
        "Load average counts tasks, not CPU time. High load together with high CPU usage is the pattern of CPU contention; high load with modest CPU usage would point to tasks blocked on I/O instead."
      ],
      "terms": [
        {
          "term": "Runnable task",
          "definition": "A task that is running on a CPU or ready to run and waiting for one.",
          "lesson": "load-average"
        },
        {
          "term": "Logical CPU",
          "definition": "A CPU the scheduler can run a task on: a core, or one hardware thread of a core with SMT.",
          "lesson": "cpu-utilisation"
        }
      ],
      "lessons": [
        {
          "key": "load-average",
          "version": 1,
          "title": "Load average",
          "category": "cpu",
          "summary": "How many tasks were running, waiting for a CPU, or blocked in uninterruptible sleep, compared with the number of logical CPUs."
        },
        {
          "key": "cpu-utilisation",
          "version": 1,
          "title": "CPU utilisation",
          "category": "cpu",
          "summary": "How busy the CPUs were, and whether that was sustained or just brief spikes."
        }
      ],
      "related_findings": [
        {
          "finding_id": 100,
          "rule_id": "cpu.utilisation",
          "title": "CPU saturated",
          "status": "critical"
        },
        {
          "finding_id": 104,
          "rule_id": "cpu.iowait",
          "title": "I/O wait low",
          "status": "ok"
        }
      ]
    },
    "investigate": [
      {
        "id": "run-queue",
        "why": "Shows whether tasks are still queuing for CPUs now, and confirms what the load is made of: `r` counts tasks running or waiting for a CPU, `b` counts tasks blocked on I/O.",
        "command": {
          "lesson": "load-average",
          "command": {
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
          "values": {}
        },
        "readings": [
          {
            "if_you_see": "`r` stays above the number of logical CPUs and `id` is low.",
            "it_could_mean": "Tasks are still queuing for CPU time right now.",
            "next": "Find out which processes are using the CPUs."
          },
          {
            "if_you_see": "`r` at or below the number of logical CPUs and `id` well above 0.",
            "it_could_mean": "The contention is not happening at the moment. The window recorded a period that has ended, or that comes and goes.",
            "next": "Use the chart to see when it started and stopped, and compare that with scheduled work."
          },
          {
            "if_you_see": "`b` stays above 0.",
            "it_could_mean": "Part of the load also comes from tasks blocked on I/O.",
            "next": "Open the iowait finding for the same window."
          }
        ]
      },
      {
        "id": "busiest-processes",
        "why": "Names the processes using CPU time now, so you can tell whether the demand comes from one program or from many.",
        "command": {
          "lesson": "cpu-utilisation",
          "command": {
            "id": "pidstat-cpu",
            "template": "pidstat -u 1 5",
            "purpose": "Shows which processes used CPU, measured over each one-second interval, for five seconds.",
            "package": "sysstat",
            "needs_root": false,
            "example_output": "03:15:11 PM   UID       PID    %usr %system  %guest   %wait    %CPU   CPU  Command\n03:15:12 PM  1000      4821   97.03    1.98    0.00    0.00   99.01     0  python3\n03:15:12 PM   999      1290    2.97    0.99    0.00    1.98    3.96     2  postgres\n03:15:12 PM     0       612    0.00    0.99    0.00    0.00    0.99     1  systemd-journal",
            "output_fields": [
              {
                "field": "%CPU",
                "meaning": "Share of one CPU this process used; can exceed 100 for multi-threaded programs.",
                "look_for": "The processes responsible for high utilisation."
              },
              {
                "field": "%wait",
                "meaning": "Time the process was ready to run but waiting for a CPU.",
                "look_for": "Consistently above a few percent means the process is competing for CPU time."
              },
              {
                "field": "CPU",
                "meaning": "The logical CPU it last ran on.",
                "look_for": null
              }
            ],
            "look_for": [
              "A process near 100 %CPU is using one full core; 400 means four cores.",
              "High %wait across several processes means there are more runnable tasks than CPUs."
            ],
            "healthy_looks_like": "No unexpected process near 100 %CPU, and %wait near 0.",
            "environment_notes": [
              {
                "environment": "linux",
                "note": "Provided by the sysstat package. Without root it still lists other users' processes."
              },
              {
                "environment": "wsl2",
                "note": "sysstat is not installed by default on WSL2 Ubuntu. Install it with `sudo apt install sysstat`; it then works normally (steal always reads 0)."
              }
            ],
            "placeholders": []
          },
          "values": {}
        },
        "readings": [
          {
            "if_you_see": "One or two processes near 100 `%CPU` (or a multiple of 100) every second.",
            "it_could_mean": "Those processes are the main source of CPU demand at the moment.",
            "next": "Check whether that work is expected at this time: a build, backup, report or batch job."
          },
          {
            "if_you_see": "CPU time spread over many processes, with `%wait` above a few percent for several of them.",
            "it_could_mean": "Overall demand is higher than the CPUs can serve, rather than one program misbehaving.",
            "next": null
          },
          {
            "if_you_see": "No process uses much CPU.",
            "it_could_mean": "The busy period has passed. This does not show what was running during the window.",
            "next": null
          }
        ]
      },
      {
        "id": "cpu-pressure",
        "why": "Measures directly how much of the recent time tasks spent waiting for a CPU, which the load average only suggests.",
        "command": {
          "lesson": "cpu-utilisation",
          "command": {
            "id": "psi-cpu",
            "template": "cat /proc/pressure/cpu",
            "purpose": "Shows CPU pressure: how much of the recent time tasks spent waiting for a CPU because all of them were busy.",
            "package": null,
            "needs_root": false,
            "example_output": "some avg10=12.45 avg60=8.30 avg300=3.12 total=184502311\nfull avg10=0.00 avg60=0.00 avg300=0.00 total=0",
            "output_fields": [
              {
                "field": "some avg10 / avg60 / avg300",
                "meaning": "Percent of the last 10 s, 60 s and 300 s in which at least one runnable task had to wait for a CPU.",
                "look_for": "Values that stay above about 10 show real CPU contention."
              },
              {
                "field": "total",
                "meaning": "Total waiting time since boot, in microseconds.",
                "look_for": null
              },
              {
                "field": "full",
                "meaning": "Time when every non-idle task was waiting. At the whole-system level this is always 0 for CPU; it is meaningful for cgroups.",
                "look_for": null
              }
            ],
            "look_for": [
              "`some` rising from avg300 to avg10: contention is getting worse right now.",
              "High utilisation with `some` near 0: the CPUs are busy but nothing is waiting, so there is no slowdown yet."
            ],
            "healthy_looks_like": "`some` values close to 0.",
            "environment_notes": [
              {
                "environment": "linux",
                "note": "Pressure stall information needs kernel 4.20 or later with PSI enabled. Some distributions turn it off by default; then the file is missing or reading it fails."
              },
              {
                "environment": "wsl2",
                "note": "Available on current WSL2 kernels."
              }
            ],
            "placeholders": []
          },
          "values": {}
        },
        "readings": [
          {
            "if_you_see": "`some` values that stay above about 10.",
            "it_could_mean": "Tasks are losing real time waiting for CPUs now.",
            "next": null
          },
          {
            "if_you_see": "`some` values close to 0.",
            "it_could_mean": "Nothing is waiting for a CPU at the moment, even if the CPUs are busy.",
            "next": null
          },
          {
            "if_you_see": "`No such file or directory`.",
            "it_could_mean": "This kernel does not provide pressure information. Rely on `vmstat` instead.",
            "next": null
          }
        ]
      }
    ],
    "interpret": {
      "hypotheses": [
        {
          "statement": "Expected heavy work, such as a build, backup, batch job or report, ran during the window.",
          "confirm": [
            "The job's process is at the top of `pidstat` while the load is high.",
            "Its schedule (cron or a systemd timer) matches when the load rose and fell on the chart."
          ],
          "rule_out": [
            "The load is high at times when no such job runs."
          ]
        },
        {
          "statement": "Regular demand has grown beyond what this machine's CPUs can serve.",
          "confirm": [
            "Investigations of normal working hours on different days show the same high load.",
            "CPU time is spread across many processes rather than one job."
          ],
          "rule_out": [
            "The high load is limited to short periods that line up with specific jobs."
          ]
        },
        {
          "statement": "One process is using far more CPU than its work explains, for example one stuck in a loop.",
          "confirm": [
            "The same process uses a full CPU or more every time you look, while doing no useful work its owner can point to."
          ],
          "rule_out": [
            "No single process dominates `pidstat`, or its usage matches the work it is doing."
          ]
        }
      ],
      "limitations": [
        "The load figure counts tasks waiting for a CPU and tasks blocked on I/O together. Montra cannot separate them in the stored evidence; `vmstat`'s `r` and `b` columns can, but only for the moment you run it.",
        "Process lists show what is running now. A process that caused the load during the window and has since finished will not appear."
      ]
    },
    "resolve": {
      "summary": "First find out which work causes the demand and whether it is expected. High load from expected work may need no change at all. Do not change anything on the load figure alone. Act only on a cause the steps have confirmed, and prefer the smallest change that addresses it.",
      "actions": [
        {
          "id": "reschedule-heavy-work",
          "title": "Move heavy, non-urgent work to quieter times",
          "kind": "advice",
          "when": "The demand comes from a scheduled job you identified, such as a backup, build or report, that overlaps with busy periods.",
          "why_it_helps": "Spreading heavy work over time keeps the number of runnable tasks below the number of CPUs, so other work stops waiting.",
          "prerequisites": [],
          "risks": [],
          "side_effects": [],
          "rollback": null,
          "verify_commands": [
            {
              "lesson": "load-average",
              "command": {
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
              "values": {}
            }
          ],
          "verify": [
            "Investigate the same time of day after the change and compare the load finding."
          ],
          "example_command": null,
          "placeholders": {},
          "needs_root": false
        },
        {
          "id": "lower-priority",
          "title": "Lower the CPU priority of a non-urgent process",
          "kind": "runtime",
          "when": "A process you identified is not urgent (for example a batch job) and competes with work that must stay responsive.",
          "why_it_helps": "A higher nice value tells the scheduler to favour other runnable tasks while CPUs are contended. It does not reduce the total demand: the process only gets less CPU time while other tasks need it.",
          "prerequisites": [
            "Identify the process and its owner with `pidstat` or `top`, and agree with whoever runs it that it may run more slowly.",
            "Check its current nice value in the `NI` column of `top`. A value above 0 means its priority has already been lowered.",
            "Only the process's owner or root can change its priority."
          ],
          "risks": [
            "The change applies to the running process immediately; there is no confirmation or trial run.",
            "The process takes longer to finish, and anything waiting for its result is delayed too.",
            "Lowering the priority of the wrong process, such as part of a database or web server, slows down the service you meant to protect."
          ],
          "side_effects": [
            "This is a temporary adjustment to one running process, not a configuration change: nothing is saved, and the next run of the same job starts at its usual priority.",
            "Nice affects CPU scheduling only. It does not change the process's disk or memory use."
          ],
          "rollback": "Setting the priority back needs root on most systems: `sudo renice --priority 0 -p PID`, or the original value if it was not 0. Without root, the change cannot be undone.",
          "verify_commands": [
            {
              "lesson": "cpu-utilisation",
              "command": {
                "id": "pidstat-cpu",
                "template": "pidstat -u 1 5",
                "purpose": "Shows which processes used CPU, measured over each one-second interval, for five seconds.",
                "package": "sysstat",
                "needs_root": false,
                "example_output": "03:15:11 PM   UID       PID    %usr %system  %guest   %wait    %CPU   CPU  Command\n03:15:12 PM  1000      4821   97.03    1.98    0.00    0.00   99.01     0  python3\n03:15:12 PM   999      1290    2.97    0.99    0.00    1.98    3.96     2  postgres\n03:15:12 PM     0       612    0.00    0.99    0.00    0.00    0.99     1  systemd-journal",
                "output_fields": [
                  {
                    "field": "%CPU",
                    "meaning": "Share of one CPU this process used; can exceed 100 for multi-threaded programs.",
                    "look_for": "The processes responsible for high utilisation."
                  },
                  {
                    "field": "%wait",
                    "meaning": "Time the process was ready to run but waiting for a CPU.",
                    "look_for": "Consistently above a few percent means the process is competing for CPU time."
                  },
                  {
                    "field": "CPU",
                    "meaning": "The logical CPU it last ran on.",
                    "look_for": null
                  }
                ],
                "look_for": [
                  "A process near 100 %CPU is using one full core; 400 means four cores.",
                  "High %wait across several processes means there are more runnable tasks than CPUs."
                ],
                "healthy_looks_like": "No unexpected process near 100 %CPU, and %wait near 0.",
                "environment_notes": [
                  {
                    "environment": "linux",
                    "note": "Provided by the sysstat package. Without root it still lists other users' processes."
                  },
                  {
                    "environment": "wsl2",
                    "note": "sysstat is not installed by default on WSL2 Ubuntu. Install it with `sudo apt install sysstat`; it then works normally (steal always reads 0)."
                  }
                ],
                "placeholders": []
              },
              "values": {}
            }
          ],
          "verify": [
            "Other processes get more CPU time in `pidstat` while the lowered process runs.",
            "The load itself may not fall: nice changes which task runs first, not how many are waiting."
          ],
          "example_command": "renice --priority 10 -p {pid}",
          "placeholders": {
            "pid": "the process ID you identified in the investigation steps"
          },
          "needs_root": false
        },
        {
          "id": "stop-runaway-process",
          "title": "Stop a process that is confirmed to be misbehaving",
          "kind": "disruptive",
          "when": "You have confirmed that a process uses CPU without doing useful work, and the person responsible for it agrees that it can be stopped.",
          "why_it_helps": "Ending the process removes its demand at once.",
          "prerequisites": [
            "Find out what the process is, which service it belongs to and what depends on it, from its full command line and owner in `top` or `ps`.",
            "Prefer the program's or service manager's own way of stopping it, so it can shut down cleanly.",
            "Agree the timing with the service's owner. On a shared machine this may need a maintenance window."
          ],
          "risks": [
            "Stopping the wrong process can take a service down or lose work that was not saved.",
            "Forcing a process to stop gives it no chance to finish writing files or release locks."
          ],
          "side_effects": [
            "If the cause is not fixed, the process, or the service manager restarting it, may behave the same way again."
          ],
          "rollback": null,
          "verify_commands": [
            {
              "lesson": "cpu-utilisation",
              "command": {
                "id": "pidstat-cpu",
                "template": "pidstat -u 1 5",
                "purpose": "Shows which processes used CPU, measured over each one-second interval, for five seconds.",
                "package": "sysstat",
                "needs_root": false,
                "example_output": "03:15:11 PM   UID       PID    %usr %system  %guest   %wait    %CPU   CPU  Command\n03:15:12 PM  1000      4821   97.03    1.98    0.00    0.00   99.01     0  python3\n03:15:12 PM   999      1290    2.97    0.99    0.00    1.98    3.96     2  postgres\n03:15:12 PM     0       612    0.00    0.99    0.00    0.00    0.99     1  systemd-journal",
                "output_fields": [
                  {
                    "field": "%CPU",
                    "meaning": "Share of one CPU this process used; can exceed 100 for multi-threaded programs.",
                    "look_for": "The processes responsible for high utilisation."
                  },
                  {
                    "field": "%wait",
                    "meaning": "Time the process was ready to run but waiting for a CPU.",
                    "look_for": "Consistently above a few percent means the process is competing for CPU time."
                  },
                  {
                    "field": "CPU",
                    "meaning": "The logical CPU it last ran on.",
                    "look_for": null
                  }
                ],
                "look_for": [
                  "A process near 100 %CPU is using one full core; 400 means four cores.",
                  "High %wait across several processes means there are more runnable tasks than CPUs."
                ],
                "healthy_looks_like": "No unexpected process near 100 %CPU, and %wait near 0.",
                "environment_notes": [
                  {
                    "environment": "linux",
                    "note": "Provided by the sysstat package. Without root it still lists other users' processes."
                  },
                  {
                    "environment": "wsl2",
                    "note": "sysstat is not installed by default on WSL2 Ubuntu. Install it with `sudo apt install sysstat`; it then works normally (steal always reads 0)."
                  }
                ],
                "placeholders": []
              },
              "values": {}
            },
            {
              "lesson": "load-average",
              "command": {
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
              "values": {}
            }
          ],
          "verify": [
            "The process no longer appears in `pidstat`, and `r` falls back below the number of logical CPUs."
          ],
          "example_command": null,
          "placeholders": {},
          "needs_root": false
        },
        {
          "id": "plan-capacity",
          "title": "Plan for more CPU capacity",
          "kind": "advice",
          "when": "The load is high regularly during normal work, spread across many processes, with no single job to move or tune.",
          "why_it_helps": "When demand regularly exceeds the logical CPUs, only more CPUs or less work per machine (moving some services elsewhere) reduces the waiting.",
          "prerequisites": [],
          "risks": [],
          "side_effects": [],
          "rollback": null,
          "verify_commands": [],
          "verify": [
            "Investigate busy periods after the change: load per logical CPU should stay below 1 most of the time."
          ],
          "example_command": null,
          "placeholders": {},
          "needs_root": false
        }
      ]
    }
  },
  "lesson_guidance": null
}
