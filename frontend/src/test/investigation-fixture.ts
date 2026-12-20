import type { InvestigationResponse } from "@/api/types"

/**
 * A trimmed real investigation response, with the host name replaced. The frame and four
 * findings come from investigation 2 (engine 1.1.0, a WSL2 dev machine); memory.pressure (with
 * a check that could not be evaluated, passed: null) and the unknown disk.inodes finding come
 * from investigation 3, an old-agent window. Every structural variant of the full 13-finding
 * response is kept: every response field, all categories, all five evidence reference kinds
 * with their populated fields, observation values that are numbers, strings and null, and
 * checks that passed, failed or could not be evaluated. Repeated observations, checks and
 * references were dropped, status_counts recounted, overall_status recomputed with engine
 * 1.2.0's rule, and metric_coverage cut to two entries.
 *
 * Finding ids are the real database ids (from GET /api/v1/investigations/2 and /3).
 *
 * Typed as an object literal, so TypeScript reports any field the frontend types lack or do
 * not expect: this keeps them aligned with the backend.
 */
export const REAL_INVESTIGATION: InvestigationResponse = {
  "id": 2,
  "hostname": "montra-dev",
  "scope": "all",
  "status": "completed",
  "overall_status": "unknown",
  "window_start": "2026-12-19T07:52:02.071201Z",
  "window_end": "2026-12-19T08:07:02.071201Z",
  "requested_at": "2026-12-19T08:07:02.071201Z",
  "completed_at": "2026-12-19T08:07:02.110328Z",
  "engine_version": "1.1.0",
  "status_counts": {
    "critical": 0,
    "warning": 0,
    "info": 0,
    "ok": 5,
    "unknown": 1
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
      "swap_in_mb_s": 0.987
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
      "id": 14,
      "rule_id": "evidence.coverage",
      "rule_version": 1,
      "category": "evidence",
      "lesson_key": "evidence-coverage"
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
      "id": 16,
      "rule_id": "cpu.load",
      "rule_version": 1,
      "category": "cpu",
      "lesson_key": "load-average"
    },
    {
      "status": "ok",
      "title": "No memory pressure",
      "summary": "Memory usage averaged 44.9% (peak 57.2%); as little as 2.04 GB of 4.77 GB was available. Montra measures usage from available memory, so page cache Linux can reclaim is not counted as used.",
      "observations": [
        {
          "key": "memory_usage_percent.mean",
          "metric": "memory_usage_percent",
          "label": "Memory usage (average)",
          "value": 44.88,
          "unit": "%",
          "aggregation": "mean"
        },
        {
          "key": "memory_usage_percent.p95",
          "metric": "memory_usage_percent",
          "label": "Memory usage (95th percentile)",
          "value": 52.2,
          "unit": "%",
          "aggregation": "p95"
        },
        {
          "key": "memory_usage_percent.max",
          "metric": "memory_usage_percent",
          "label": "Memory usage (peak)",
          "value": 57.2,
          "unit": "%",
          "aggregation": "max"
        },
        {
          "key": "memory_available_gb.min",
          "metric": "memory_available_gb",
          "label": "Available memory (lowest)",
          "value": 2.04,
          "unit": "GB",
          "aggregation": "min"
        },
        {
          "key": "memory_available_gb.latest",
          "metric": "memory_available_gb",
          "label": "Available memory (latest)",
          "value": 2.67,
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
          "value": null,
          "threshold": 0.25,
          "passed": null
        }
      ],
      "evidence_refs": [
        {
          "kind": "snapshot",
          "metric": "memory_usage_percent",
          "snapshot_id": 446,
          "timestamp": "2026-12-19T06:28:16Z",
          "start": null,
          "end": null,
          "name": null,
          "path": null,
          "value": 57.2,
          "note": "highest value in the window"
        },
        {
          "kind": "series",
          "metric": "swap_in_mb_s",
          "snapshot_id": null,
          "timestamp": null,
          "start": "2026-12-19T06:15:00Z",
          "end": "2026-12-19T06:30:00Z",
          "name": null,
          "path": null,
          "value": 0,
          "note": "0 samples"
        }
      ],
      "id": 29,
      "rule_id": "memory.pressure",
      "rule_version": 1,
      "category": "memory",
      "lesson_key": "linux-memory"
    },
    {
      "status": "ok",
      "title": "Disk I/O light",
      "summary": "/ on sdd averaged 0.02 MB/s (1.5 IOPS), peaking at 0.11 MB/s and 10.0 IOPS; 5% of the data was reads. Montra does not know this device's capacity (an HDD manages ~150 IOPS, an NVMe SSD hundreds of thousands), so activity alone is not judged as a problem.",
      "observations": [
        {
          "key": "disk_iops.p95",
          "metric": "disk_iops",
          "label": "Total IOPS (95th percentile)",
          "value": 5.04,
          "unit": "IOPS",
          "aggregation": "p95"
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
      "id": 23,
      "rule_id": "disk.io_activity",
      "rule_version": 1,
      "category": "disk",
      "lesson_key": "disk-io"
    },
    {
      "status": "unknown",
      "title": "Inode usage unknown",
      "summary": "No inode data in this window. Either the agent was not running, or it is older than this metric or the system cannot provide it.",
      "observations": [],
      "reasoning": [
        {
          "id": "disk_inodes_usage_percent.sufficient",
          "description": "At least 10 values covering at least 50% of the 150 expected samples",
          "metric": "disk_inodes_usage_percent",
          "operator": ">=",
          "value": 0,
          "threshold": 75,
          "passed": false
        }
      ],
      "evidence_refs": [
        {
          "kind": "window",
          "metric": null,
          "snapshot_id": null,
          "timestamp": null,
          "start": "2026-12-19T06:15:00Z",
          "end": "2026-12-19T06:30:00Z",
          "name": null,
          "path": null,
          "value": null,
          "note": null
        },
        {
          "kind": "device",
          "metric": null,
          "snapshot_id": null,
          "timestamp": null,
          "start": null,
          "end": null,
          "name": null,
          "path": "/",
          "value": null,
          "note": "filesystem and its block device"
        }
      ],
      "id": 36,
      "rule_id": "disk.inodes",
      "rule_version": 1,
      "category": "disk",
      "lesson_key": "inodes"
    },
    {
      "status": "ok",
      "title": "No network errors or drops",
      "summary": "No errors or drops on eth0 during the window.",
      "observations": [
        {
          "key": "interface.eth0.drops_total",
          "metric": "network_interfaces",
          "label": "eth0: drops (in + out)",
          "value": 0,
          "unit": "packets",
          "aggregation": "total"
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
      "id": 26,
      "rule_id": "network.errors_drops",
      "rule_version": 1,
      "category": "network",
      "lesson_key": "network-errors"
    }
  ]
}
