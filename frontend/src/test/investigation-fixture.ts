import type { InvestigationResponse } from "@/api/types"

/**
 * A real POST /api/v1/investigations response (engine 1.1.0, investigation 2 on a WSL2 dev
 * machine), with the host name replaced. Typed as an object literal, so TypeScript reports
 * any field the frontend types lack or do not expect: it keeps them aligned with the backend.
 */
export const REAL_INVESTIGATION: InvestigationResponse = {
  "id": 2,
  "hostname": "montra-dev",
  "scope": "all",
  "status": "completed",
  "overall_status": "ok",
  "window_start": "2026-12-19T07:52:02.071201Z",
  "window_end": "2026-12-19T08:07:02.071201Z",
  "requested_at": "2026-12-19T08:07:02.071201Z",
  "completed_at": "2026-12-19T08:07:02.110328Z",
  "engine_version": "1.1.0",
  "status_counts": {
    "critical": 0,
    "warning": 0,
    "info": 0,
    "ok": 13,
    "unknown": 0
  },
  "evidence_summary": {
    "limits": {
      "gap_factor": 3.0,
      "min_samples": 10,
      "min_coverage": 0.5,
      "load_per_core": {
        "warning": 1.0,
        "critical": 2.0
      },
      "steal_percent": {
        "warning": 5.0,
        "critical": 10.0
      },
      "inodes_percent": {
        "warning": 80.0,
        "critical": 90.0
      },
      "iowait_percent": {
        "warning": 10.0,
        "critical": 25.0
      },
      "swap_active_mb_s": 0.1,
      "disk_notable_iops": 300.0,
      "disk_notable_mb_s": 50.0,
      "correlation_strong": 0.5,
      "kernel_heavy_share": 0.5,
      "min_paired_samples": 10,
      "sustained_fraction": 0.8,
      "swap_active_fraction": 0.25,
      "swap_in_critical_mb_s": 1.0,
      "expected_interval_seconds": 6.0,
      "network_frequent_fraction": 0.25,
      "disk_growth_min_window_minutes": 30
    },
    "samples": 148,
    "gap_count": 0,
    "last_sample_at": "2026-12-19T08:06:59+00:00",
    "first_sample_at": "2026-12-19T07:52:07+00:00",
    "metric_coverage": {
      "load_1": 0.987,
      "swap_in_mb_s": 0.987,
      "swap_total_gb": 0.987,
      "disk_read_iops": 0.987,
      "cpu_steal_percent": 0.987,
      "cpu_usage_percent": 0.987,
      "cpu_iowait_percent": 0.987,
      "disk_usage_percent": 0.987,
      "network_interfaces": 0.987,
      "memory_usage_percent": 0.987,
      "disk_inodes_usage_percent": 0.987
    },
    "sample_coverage": 0.987,
    "expected_samples": 150,
    "total_gap_seconds": 0,
    "largest_gap_seconds": null,
    "expected_interval_seconds": 6.0,
    "observed_median_interval_seconds": 6.0
  },
  "findings": [
    {
      "status": "ok",
      "title": "Evidence is complete",
      "summary": "Received 148 of about 150 expected samples (99%) at a 6 s interval. No reporting gaps, and every metric Montra checks was present.",
      "observations": [
        {
          "key": "samples.count",
          "metric": null,
          "label": "Samples received",
          "value": 148,
          "unit": "samples",
          "aggregation": "count"
        },
        {
          "key": "samples.expected",
          "metric": null,
          "label": "Samples expected",
          "value": 150,
          "unit": "samples",
          "aggregation": "count"
        },
        {
          "key": "samples.coverage",
          "metric": null,
          "label": "Sample coverage",
          "value": 0.987,
          "unit": "fraction",
          "aggregation": "fraction"
        },
        {
          "key": "interval.expected",
          "metric": null,
          "label": "Expected interval",
          "value": 6.0,
          "unit": "s",
          "aggregation": "value"
        },
        {
          "key": "interval.observed_median",
          "metric": null,
          "label": "Observed median interval",
          "value": 6.0,
          "unit": "s",
          "aggregation": "value"
        },
        {
          "key": "gaps.count",
          "metric": null,
          "label": "Reporting gaps",
          "value": 0,
          "unit": "gaps",
          "aggregation": "count"
        },
        {
          "key": "gaps.largest",
          "metric": null,
          "label": "Largest gap",
          "value": null,
          "unit": "s",
          "aggregation": "max"
        },
        {
          "key": "gaps.total",
          "metric": null,
          "label": "Total time in gaps",
          "value": 0,
          "unit": "s",
          "aggregation": "total"
        },
        {
          "key": "load_1.coverage",
          "metric": "load_1",
          "label": "Coverage: load average",
          "value": 0.987,
          "unit": "fraction",
          "aggregation": "fraction"
        },
        {
          "key": "cpu_iowait_percent.coverage",
          "metric": "cpu_iowait_percent",
          "label": "Coverage: CPU time breakdown",
          "value": 0.987,
          "unit": "fraction",
          "aggregation": "fraction"
        },
        {
          "key": "swap_in_mb_s.coverage",
          "metric": "swap_in_mb_s",
          "label": "Coverage: swap activity",
          "value": 0.987,
          "unit": "fraction",
          "aggregation": "fraction"
        },
        {
          "key": "disk_read_iops.coverage",
          "metric": "disk_read_iops",
          "label": "Coverage: disk I/O",
          "value": 0.987,
          "unit": "fraction",
          "aggregation": "fraction"
        },
        {
          "key": "disk_inodes_usage_percent.coverage",
          "metric": "disk_inodes_usage_percent",
          "label": "Coverage: inode usage",
          "value": 0.987,
          "unit": "fraction",
          "aggregation": "fraction"
        },
        {
          "key": "network_interfaces.coverage",
          "metric": "network_interfaces",
          "label": "Coverage: per-interface network counters",
          "value": 0.987,
          "unit": "fraction",
          "aggregation": "fraction"
        }
      ],
      "reasoning": [
        {
          "id": "samples.coverage",
          "description": "Received at least 50% of the expected samples",
          "metric": null,
          "operator": ">=",
          "value": 0.987,
          "threshold": 0.5,
          "passed": true
        },
        {
          "id": "gaps.none",
          "description": "No stretch longer than 3 x the expected interval without samples",
          "metric": null,
          "operator": "==",
          "value": 0,
          "threshold": 0,
          "passed": true
        }
      ],
      "evidence_refs": [
        {
          "kind": "window",
          "metric": null,
          "snapshot_id": null,
          "timestamp": null,
          "start": "2026-12-19T07:52:02.071201Z",
          "end": "2026-12-19T08:07:02.071201Z",
          "name": null,
          "path": null,
          "value": null,
          "note": "investigation window"
        }
      ],
      "rule_id": "evidence.coverage",
      "rule_version": 1,
      "category": "evidence",
      "lesson_key": "evidence-coverage"
    },
    {
      "status": "ok",
      "title": "I/O wait low",
      "summary": "iowait averaged 0.0% (95th percentile 0.1%, peak 1.3%). The CPUs rarely waited for storage.",
      "observations": [
        {
          "key": "cpu_iowait_percent.mean",
          "metric": "cpu_iowait_percent",
          "label": "iowait (average)",
          "value": 0.04,
          "unit": "%",
          "aggregation": "mean"
        },
        {
          "key": "cpu_iowait_percent.p95",
          "metric": "cpu_iowait_percent",
          "label": "iowait (95th percentile)",
          "value": 0.1,
          "unit": "%",
          "aggregation": "p95"
        },
        {
          "key": "cpu_iowait_percent.max",
          "metric": "cpu_iowait_percent",
          "label": "iowait (peak)",
          "value": 1.3,
          "unit": "%",
          "aggregation": "max"
        },
        {
          "key": "cpu_iowait_percent.latest",
          "metric": "cpu_iowait_percent",
          "label": "iowait (latest)",
          "value": 0.3,
          "unit": "%",
          "aggregation": "latest"
        }
      ],
      "reasoning": [
        {
          "id": "cpu_iowait_percent.sufficient",
          "description": "At least 10 values covering at least 50% of the 150 expected samples",
          "metric": "cpu_iowait_percent",
          "operator": ">=",
          "value": 148,
          "threshold": 75,
          "passed": true
        },
        {
          "id": "iowait.mean_critical",
          "description": "Average iowait >= 25%",
          "metric": "cpu_iowait_percent",
          "operator": ">=",
          "value": 0.043,
          "threshold": 25.0,
          "passed": false
        },
        {
          "id": "iowait.mean_warning",
          "description": "Average iowait >= 10%",
          "metric": "cpu_iowait_percent",
          "operator": ">=",
          "value": 0.043,
          "threshold": 10.0,
          "passed": false
        },
        {
          "id": "iowait.p95_warning",
          "description": "95th percentile iowait >= 10%",
          "metric": "cpu_iowait_percent",
          "operator": ">=",
          "value": 0.1,
          "threshold": 10.0,
          "passed": false
        }
      ],
      "evidence_refs": [
        {
          "kind": "series",
          "metric": "cpu_iowait_percent",
          "snapshot_id": null,
          "timestamp": null,
          "start": "2026-12-19T07:52:02.071201Z",
          "end": "2026-12-19T08:07:02.071201Z",
          "name": null,
          "path": null,
          "value": 148,
          "note": "148 samples"
        },
        {
          "kind": "snapshot",
          "metric": "cpu_iowait_percent",
          "snapshot_id": 1250,
          "timestamp": "2026-12-19T07:52:25Z",
          "start": null,
          "end": null,
          "name": null,
          "path": null,
          "value": 1.3,
          "note": "highest value in the window"
        }
      ],
      "rule_id": "cpu.iowait",
      "rule_version": 1,
      "category": "cpu",
      "lesson_key": "iowait"
    },
    {
      "status": "ok",
      "title": "Load within CPU capacity",
      "summary": "The 1-minute load averaged 0.49 on 8 logical CPUs (0.06 per CPU, peak 0.28). That is below one runnable or blocked task per logical CPU most of the time. Load is rising (latest 1-minute 2.02 vs 15-minute 0.65).",
      "observations": [
        {
          "key": "logical_cores.latest",
          "metric": "logical_cores",
          "label": "Logical CPUs",
          "value": 8,
          "unit": "cpus",
          "aggregation": "latest"
        },
        {
          "key": "load_1.mean",
          "metric": "load_1",
          "label": "1-minute load (average)",
          "value": 0.49,
          "unit": null,
          "aggregation": "mean"
        },
        {
          "key": "load_1.p95",
          "metric": "load_1",
          "label": "1-minute load (95th percentile)",
          "value": 0.75,
          "unit": null,
          "aggregation": "p95"
        },
        {
          "key": "load_1.max",
          "metric": "load_1",
          "label": "1-minute load (peak)",
          "value": 2.2,
          "unit": null,
          "aggregation": "max"
        },
        {
          "key": "load_1.latest",
          "metric": "load_1",
          "label": "1-minute load (latest)",
          "value": 2.02,
          "unit": null,
          "aggregation": "latest"
        },
        {
          "key": "load_1_per_core.mean",
          "metric": "load_1_per_core",
          "label": "1-minute load per CPU (average)",
          "value": 0.06,
          "unit": "per cpu",
          "aggregation": "mean"
        },
        {
          "key": "load_1_per_core.p95",
          "metric": "load_1_per_core",
          "label": "1-minute load per CPU (95th percentile)",
          "value": 0.09,
          "unit": "per cpu",
          "aggregation": "p95"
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
          "key": "load_15.latest",
          "metric": "load_15",
          "label": "15-minute load (latest)",
          "value": 0.65,
          "unit": null,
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
      ],
      "reasoning": [
        {
          "id": "load_1.sufficient",
          "description": "At least 10 values covering at least 50% of the 150 expected samples",
          "metric": "load_1",
          "operator": ">=",
          "value": 148,
          "threshold": 75,
          "passed": true
        },
        {
          "id": "load.sustained_critical",
          "description": "1-minute load per logical CPU >= 2 in at least 80% of samples",
          "metric": "load_1_per_core",
          "operator": ">=",
          "value": 0.0,
          "threshold": 0.8,
          "passed": false
        },
        {
          "id": "load.sustained_warning",
          "description": "1-minute load per logical CPU >= 1 in at least 80% of samples",
          "metric": "load_1_per_core",
          "operator": ">=",
          "value": 0.0,
          "threshold": 0.8,
          "passed": false
        },
        {
          "id": "cpu_usage.sustained_warning",
          "description": "CPU usage % >= 75 in at least 80% of samples",
          "metric": "cpu_usage_percent",
          "operator": ">=",
          "value": 0.0,
          "threshold": 0.8,
          "passed": false
        }
      ],
      "evidence_refs": [
        {
          "kind": "series",
          "metric": "load_1",
          "snapshot_id": null,
          "timestamp": null,
          "start": "2026-12-19T07:52:02.071201Z",
          "end": "2026-12-19T08:07:02.071201Z",
          "name": null,
          "path": null,
          "value": 148,
          "note": "148 samples"
        },
        {
          "kind": "snapshot",
          "metric": "load_1",
          "snapshot_id": 1393,
          "timestamp": "2026-12-19T08:06:53Z",
          "start": null,
          "end": null,
          "name": null,
          "path": null,
          "value": 2.2,
          "note": "highest value in the window"
        },
        {
          "kind": "series",
          "metric": "cpu_usage_percent",
          "snapshot_id": null,
          "timestamp": null,
          "start": "2026-12-19T07:52:02.071201Z",
          "end": "2026-12-19T08:07:02.071201Z",
          "name": null,
          "path": null,
          "value": 148,
          "note": "148 samples"
        }
      ],
      "rule_id": "cpu.load",
      "rule_version": 1,
      "category": "cpu",
      "lesson_key": "load-average"
    },
    {
      "status": "ok",
      "title": "No significant CPU steal",
      "summary": "Steal time averaged 0.0% (peak 0.0%). Note that some hypervisors (WSL among them) never report steal, so a constant 0 can also mean it is not measured.",
      "observations": [
        {
          "key": "cpu_steal_percent.mean",
          "metric": "cpu_steal_percent",
          "label": "Steal time (average)",
          "value": 0.0,
          "unit": "%",
          "aggregation": "mean"
        },
        {
          "key": "cpu_steal_percent.p95",
          "metric": "cpu_steal_percent",
          "label": "Steal time (95th percentile)",
          "value": 0.0,
          "unit": "%",
          "aggregation": "p95"
        },
        {
          "key": "cpu_steal_percent.max",
          "metric": "cpu_steal_percent",
          "label": "Steal time (peak)",
          "value": 0.0,
          "unit": "%",
          "aggregation": "max"
        },
        {
          "key": "cpu_steal_percent.latest",
          "metric": "cpu_steal_percent",
          "label": "Steal time (latest)",
          "value": 0.0,
          "unit": "%",
          "aggregation": "latest"
        }
      ],
      "reasoning": [
        {
          "id": "cpu_steal_percent.sufficient",
          "description": "At least 10 values covering at least 50% of the 150 expected samples",
          "metric": "cpu_steal_percent",
          "operator": ">=",
          "value": 148,
          "threshold": 75,
          "passed": true
        },
        {
          "id": "steal.mean_critical",
          "description": "Average steal >= 10%",
          "metric": "cpu_steal_percent",
          "operator": ">=",
          "value": 0.0,
          "threshold": 10.0,
          "passed": false
        },
        {
          "id": "steal.mean_warning",
          "description": "Average steal >= 5%",
          "metric": "cpu_steal_percent",
          "operator": ">=",
          "value": 0.0,
          "threshold": 5.0,
          "passed": false
        }
      ],
      "evidence_refs": [
        {
          "kind": "series",
          "metric": "cpu_steal_percent",
          "snapshot_id": null,
          "timestamp": null,
          "start": "2026-12-19T07:52:02.071201Z",
          "end": "2026-12-19T08:07:02.071201Z",
          "name": null,
          "path": null,
          "value": 148,
          "note": "148 samples"
        },
        {
          "kind": "snapshot",
          "metric": "cpu_steal_percent",
          "snapshot_id": 1247,
          "timestamp": "2026-12-19T07:52:07Z",
          "start": null,
          "end": null,
          "name": null,
          "path": null,
          "value": 0.0,
          "note": "highest value in the window"
        }
      ],
      "rule_id": "cpu.steal",
      "rule_version": 1,
      "category": "cpu",
      "lesson_key": "cpu-steal"
    },
    {
      "status": "ok",
      "title": "CPU not busy enough to interpret",
      "summary": "CPU time split: user 2.3%, system 3.7% on average. The CPU was not busy, so the split has no performance impact.",
      "observations": [
        {
          "key": "cpu_user_percent.mean",
          "metric": "cpu_user_percent",
          "label": "User CPU time (average)",
          "value": 2.33,
          "unit": "%",
          "aggregation": "mean"
        },
        {
          "key": "cpu_user_percent.p95",
          "metric": "cpu_user_percent",
          "label": "User CPU time (95th percentile)",
          "value": 8.57,
          "unit": "%",
          "aggregation": "p95"
        },
        {
          "key": "cpu_user_percent.max",
          "metric": "cpu_user_percent",
          "label": "User CPU time (peak)",
          "value": 16.2,
          "unit": "%",
          "aggregation": "max"
        },
        {
          "key": "cpu_system_percent.mean",
          "metric": "cpu_system_percent",
          "label": "System CPU time (average)",
          "value": 3.7,
          "unit": "%",
          "aggregation": "mean"
        },
        {
          "key": "cpu_system_percent.p95",
          "metric": "cpu_system_percent",
          "label": "System CPU time (95th percentile)",
          "value": 6.96,
          "unit": "%",
          "aggregation": "p95"
        },
        {
          "key": "cpu_system_percent.max",
          "metric": "cpu_system_percent",
          "label": "System CPU time (peak)",
          "value": 11.0,
          "unit": "%",
          "aggregation": "max"
        },
        {
          "key": "cpu_time.system_share",
          "metric": "cpu_system_percent",
          "label": "System share of busy time",
          "value": 0.614,
          "unit": "fraction",
          "aggregation": "fraction"
        }
      ],
      "reasoning": [
        {
          "id": "cpu_user_percent.sufficient",
          "description": "At least 10 values covering at least 50% of the 150 expected samples",
          "metric": "cpu_user_percent",
          "operator": ">=",
          "value": 148,
          "threshold": 75,
          "passed": true
        },
        {
          "id": "cpu_system_percent.sufficient",
          "description": "At least 10 values covering at least 50% of the 150 expected samples",
          "metric": "cpu_system_percent",
          "operator": ">=",
          "value": 148,
          "threshold": 75,
          "passed": true
        },
        {
          "id": "cpu_usage.p95_warning",
          "description": "95th percentile CPU usage >= 75% (busy enough to interpret)",
          "metric": "cpu_usage_percent",
          "operator": ">=",
          "value": 18.91,
          "threshold": 75.0,
          "passed": false
        },
        {
          "id": "cpu_time.system_share",
          "description": "System time is at least 50% of user + system time",
          "metric": "cpu_system_percent",
          "operator": ">=",
          "value": 0.614,
          "threshold": 0.5,
          "passed": true
        }
      ],
      "evidence_refs": [
        {
          "kind": "series",
          "metric": "cpu_user_percent",
          "snapshot_id": null,
          "timestamp": null,
          "start": "2026-12-19T07:52:02.071201Z",
          "end": "2026-12-19T08:07:02.071201Z",
          "name": null,
          "path": null,
          "value": 148,
          "note": "148 samples"
        },
        {
          "kind": "series",
          "metric": "cpu_system_percent",
          "snapshot_id": null,
          "timestamp": null,
          "start": "2026-12-19T07:52:02.071201Z",
          "end": "2026-12-19T08:07:02.071201Z",
          "name": null,
          "path": null,
          "value": 148,
          "note": "148 samples"
        }
      ],
      "rule_id": "cpu.time_split",
      "rule_version": 1,
      "category": "cpu",
      "lesson_key": "cpu-time-split"
    },
    {
      "status": "ok",
      "title": "CPU usage normal",
      "summary": "CPU usage averaged 6.7%, 95th percentile 18.9%, peak 27.5%, below the 75% warning level throughout.",
      "observations": [
        {
          "key": "cpu_usage_percent.mean",
          "metric": "cpu_usage_percent",
          "label": "CPU usage (average)",
          "value": 6.7,
          "unit": "%",
          "aggregation": "mean"
        },
        {
          "key": "cpu_usage_percent.p95",
          "metric": "cpu_usage_percent",
          "label": "CPU usage (95th percentile)",
          "value": 18.91,
          "unit": "%",
          "aggregation": "p95"
        },
        {
          "key": "cpu_usage_percent.max",
          "metric": "cpu_usage_percent",
          "label": "CPU usage (peak)",
          "value": 27.5,
          "unit": "%",
          "aggregation": "max"
        },
        {
          "key": "cpu_usage_percent.latest",
          "metric": "cpu_usage_percent",
          "label": "CPU usage (latest)",
          "value": 4.0,
          "unit": "%",
          "aggregation": "latest"
        },
        {
          "key": "cpu_usage_percent.fraction_at_or_above_75",
          "metric": "cpu_usage_percent",
          "label": "Share of samples >= 75%",
          "value": 0.0,
          "unit": "fraction",
          "aggregation": "fraction"
        },
        {
          "key": "cpu_usage_percent.fraction_at_or_above_90",
          "metric": "cpu_usage_percent",
          "label": "Share of samples >= 90%",
          "value": 0.0,
          "unit": "fraction",
          "aggregation": "fraction"
        }
      ],
      "reasoning": [
        {
          "id": "cpu_usage_percent.sufficient",
          "description": "At least 10 values covering at least 50% of the 150 expected samples",
          "metric": "cpu_usage_percent",
          "operator": ">=",
          "value": 148,
          "threshold": 75,
          "passed": true
        },
        {
          "id": "cpu_usage.sustained_critical",
          "description": "CPU usage % >= 90 in at least 80% of samples",
          "metric": "cpu_usage_percent",
          "operator": ">=",
          "value": 0.0,
          "threshold": 0.8,
          "passed": false
        },
        {
          "id": "cpu_usage.sustained_warning",
          "description": "CPU usage % >= 75 in at least 80% of samples",
          "metric": "cpu_usage_percent",
          "operator": ">=",
          "value": 0.0,
          "threshold": 0.8,
          "passed": false
        },
        {
          "id": "cpu_usage.peak_warning",
          "description": "Peak CPU usage >= 75%",
          "metric": "cpu_usage_percent",
          "operator": ">=",
          "value": 27.5,
          "threshold": 75.0,
          "passed": false
        }
      ],
      "evidence_refs": [
        {
          "kind": "series",
          "metric": "cpu_usage_percent",
          "snapshot_id": null,
          "timestamp": null,
          "start": "2026-12-19T07:52:02.071201Z",
          "end": "2026-12-19T08:07:02.071201Z",
          "name": null,
          "path": null,
          "value": 148,
          "note": "148 samples"
        },
        {
          "kind": "snapshot",
          "metric": "cpu_usage_percent",
          "snapshot_id": 1385,
          "timestamp": "2026-12-19T08:06:03Z",
          "start": null,
          "end": null,
          "name": null,
          "path": null,
          "value": 27.5,
          "note": "highest value in the window"
        }
      ],
      "rule_id": "cpu.utilisation",
      "rule_version": 1,
      "category": "cpu",
      "lesson_key": "cpu-utilisation"
    },
    {
      "status": "ok",
      "title": "No memory pressure",
      "summary": "Memory usage averaged 45.6% (peak 48.0%); as little as 2.48 GB of 4.77 GB was available. Montra measures usage from available memory, so page cache Linux can reclaim is not counted as used.",
      "observations": [
        {
          "key": "memory_usage_percent.mean",
          "metric": "memory_usage_percent",
          "label": "Memory usage (average)",
          "value": 45.57,
          "unit": "%",
          "aggregation": "mean"
        },
        {
          "key": "memory_usage_percent.p95",
          "metric": "memory_usage_percent",
          "label": "Memory usage (95th percentile)",
          "value": 47.2,
          "unit": "%",
          "aggregation": "p95"
        },
        {
          "key": "memory_usage_percent.max",
          "metric": "memory_usage_percent",
          "label": "Memory usage (peak)",
          "value": 48.0,
          "unit": "%",
          "aggregation": "max"
        },
        {
          "key": "memory_usage_percent.latest",
          "metric": "memory_usage_percent",
          "label": "Memory usage (latest)",
          "value": 46.9,
          "unit": "%",
          "aggregation": "latest"
        },
        {
          "key": "memory_available_gb.min",
          "metric": "memory_available_gb",
          "label": "Available memory (lowest)",
          "value": 2.48,
          "unit": "GB",
          "aggregation": "min"
        },
        {
          "key": "memory_available_gb.latest",
          "metric": "memory_available_gb",
          "label": "Available memory (latest)",
          "value": 2.53,
          "unit": "GB",
          "aggregation": "latest"
        },
        {
          "key": "memory_usage_percent.fraction_at_or_above_80",
          "metric": "memory_usage_percent",
          "label": "Share of samples >= 80%",
          "value": 0.0,
          "unit": "fraction",
          "aggregation": "fraction"
        }
      ],
      "reasoning": [
        {
          "id": "memory_usage_percent.sufficient",
          "description": "At least 10 values covering at least 50% of the 150 expected samples",
          "metric": "memory_usage_percent",
          "operator": ">=",
          "value": 148,
          "threshold": 75,
          "passed": true
        },
        {
          "id": "memory_usage.sustained_critical",
          "description": "Memory usage % >= 90 in at least 80% of samples",
          "metric": "memory_usage_percent",
          "operator": ">=",
          "value": 0.0,
          "threshold": 0.8,
          "passed": false
        },
        {
          "id": "memory_usage.sustained_warning",
          "description": "Memory usage % >= 80 in at least 80% of samples",
          "metric": "memory_usage_percent",
          "operator": ">=",
          "value": 0.0,
          "threshold": 0.8,
          "passed": false
        },
        {
          "id": "swap_in.active_fraction",
          "description": "Swap-in at or above 0.1 MB/s in at least 25% of samples",
          "metric": "swap_in_mb_s",
          "operator": ">=",
          "value": 0.0,
          "threshold": 0.25,
          "passed": false
        }
      ],
      "evidence_refs": [
        {
          "kind": "series",
          "metric": "memory_usage_percent",
          "snapshot_id": null,
          "timestamp": null,
          "start": "2026-12-19T07:52:02.071201Z",
          "end": "2026-12-19T08:07:02.071201Z",
          "name": null,
          "path": null,
          "value": 148,
          "note": "148 samples"
        },
        {
          "kind": "snapshot",
          "metric": "memory_usage_percent",
          "snapshot_id": 1390,
          "timestamp": "2026-12-19T08:06:35Z",
          "start": null,
          "end": null,
          "name": null,
          "path": null,
          "value": 48.0,
          "note": "highest value in the window"
        },
        {
          "kind": "series",
          "metric": "swap_in_mb_s",
          "snapshot_id": null,
          "timestamp": null,
          "start": "2026-12-19T07:52:02.071201Z",
          "end": "2026-12-19T08:07:02.071201Z",
          "name": null,
          "path": null,
          "value": 148,
          "note": "148 samples"
        }
      ],
      "rule_id": "memory.pressure",
      "rule_version": 1,
      "category": "memory",
      "lesson_key": "linux-memory"
    },
    {
      "status": "ok",
      "title": "Swap unused",
      "summary": "No swap was in use and swap-in averaged 0.000 MB/s and was active in 0% of samples.",
      "observations": [
        {
          "key": "swap_total_gb.latest",
          "metric": "swap_total_gb",
          "label": "Swap size (latest)",
          "value": 2.0,
          "unit": "GB",
          "aggregation": "latest"
        },
        {
          "key": "swap_used_gb.max",
          "metric": "swap_used_gb",
          "label": "Swap used (peak)",
          "value": 0.0,
          "unit": "GB",
          "aggregation": "max"
        },
        {
          "key": "swap_used_gb.latest",
          "metric": "swap_used_gb",
          "label": "Swap used (latest)",
          "value": 0.0,
          "unit": "GB",
          "aggregation": "latest"
        },
        {
          "key": "swap_usage_percent.max",
          "metric": "swap_usage_percent",
          "label": "Swap usage (peak)",
          "value": 0.0,
          "unit": "%",
          "aggregation": "max"
        },
        {
          "key": "swap_usage_percent.latest",
          "metric": "swap_usage_percent",
          "label": "Swap usage (latest)",
          "value": 0.0,
          "unit": "%",
          "aggregation": "latest"
        },
        {
          "key": "swap_in_mb_s.mean",
          "metric": "swap_in_mb_s",
          "label": "Swap-in rate (average)",
          "value": 0.0,
          "unit": "MB/s",
          "aggregation": "mean"
        },
        {
          "key": "swap_in_mb_s.max",
          "metric": "swap_in_mb_s",
          "label": "Swap-in rate (peak)",
          "value": 0.0,
          "unit": "MB/s",
          "aggregation": "max"
        },
        {
          "key": "swap_out_mb_s.mean",
          "metric": "swap_out_mb_s",
          "label": "Swap-out rate (average)",
          "value": 0.0,
          "unit": "MB/s",
          "aggregation": "mean"
        },
        {
          "key": "swap_out_mb_s.max",
          "metric": "swap_out_mb_s",
          "label": "Swap-out rate (peak)",
          "value": 0.0,
          "unit": "MB/s",
          "aggregation": "max"
        },
        {
          "key": "swap_in_mb_s.fraction_at_or_above_0.1",
          "metric": "swap_in_mb_s",
          "label": "Share of samples with swap-in >= 0.1 MB/s",
          "value": 0.0,
          "unit": "fraction",
          "aggregation": "fraction"
        }
      ],
      "reasoning": [
        {
          "id": "swap_total_gb.sufficient",
          "description": "At least 10 values covering at least 50% of the 150 expected samples",
          "metric": "swap_total_gb",
          "operator": ">=",
          "value": 148,
          "threshold": 75,
          "passed": true
        },
        {
          "id": "swap_total.configured",
          "description": "Swap space is configured",
          "metric": "swap_total_gb",
          "operator": ">",
          "value": 2.0,
          "threshold": 0,
          "passed": true
        },
        {
          "id": "swap_in_mb_s.sufficient",
          "description": "At least 10 values covering at least 50% of the 150 expected samples",
          "metric": "swap_in_mb_s",
          "operator": ">=",
          "value": 148,
          "threshold": 75,
          "passed": true
        },
        {
          "id": "swap_in.mean_critical",
          "description": "Average swap-in >= 1 MB/s",
          "metric": "swap_in_mb_s",
          "operator": ">=",
          "value": 0.0,
          "threshold": 1.0,
          "passed": false
        },
        {
          "id": "swap_in.active_fraction",
          "description": "Swap-in at or above 0.1 MB/s in at least 25% of samples",
          "metric": "swap_in_mb_s",
          "operator": ">=",
          "value": 0.0,
          "threshold": 0.25,
          "passed": false
        },
        {
          "id": "swap_used_gb.sufficient",
          "description": "At least 10 values covering at least 50% of the 150 expected samples",
          "metric": "swap_used_gb",
          "operator": ">=",
          "value": 148,
          "threshold": 75,
          "passed": true
        },
        {
          "id": "swap_used.nonzero",
          "description": "Some swap is in use",
          "metric": "swap_used_gb",
          "operator": ">",
          "value": 0.0,
          "threshold": 0,
          "passed": false
        }
      ],
      "evidence_refs": [
        {
          "kind": "series",
          "metric": "swap_in_mb_s",
          "snapshot_id": null,
          "timestamp": null,
          "start": "2026-12-19T07:52:02.071201Z",
          "end": "2026-12-19T08:07:02.071201Z",
          "name": null,
          "path": null,
          "value": 148,
          "note": "148 samples"
        },
        {
          "kind": "snapshot",
          "metric": "swap_in_mb_s",
          "snapshot_id": 1247,
          "timestamp": "2026-12-19T07:52:07Z",
          "start": null,
          "end": null,
          "name": null,
          "path": null,
          "value": 0.0,
          "note": "highest value in the window"
        },
        {
          "kind": "series",
          "metric": "swap_used_gb",
          "snapshot_id": null,
          "timestamp": null,
          "start": "2026-12-19T07:52:02.071201Z",
          "end": "2026-12-19T08:07:02.071201Z",
          "name": null,
          "path": null,
          "value": 148,
          "note": "148 samples"
        }
      ],
      "rule_id": "memory.swap",
      "rule_version": 2,
      "category": "memory",
      "lesson_key": "swap"
    },
    {
      "status": "ok",
      "title": "Inodes sufficient",
      "summary": "121,318 of 67,108,864 inodes are used (0.18%) on / on sdd. Plenty of inodes remain for new files.",
      "observations": [
        {
          "key": "disk_inodes_usage_percent.latest",
          "metric": "disk_inodes_usage_percent",
          "label": "Inode usage (latest)",
          "value": 0.18,
          "unit": "%",
          "aggregation": "latest"
        },
        {
          "key": "disk_inodes_usage_percent.max",
          "metric": "disk_inodes_usage_percent",
          "label": "Inode usage (peak)",
          "value": 0.18,
          "unit": "%",
          "aggregation": "max"
        },
        {
          "key": "disk_inodes_used.latest",
          "metric": "disk_inodes_used",
          "label": "Inodes used",
          "value": 121318,
          "unit": "inodes",
          "aggregation": "latest"
        },
        {
          "key": "disk_inodes_total.latest",
          "metric": "disk_inodes_total",
          "label": "Inodes total",
          "value": 67108864,
          "unit": "inodes",
          "aggregation": "latest"
        }
      ],
      "reasoning": [
        {
          "id": "disk_inodes_usage_percent.sufficient",
          "description": "At least 10 values covering at least 50% of the 150 expected samples",
          "metric": "disk_inodes_usage_percent",
          "operator": ">=",
          "value": 148,
          "threshold": 75,
          "passed": true
        },
        {
          "id": "inodes.latest_critical",
          "description": "Latest inode usage >= 90%",
          "metric": "disk_inodes_usage_percent",
          "operator": ">=",
          "value": 0.18,
          "threshold": 90.0,
          "passed": false
        },
        {
          "id": "inodes.latest_warning",
          "description": "Latest inode usage >= 80%",
          "metric": "disk_inodes_usage_percent",
          "operator": ">=",
          "value": 0.18,
          "threshold": 80.0,
          "passed": false
        }
      ],
      "evidence_refs": [
        {
          "kind": "series",
          "metric": "disk_inodes_usage_percent",
          "snapshot_id": null,
          "timestamp": null,
          "start": "2026-12-19T07:52:02.071201Z",
          "end": "2026-12-19T08:07:02.071201Z",
          "name": null,
          "path": null,
          "value": 148,
          "note": "148 samples"
        },
        {
          "kind": "device",
          "metric": null,
          "snapshot_id": null,
          "timestamp": null,
          "start": null,
          "end": null,
          "name": "sdd",
          "path": "/",
          "value": null,
          "note": "filesystem and its block device"
        }
      ],
      "rule_id": "disk.inodes",
      "rule_version": 1,
      "category": "disk",
      "lesson_key": "inodes"
    },
    {
      "status": "ok",
      "title": "Disk I/O light",
      "summary": "/ on sdd averaged 0.02 MB/s (1.5 IOPS), peaking at 0.11 MB/s and 10.0 IOPS; 5% of the data was reads. Montra does not know this device's capacity (an HDD manages ~150 IOPS, an NVMe SSD hundreds of thousands), so activity alone is not judged as a problem.",
      "observations": [
        {
          "key": "disk_mb_s.mean",
          "metric": "disk_mb_s",
          "label": "Total throughput (average)",
          "value": 0.02,
          "unit": "MB/s",
          "aggregation": "mean"
        },
        {
          "key": "disk_mb_s.p95",
          "metric": "disk_mb_s",
          "label": "Total throughput (95th percentile)",
          "value": 0.05,
          "unit": "MB/s",
          "aggregation": "p95"
        },
        {
          "key": "disk_mb_s.max",
          "metric": "disk_mb_s",
          "label": "Total throughput (peak)",
          "value": 0.11,
          "unit": "MB/s",
          "aggregation": "max"
        },
        {
          "key": "disk_iops.mean",
          "metric": "disk_iops",
          "label": "Total IOPS (average)",
          "value": 1.46,
          "unit": "IOPS",
          "aggregation": "mean"
        },
        {
          "key": "disk_iops.p95",
          "metric": "disk_iops",
          "label": "Total IOPS (95th percentile)",
          "value": 5.04,
          "unit": "IOPS",
          "aggregation": "p95"
        },
        {
          "key": "disk_iops.max",
          "metric": "disk_iops",
          "label": "Total IOPS (peak)",
          "value": 9.98,
          "unit": "IOPS",
          "aggregation": "max"
        },
        {
          "key": "disk_read_mb_s.mean",
          "metric": "disk_read_mb_s",
          "label": "Read throughput (average)",
          "value": 0.0,
          "unit": "MB/s",
          "aggregation": "mean"
        },
        {
          "key": "disk_read_mb_s.max",
          "metric": "disk_read_mb_s",
          "label": "Read throughput (peak)",
          "value": 0.1,
          "unit": "MB/s",
          "aggregation": "max"
        },
        {
          "key": "disk_write_mb_s.mean",
          "metric": "disk_write_mb_s",
          "label": "Write throughput (average)",
          "value": 0.02,
          "unit": "MB/s",
          "aggregation": "mean"
        },
        {
          "key": "disk_write_mb_s.max",
          "metric": "disk_write_mb_s",
          "label": "Write throughput (peak)",
          "value": 0.09,
          "unit": "MB/s",
          "aggregation": "max"
        },
        {
          "key": "disk_io.read_share",
          "metric": "disk_read_mb_s",
          "label": "Share of data read",
          "value": 0.051,
          "unit": "fraction",
          "aggregation": "fraction"
        }
      ],
      "reasoning": [
        {
          "id": "disk_read_iops.sufficient",
          "description": "At least 10 values covering at least 50% of the 150 expected samples",
          "metric": "disk_read_iops",
          "operator": ">=",
          "value": 148,
          "threshold": 75,
          "passed": true
        },
        {
          "id": "disk_io.mean_mb_s",
          "description": "Average throughput >= 50 MB/s",
          "metric": "disk_mb_s",
          "operator": ">=",
          "value": 0.016,
          "threshold": 50.0,
          "passed": false
        },
        {
          "id": "disk_io.mean_iops",
          "description": "Average IOPS >= 300",
          "metric": "disk_iops",
          "operator": ">=",
          "value": 1.465,
          "threshold": 300.0,
          "passed": false
        }
      ],
      "evidence_refs": [
        {
          "kind": "series",
          "metric": "disk_read_iops",
          "snapshot_id": null,
          "timestamp": null,
          "start": "2026-12-19T07:52:02.071201Z",
          "end": "2026-12-19T08:07:02.071201Z",
          "name": null,
          "path": null,
          "value": 148,
          "note": "148 samples"
        },
        {
          "kind": "series",
          "metric": "disk_write_iops",
          "snapshot_id": null,
          "timestamp": null,
          "start": "2026-12-19T07:52:02.071201Z",
          "end": "2026-12-19T08:07:02.071201Z",
          "name": null,
          "path": null,
          "value": 148,
          "note": "148 samples"
        },
        {
          "kind": "snapshot",
          "metric": "disk_iops",
          "snapshot_id": 1315,
          "timestamp": "2026-12-19T07:59:00Z",
          "start": null,
          "end": null,
          "name": null,
          "path": null,
          "value": 9.98,
          "note": "highest value in the window"
        },
        {
          "kind": "device",
          "metric": null,
          "snapshot_id": null,
          "timestamp": null,
          "start": null,
          "end": null,
          "name": "sdd",
          "path": "/",
          "value": null,
          "note": "filesystem and its block device"
        }
      ],
      "rule_id": "disk.io_activity",
      "rule_version": 1,
      "category": "disk",
      "lesson_key": "disk-io"
    },
    {
      "status": "ok",
      "title": "No I/O bottleneck indicated",
      "summary": "iowait averaged 0.0%, so the CPUs were not held back waiting for storage.",
      "observations": [
        {
          "key": "cpu_iowait_percent.mean",
          "metric": "cpu_iowait_percent",
          "label": "iowait (average)",
          "value": 0.04,
          "unit": "%",
          "aggregation": "mean"
        },
        {
          "key": "cpu_iowait_percent.p95",
          "metric": "cpu_iowait_percent",
          "label": "iowait (95th percentile)",
          "value": 0.1,
          "unit": "%",
          "aggregation": "p95"
        }
      ],
      "reasoning": [
        {
          "id": "cpu_iowait_percent.sufficient",
          "description": "At least 10 values covering at least 50% of the 150 expected samples",
          "metric": "cpu_iowait_percent",
          "operator": ">=",
          "value": 148,
          "threshold": 75,
          "passed": true
        },
        {
          "id": "iowait.mean_warning",
          "description": "Average iowait >= 10%",
          "metric": "cpu_iowait_percent",
          "operator": ">=",
          "value": 0.043,
          "threshold": 10.0,
          "passed": false
        }
      ],
      "evidence_refs": [
        {
          "kind": "series",
          "metric": "cpu_iowait_percent",
          "snapshot_id": null,
          "timestamp": null,
          "start": "2026-12-19T07:52:02.071201Z",
          "end": "2026-12-19T08:07:02.071201Z",
          "name": null,
          "path": null,
          "value": 148,
          "note": "148 samples"
        }
      ],
      "rule_id": "disk.iowait_correlation",
      "rule_version": 1,
      "category": "disk",
      "lesson_key": "iowait-and-disk"
    },
    {
      "status": "ok",
      "title": "Disk space sufficient",
      "summary": "/ on sdd is 0.6% full (949.5 GB free of 1,006.9 GB).",
      "observations": [
        {
          "key": "disk_usage_percent.latest",
          "metric": "disk_usage_percent",
          "label": "Disk usage (latest)",
          "value": 0.6,
          "unit": "%",
          "aggregation": "latest"
        },
        {
          "key": "disk_usage_percent.max",
          "metric": "disk_usage_percent",
          "label": "Disk usage (peak)",
          "value": 0.6,
          "unit": "%",
          "aggregation": "max"
        },
        {
          "key": "disk_free_gb.latest",
          "metric": "disk_free_gb",
          "label": "Free space (latest)",
          "value": 949.53,
          "unit": "GB",
          "aggregation": "latest"
        },
        {
          "key": "disk_total_gb.latest",
          "metric": "disk_total_gb",
          "label": "Filesystem size",
          "value": 1006.85,
          "unit": "GB",
          "aggregation": "latest"
        }
      ],
      "reasoning": [
        {
          "id": "disk_usage_percent.sufficient",
          "description": "At least 10 values covering at least 50% of the 150 expected samples",
          "metric": "disk_usage_percent",
          "operator": ">=",
          "value": 148,
          "threshold": 75,
          "passed": true
        },
        {
          "id": "disk_usage.latest_critical",
          "description": "Latest disk usage >= 90%",
          "metric": "disk_usage_percent",
          "operator": ">=",
          "value": 0.6,
          "threshold": 90.0,
          "passed": false
        },
        {
          "id": "disk_usage.latest_warning",
          "description": "Latest disk usage >= 80%",
          "metric": "disk_usage_percent",
          "operator": ">=",
          "value": 0.6,
          "threshold": 80.0,
          "passed": false
        }
      ],
      "evidence_refs": [
        {
          "kind": "series",
          "metric": "disk_usage_percent",
          "snapshot_id": null,
          "timestamp": null,
          "start": "2026-12-19T07:52:02.071201Z",
          "end": "2026-12-19T08:07:02.071201Z",
          "name": null,
          "path": null,
          "value": 148,
          "note": "148 samples"
        },
        {
          "kind": "device",
          "metric": null,
          "snapshot_id": null,
          "timestamp": null,
          "start": null,
          "end": null,
          "name": "sdd",
          "path": "/",
          "value": null,
          "note": "filesystem and its block device"
        }
      ],
      "rule_id": "disk.space",
      "rule_version": 1,
      "category": "disk",
      "lesson_key": "disk-space"
    },
    {
      "status": "ok",
      "title": "No network errors or drops",
      "summary": "No errors or drops on eth0 during the window.",
      "observations": [
        {
          "key": "interface.eth0.errors_total",
          "metric": "network_interfaces",
          "label": "eth0: errors (in + out)",
          "value": 0,
          "unit": "packets",
          "aggregation": "total"
        },
        {
          "key": "interface.eth0.drops_total",
          "metric": "network_interfaces",
          "label": "eth0: drops (in + out)",
          "value": 0,
          "unit": "packets",
          "aggregation": "total"
        },
        {
          "key": "interface.eth0.error_interval_share",
          "metric": "network_interfaces",
          "label": "eth0: share of intervals with errors",
          "value": 0.0,
          "unit": "fraction",
          "aggregation": "fraction"
        },
        {
          "key": "interface.eth0.drop_interval_share",
          "metric": "network_interfaces",
          "label": "eth0: share of intervals with drops",
          "value": 0.0,
          "unit": "fraction",
          "aggregation": "fraction"
        },
        {
          "key": "interface.eth0.intervals",
          "metric": "network_interfaces",
          "label": "eth0: intervals measured",
          "value": 148,
          "unit": "intervals",
          "aggregation": "count"
        }
      ],
      "reasoning": [
        {
          "id": "network_interfaces.sufficient",
          "description": "At least 10 values covering at least 50% of the 150 expected samples",
          "metric": "network_interfaces",
          "operator": ">=",
          "value": 148,
          "threshold": 75,
          "passed": true
        },
        {
          "id": "interface.eth0.errors",
          "description": "eth0: no errors",
          "metric": "network_interfaces",
          "operator": "==",
          "value": 0,
          "threshold": 0,
          "passed": true
        },
        {
          "id": "interface.eth0.drops_frequent",
          "description": "eth0: drops in fewer than 25% of intervals",
          "metric": "network_interfaces",
          "operator": "<",
          "value": 0.0,
          "threshold": 0.25,
          "passed": true
        }
      ],
      "evidence_refs": [
        {
          "kind": "interface",
          "metric": null,
          "snapshot_id": null,
          "timestamp": null,
          "start": null,
          "end": null,
          "name": "eth0",
          "path": null,
          "value": 0,
          "note": "status ok"
        },
        {
          "kind": "window",
          "metric": null,
          "snapshot_id": null,
          "timestamp": null,
          "start": "2026-12-19T07:52:02.071201Z",
          "end": "2026-12-19T08:07:02.071201Z",
          "name": null,
          "path": null,
          "value": null,
          "note": null
        }
      ],
      "rule_id": "network.errors_drops",
      "rule_version": 1,
      "category": "network",
      "lesson_key": "network-errors"
    }
  ]
}

