// Mirrors the JSON returned by the FastAPI backend (backend/app/schemas.py).

export const CUP_KEYS = ["(0,0)", "(1,0)", "(0,1)", "(1,1)"] as const
export type CupKey = (typeof CUP_KEYS)[number]
export type CupState = Partial<Record<CupKey, string>>

export type SessionStatus =
  | "queued"
  | "capturing_initial"
  | "querying_vlm"
  | "executing"
  | "capturing_final"
  | "completed"
  | "failed"
  | "aborted"

export const TERMINAL_STATUSES: SessionStatus[] = ["completed", "failed", "aborted"]
export const isTerminal = (status: SessionStatus) => TERMINAL_STATUSES.includes(status)

export interface ModelInfo {
  key: string
  label: string
  vendor: string | null
  route: string
  provider: string
  model: string
  base_url: string | null
  ready: boolean
  issues: string[]
  dev_only: boolean
}

export interface PingResult {
  ok: boolean
  text?: string
  returned_model?: string | null
  model_match?: boolean | null
  latency_ms?: number
  error?: string | null
}

export interface CommandCheck {
  raw: string
  valid: boolean
  error: string | null
  motion: string | null
}

export type StepStatus = "pending" | "running" | "done" | "failed" | "skipped"

export interface ExecutionStep {
  index: number
  command: string
  motion: string | null
  status: StepStatus
  started_at?: string
  ended_at?: string
  duration_ms?: number
  exit_code?: number | null
  episode?: number | null
  log_tail?: string
  error?: string | null
}

export interface Session {
  id: string
  benchmark_id: string
  seq: number
  prompt: string
  repeat_of: string | null
  status: SessionStatus
  failure_kind: "camera" | "vlm_api" | "robot" | "internal" | null
  skip_reason: "parse_error" | "invalid_command" | "infeasible" | "no_commands" | "aborted" | null
  error: string | null
  created_at: string
  started_at: string | null
  finished_at: string | null
  timings: Record<string, number>
  initial_image_url: string | null
  initial_image_raw_url: string | null
  final_image_url: string | null
  final_image_raw_url: string | null
  vlm_raw_text: string | null
  vlm_reasoning_trace: string | null
  vlm_returned_model: string | null
  vlm_model_match: boolean | null
  vlm_usage: Record<string, unknown> | null
  vlm_latency_ms: number | null
  vlm_params: Record<string, unknown> | null
  vlm_attempts: number | null
  vlm_finish_reason: string | null
  parse_ok: boolean | null
  parse_error: string | null
  plan_observations: CupState | null
  plan_reasoning: string | null
  plan_feasible: boolean | null
  plan_commands: CommandCheck[]
  plan_valid: boolean | null
  execution: ExecutionStep[]
  gt_initial_state: CupState | null
  gt_success: boolean | null
  gt_notes: string | null
  abort_requested: boolean
}

export interface Stats {
  sessions: number
  completed: number
  failed: number
  aborted: number
  labeled: number
  passed: number
  pass_rate: number | null
  parse_ok_rate: number | null
  avg_latency_ms: number | null
}

export interface EvalResult {
  evaluator: string
  status: "scored" | "not_connected" | "error"
  score: number | null
  metrics: Record<string, unknown>
  per_session: Record<string, unknown>[]
  details: Record<string, unknown>
  evaluated_at: string
}

export type BenchmarkStatus = "active" | "ended" | "evaluated"

export interface Benchmark {
  id: string
  name: string | null
  notes: string | null
  vlm_key: string
  vlm_label: string
  vlm_vendor: string | null
  vlm_model_id: string
  vlm_route: string
  system_prompt_version: string
  status: BenchmarkStatus
  started_at: string
  ended_at: string | null
  eval_result: EvalResult | null
  score: number | null
  stats: Stats
}

export interface BenchmarkDetail extends Benchmark {
  system_prompt: string
  vlm_config: Record<string, unknown>
  settings_snapshot: Record<string, unknown>
  sessions: Session[]
}

export interface LeaderboardRow {
  vlm_key: string
  vlm_label: string
  vlm_vendor: string | null
  benchmarks: number
  sessions: number
  labeled: number
  pass_rate: number | null
  parse_ok_rate: number | null
  avg_latency_ms: number | null
  best_score: number | null
  latest_score: number | null
}

export interface BenchmarkList {
  benchmarks: Benchmark[]
  leaderboard: LeaderboardRow[]
}

export interface Health {
  dev_mode: boolean
  camera: { mode: string; ok: boolean; error?: string | null; resolution?: string | null; index?: number }
  robot: { mode: string; ok: boolean; motions_mapped: number; motions_total: number; issues: string[]; port?: string }
  sim: boolean
  evaluator: string
  max_commands: number
  system_prompt_version: string
  active_benchmark_id: string | null
  running_session_id: string | null
}

export interface SimState {
  cups: CupState
  options: string[]
}
