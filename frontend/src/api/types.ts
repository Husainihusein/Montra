/**
 * Types mirroring the backend's Pydantic response model (MetricSnapshotResponse in
 * backend/app/metrics.py). Keep these in step with the backend when fields change.
 *
 * Fields marked "investigation metric" were added for the investigation engine. The backend
 * always returns them, as null when unavailable (older agent, unsupported platform, first
 * sample); null never means 0. They are optional here because the dashboard does not use
 * them yet.
 */

export interface SystemInfo {
  hostname: string
  os: string
}

export interface CpuInfo {
  usage_percent: number
  logical_cores: number
  /** Null when the machine cannot report physical cores (some VMs). */
  physical_cores: number | null
  /** Investigation metric: load average over 1/5/15 minutes. */
  load_1?: number | null
  load_5?: number | null
  load_15?: number | null
  /** Investigation metric: share of CPU time by kind, 0–100. */
  user_percent?: number | null
  system_percent?: number | null
  iowait_percent?: number | null
  steal_percent?: number | null
}

export interface MemoryInfo {
  total_gb: number
  used_gb: number
  available_gb: number
  usage_percent: number
  /** Investigation metric: 0 means no swap is configured (then swap_usage_percent is null). */
  swap_total_gb?: number | null
  swap_used_gb?: number | null
  swap_usage_percent?: number | null
  /** Investigation metric: MB/s (1 MB = 1,000,000 bytes). */
  swap_in_mb_s?: number | null
  swap_out_mb_s?: number | null
}

export interface DiskInfo {
  path: string
  total_gb: number
  used_gb: number
  free_gb: number
  usage_percent: number
  /** Investigation metric: kernel name of the block device holding `path`, e.g. "sda1". */
  device?: string | null
  read_mb_s?: number | null
  write_mb_s?: number | null
  read_iops?: number | null
  write_iops?: number | null
  inodes_total?: number | null
  inodes_used?: number | null
  inodes_usage_percent?: number | null
}

/** Investigation metric: errors and dropped packets on one interface during a sample. */
export interface NetworkInterfaceInfo {
  name: string
  errors_in: number | null
  errors_out: number | null
  drops_in: number | null
  drops_out: number | null
}

export interface NetworkInfo {
  bytes_sent: number
  bytes_received: number
  /** Null on an agent's first snapshot, or when throughput could not be calculated. */
  elapsed_seconds: number | null
  upload_mb_s: number | null
  download_mb_s: number | null
  /** Investigation metric: null when not reported; [] when no interface qualified. */
  interfaces?: NetworkInterfaceInfo[] | null
}

export interface MetricSnapshot {
  id: number
  /** ISO 8601 UTC, e.g. "2026-12-18T03:43:42Z". */
  timestamp: string
  system: SystemInfo
  cpu: CpuInfo
  memory: MemoryInfo
  disk: DiskInfo
  network: NetworkInfo
}

/** Usage percentages at which a metric becomes a warning, then critical (backend/app/thresholds.py). */
export interface Threshold {
  warning: number
  critical: number
}

/** GET /api/v1/thresholds: the backend is the single source of truth for health limits. */
export interface Thresholds {
  cpu: Threshold
  memory: Threshold
  disk: Threshold
}

// --- Investigations ------------------------------------------------------------
// Hand-written mirrors of backend/app/investigations/schemas.py. Datetimes are ISO 8601
// strings with a timezone. Keep the unions in step with the backend Literals.

/** A finding's judgement. "unknown" means it could not be evaluated, never "healthy". */
export type InvestigationStatus = "critical" | "warning" | "info" | "ok" | "unknown"
export type FindingCategory = "evidence" | "cpu" | "memory" | "disk" | "network"
export type InvestigationScope = "all" | "cpu" | "memory" | "disk" | "network"
/** Investigations are stored once complete; Phase 4 may add pending states. */
export type InvestigationState = "completed"
export type Aggregation =
  | "latest" | "mean" | "p95" | "max" | "min" | "fraction" | "total" | "rate" | "count" | "value" | "correlation"
export type CheckOperator = ">=" | ">" | "<=" | "<" | "=="

/** One measured fact, e.g. the 95th percentile of CPU usage over the window. */
export interface Observation {
  key: string
  metric: string | null
  label: string
  value: number | string | null
  unit: string | null
  aggregation: Aggregation
}

/** One condition a rule evaluated. passed is null when it could not be evaluated. */
export interface Check {
  id: string
  description: string
  metric: string | null
  operator: CheckOperator | null
  value: number | null
  threshold: number | null
  passed: boolean | null
}

/** Where a finding's evidence lives: a series, a snapshot, a device, an interface or a window. */
export interface EvidenceRef {
  kind: "series" | "snapshot" | "device" | "interface" | "window"
  metric: string | null
  snapshot_id: number | null
  timestamp: string | null
  start: string | null
  end: string | null
  name: string | null
  path: string | null
  value: number | null
  note: string | null
}

export interface Finding {
  /** The stored finding's database id: how its guidance is requested. */
  id: number
  rule_id: string
  rule_version: number
  category: FindingCategory
  lesson_key: string
  status: InvestigationStatus
  title: string
  summary: string
  observations: Observation[]
  reasoning: Check[]
  evidence_refs: EvidenceRef[]
}

export type StatusCounts = Record<InvestigationStatus, number>

/** POST /api/v1/investigations body. window_end must include a timezone. */
export interface InvestigationRequest {
  hostname: string
  scope?: InvestigationScope
  /** 5 to 1440 minutes; the backend defaults to 15. */
  window_minutes?: number
  window_end?: string | null
}

/** One row of GET /api/v1/investigations (no findings). */
export interface InvestigationSummary {
  id: number
  hostname: string
  scope: InvestigationScope
  status: InvestigationState
  /** As computed and stored by the backend engine (see lib/investigation-status for how it
   * relates to the frontend's own worstStatus). */
  overall_status: InvestigationStatus
  window_start: string
  window_end: string
  requested_at: string
  completed_at: string | null
  engine_version: string
  status_counts: StatusCounts
}

/** Thresholds as stored with an investigation: warning/critical pairs or single numbers. */
export type InvestigationLimits = Record<string, number | Threshold>

/**
 * The evidence description stored with an investigation. The backend types it as a plain
 * dictionary, so every field is optional here: read it defensively.
 */
export interface EvidenceSummary {
  samples?: number
  expected_samples?: number
  sample_coverage?: number
  expected_interval_seconds?: number
  observed_median_interval_seconds?: number | null
  first_sample_at?: string | null
  last_sample_at?: string | null
  gap_count?: number
  total_gap_seconds?: number
  largest_gap_seconds?: number | null
  metric_coverage?: Record<string, number>
  limits?: InvestigationLimits
}

/** POST /api/v1/investigations and GET /api/v1/investigations/{id}. */
export interface InvestigationResponse extends InvestigationSummary {
  evidence_summary: EvidenceSummary
  findings: Finding[]
}

// --- Metric series (GET /api/v1/metrics/series; backend/app/metric_series/schemas.py) ---

/** A metric that can be charted: a metric_snapshots column, or a derived sum. */
export type SeriesMetric =
  | "cpu_usage_percent"
  | "cpu_user_percent"
  | "cpu_system_percent"
  | "cpu_iowait_percent"
  | "cpu_steal_percent"
  | "load_1"
  | "load_5"
  | "load_15"
  | "logical_cores"
  | "memory_usage_percent"
  | "memory_total_gb"
  | "memory_used_gb"
  | "memory_available_gb"
  | "swap_usage_percent"
  | "swap_total_gb"
  | "swap_used_gb"
  | "swap_in_mb_s"
  | "swap_out_mb_s"
  | "disk_usage_percent"
  | "disk_total_gb"
  | "disk_used_gb"
  | "disk_free_gb"
  | "disk_read_mb_s"
  | "disk_write_mb_s"
  | "disk_read_iops"
  | "disk_write_iops"
  | "disk_inodes_total"
  | "disk_inodes_used"
  | "disk_inodes_usage_percent"
  | "upload_mb_s"
  | "download_mb_s"
  /** Derived: read + write IOPS per snapshot; null when either is missing. */
  | "disk_iops"
  /** Derived: read + write MB/s per snapshot; null when either is missing. */
  | "disk_mb_s"

export interface SeriesMetricInfo {
  name: SeriesMetric
  unit: string | null
  derived: boolean
  /** Non-null values of this metric in the window (not the same as `samples`). */
  available: number
}

/** A stretch with no snapshots, with the same rules as an investigation's gaps. */
export interface SeriesGap {
  start: string
  end: string
  seconds: number
}

/** One actual snapshot. Timestamps carry microseconds; match exact snapshots by id. */
export interface RawSeriesPoint {
  timestamp: string
  snapshot_id: number
  /** Metric name -> value; null when the snapshot did not have it (never 0). */
  values: Record<string, number | null>
}

/** One metric within one bucket; avg/min/max are null when count is 0. */
export interface BucketStats {
  avg: number | null
  min: number | null
  max: number | null
  count: number
}

export interface BucketSeriesPoint {
  start: string
  /** The last bucket ends at the window end, so it may be shorter. */
  end: string
  /** Every snapshot in the bucket, with or without values for the requested metrics. */
  samples: number
  values: Record<string, BucketStats>
}

interface MetricSeriesBase {
  hostname: string
  start: string
  end: string
  expected_interval_seconds: number
  /** max(1, floor(window seconds / expected interval)), as for investigations. */
  expected_samples: number
  /** Snapshots actually stored in [start, end). Coverage = samples / expected_samples. */
  samples: number
  metrics: SeriesMetricInfo[]
  /** At most 500 (the largest, in time order); gap_count and total_gap_seconds cover all. */
  gaps: SeriesGap[]
  gap_count: number
  total_gap_seconds: number
  gaps_truncated: boolean
}

/** Raw when the actual snapshots fit in max_points, otherwise fixed-length buckets. */
export type MetricSeriesResponse =
  | (MetricSeriesBase & { resolution: "raw"; bucket_seconds: null; points: RawSeriesPoint[] })
  | (MetricSeriesBase & { resolution: "bucketed"; bucket_seconds: number; points: BucketSeriesPoint[] })

// --- Lessons (backend/app/learning/schemas.py) ---

export type LessonCategory = "basics" | "evidence" | "cpu" | "memory" | "disk" | "network"

/** A command's placeholder, filled with a finding's subject (e.g. the device "sdd"). */
export type PlaceholderKind = "device" | "mount" | "interface"

export interface EnvironmentNote {
  environment: "linux" | "wsl2" | "virtual-machine" | "container"
  note: string
}

export interface OutputField {
  field: string
  meaning: string
  look_for: string | null
}

/** A read-only Linux command from a lesson. Checked against the backend's read-only allowlist. */
export interface LessonCommand {
  id: string
  /** The command, with {device}, {mount} or {interface} where a finding's subject goes. */
  template: string
  purpose: string
  /** Debian/Ubuntu package that provides it when it is not installed by default. */
  package: string | null
  needs_root: boolean
  /** Written by hand to illustrate a typical result; not output from this machine. */
  example_output: string
  output_fields: OutputField[]
  look_for: string[]
  healthy_looks_like: string
  environment_notes: EnvironmentNote[]
  placeholders: PlaceholderKind[]
}

/** GET /api/v1/lessons: the latest version of every lesson, in learning order. */
export interface LessonSummary {
  key: string
  version: number
  title: string
  category: LessonCategory
  summary: string
  /** Visuals the lesson can show (not rendered yet). */
  visuals: string[]
}

/** GET /api/v1/lessons/{key}. Text is plain prose with `backticks` for inline code. */
export interface Lesson extends LessonSummary {
  /** What the concept is, in plain language. */
  concept: string[]
  why_it_matters: string[]
  /** Where Montra's numbers come from and how the rule judges them. */
  how_montra_measures: string[]
  /** What a finding with each status means; not every status is present. */
  status_guidance: Partial<Record<InvestigationStatus, string>>
  commands: LessonCommand[]
  terms: { term: string; definition: string }[]
  environment_notes: EnvironmentNote[]
  /** Keys of related lessons. */
  related: string[]
}

export interface LessonLink {
  key: string
  version: number
  title: string
  category: LessonCategory
  summary: string
}

// --- Guidance (GET /api/v1/investigations/{id}/findings/{finding_id}/guidance;
//     backend/app/guidance/responses.py) ---

/** advice: no change to the system. runtime: a temporary change to something running.
 * configuration: a persistent change. disruptive: interrupts work; never given as a command. */
export type ActionKind = "advice" | "runtime" | "configuration" | "disruptive"

/** A confirmed measurement: one of the finding's own observations. */
export interface MeasuredValue {
  key: string
  metric: string | null
  label: string
  value: number | string | null
  unit: string | null
  aggregation: Aggregation
}

export interface ResolvedTerm {
  term: string
  definition: string
  lesson: string
}

/** Another finding of the same investigation, with its stored status. */
export interface RelatedFinding {
  finding_id: number
  rule_id: string
  title: string
  status: InvestigationStatus
}

/** A read-only lesson command. `values` holds the finding's subject for its placeholders,
 * when the backend found exactly one safe value; others stay placeholders. */
export interface ResolvedCommand {
  lesson: string
  command: LessonCommand
  values: Partial<Record<PlaceholderKind, string>>
}

export interface Reading {
  if_you_see: string
  it_could_mean: string
  next: string | null
}

export interface ResolvedStep {
  id: string
  why: string
  command: ResolvedCommand
  readings: Reading[]
}

/** A possible cause, never a conclusion: always with ways to confirm or rule it out. */
export interface Hypothesis {
  statement: string
  confirm: string[]
  rule_out: string[]
}

export interface ResolvedAction {
  id: string
  title: string
  kind: ActionKind
  /** The situation the action is for. */
  when: string
  why_it_helps: string
  prerequisites: string[]
  risks: string[]
  side_effects: string[]
  rollback: string | null
  verify_commands: ResolvedCommand[]
  verify: string[]
  /** Runtime and configuration actions only. An example: never copied, never run. */
  example_command: string | null
  /** Placeholder in example_command -> what the learner must identify and put there. */
  placeholders: Record<string, string>
  needs_root: boolean
}

export interface GuidedStages {
  version: number
  variant: string
  understand: { meaning: string[]; measured: MeasuredValue[] }
  learn: { focus: string[]; terms: ResolvedTerm[]; lessons: LessonLink[]; related_findings: RelatedFinding[] }
  investigate: ResolvedStep[]
  interpret: { hypotheses: Hypothesis[]; limitations: string[] }
  resolve: { summary: string; actions: ResolvedAction[] } | null
}

export interface FindingGuidance {
  investigation_id: number
  finding_id: number
  rule_id: string
  rule_version: number
  status: InvestigationStatus
  /** The investigated window. Commands run today describe the present, not this window. */
  window_start: string
  window_end: string
  current_state_note: string
  lesson: LessonLink | null
  /** null when no guidance exists for this rule version; lesson_guidance is shown instead. */
  guidance: GuidedStages | null
  lesson_guidance: string | null
}
