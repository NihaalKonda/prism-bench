// Graded PRISMBench evaluations. Mirrors backend/app/evals (serialize.py, leaderboard.py).
// Everything here is evaluator-side: none of it is ever sent to a model.

import type { CupKey, CupState } from "./types"

export type TaskId = "basic" | "spatial" | "memory" | "adaptive"
export type GraderState = Partial<Record<"1" | "2" | "3" | "4", string>>
export type MetricKey = "state_understanding" | "reasoning_planning" | "action_execution" | "goal_completion"

export interface MetricInfo {
  key: MetricKey
  label: string
  max: number
}

export interface TaskInfo {
  id: TaskId
  name: string
  prompts: number
  optimal_actions: number
  max_score: number
  initial_state: GraderState
  instructions: string[]
}

export interface TaskCatalog {
  tasks: TaskInfo[]
  metrics: MetricInfo[]
  auto_environment: boolean
  system_prompt_version: string
  answer_key_version: string
  grader_version: string
  max_action_turns: number
}

export type RunStatus = "queued" | "awaiting_setup" | "preparing" | "capturing_initial" | "running" | "capturing_final" | "completed" | "failed" | "aborted" | "superseded"
export const RUN_TERMINAL: RunStatus[] = ["completed", "failed", "aborted", "superseded"]
export const isRunTerminal = (s: RunStatus) => RUN_TERMINAL.includes(s)

export interface PlanAction {
  action: string
  source?: number | string
  destination?: number | string
}

export interface VlmCall {
  latency_ms: number
  returned_model: string | null
  model_match: boolean | null
  usage: Record<string, unknown> | null
  attempts: number
  finish_reason: string | null
  reasoning_trace: string | null
  at: string
}

export interface ActionEntry extends PlanAction {
  executed?: boolean
  status: "rejected" | "accepted" | "running" | "executed" | "failed" | "unavailable"
  raw: string
  turn: number
  error?: string | null
  motion?: string
  duration_ms?: number
  exit_code?: number | null
  log_tail?: string
  vlm?: VlmCall
}

export interface RunRecord {
  prompt: number
  instruction: string
  image_sent: boolean
  started_at: string
  finished_at: string | null
  response: { state?: Record<string, unknown>; feasible?: unknown; plan?: unknown }
  response_raw: string | null
  parse_ok: boolean | null
  parse_error: string | null
  plan_vlm: VlmCall | null
  actions: ActionEntry[]
  end_reason: "terminal" | "turn_limit" | "vlm_error" | "robot_failure" | "aborted" | null
  observed_before: GraderState | null
  observed_after: GraderState | null
  observation_source: string | null
}

export interface PromptGrade {
  prompt: number
  instruction: string
  expected_state_before: GraderState
  reported_state: GraderState
  state_fields_correct: number
  plan_valid: boolean
  plan_terminal_valid: boolean
  action_terminal_valid: boolean
  plan_execution_consistent: boolean
  expected_resolution: "pour" | "skip" | "declare_infeasible"
  matching_actions: number
  optimal_actions: number
  actual_actions: number
  goal_satisfied: boolean
  state_after: GraderState
}

export interface Grade {
  task: TaskId
  mode: "symbolic" | "verified"
  scores: Record<MetricKey, number>
  total: number
  counts: Record<string, number>
  prompts: PromptGrade[]
}

export interface Verified {
  mode: "verified"
  status: "verified" | "unavailable" | "discrepancy"
  source: "simulator" | "human" | null
  grade: Grade | null
  discrepancies: { prompt: number; when: "before" | "after"; cup: string; observed: string | null; symbolic: string | null }[]
  missing: number[]
  reason: string | null
}

export interface Agreement {
  matching: number
  total: number
  percent: number
  items?: { prompt: number; field: string; human: string | boolean; grader: string | boolean; match: boolean }[]
}

export interface Review {
  initial?: GraderState | null
  prompts?: Record<string, { after: GraderState | null; goal: boolean | null }>
  notes?: string | null
  reviewer?: string | null
  updated_at?: string
}

export interface Supplementary {
  timing_source?: "measured" | "estimated"
  model_calls: number
  avg_vlm_latency_ms: number | null
  vlm_ms: number | null
  robot_ms: number | null
  total_ms: number | null
}

export interface EvalRunSummary {
  id: string
  suite_id: string | null
  suite_index: number
  vlm_key: string
  vlm_label: string
  vlm_vendor: string | null
  vlm_model_id: string
  vlm_route: string
  task_id: TaskId
  task_name: string
  prompts_total: number
  prompts_done: number
  status: RunStatus
  phase: "planning" | "acting" | "pouring" | null
  current_prompt: number | null
  failure_kind: string | null
  error: string | null
  created_at: string
  started_at: string | null
  finished_at: string | null
  system_prompt_version: string
  answer_key_version: string
  environment: Record<string, unknown>
  notes: string | null
  score: number | null
  scores: Record<MetricKey, number> | null
  verified_status: Verified["status"] | null
  verified_score: number | null
  agreement: Agreement | null
  supplementary: Supplementary
  initial_image_url: string | null
  final_image_url: string | null
  abort_requested: boolean
}

export interface AnswerKeyPrompt {
  instruction: string
  state_before: GraderState
  feasible: boolean
  optimal_actions: number
  accepted_reference_sequences: PlanAction[][]
  state_after: GraderState
  expected_resolution: string
}

export interface EvalRunDetail extends EvalRunSummary {
  system_prompt: string
  vlm_config: Record<string, unknown>
  initial_image_raw_url: string | null
  final_image_raw_url: string | null
  timings: Record<string, number>
  records: RunRecord[]
  messages: { role: string; content: string | { type: string; text?: string; file?: string }[] }[]
  grade: Grade | null
  verified: Verified | null
  review: Review | null
  agreement: Agreement | null
  answer_key: { initial_state: GraderState; prompts: AnswerKeyPrompt[] }
}

export interface LeaderboardTask {
  status: "complete" | "unverified" | "incomplete" | "not_run"
  score: number | null
  metrics: Record<MetricKey, number> | null
  trials: number
  run_ids: string[]
  attempts: number
  latest_run_id: string | null
  latest_status: RunStatus | null
  avg_vlm_latency_ms: number | null
  avg_total_ms: number | null
}

export interface LeaderboardRow {
  vlm_key: string
  vlm_label: string
  vlm_vendor: string | null
  tasks: Record<TaskId, LeaderboardTask>
  complete: boolean
  tasks_complete: number
  total: number | null
  partial_total: number | null
  metrics: Record<MetricKey, number> | null
  supplementary: { timing_source?: "measured" | "estimated"; avg_vlm_latency_ms: number | null; avg_evaluation_ms: number | null }
}

export interface Leaderboard {
  mode: "symbolic" | "verified"
  tasks: { id: TaskId; name: string; max_score: number }[]
  metrics: MetricInfo[]
  rows: LeaderboardRow[]
  agreement: { runs_reviewed: number; matching: number; total: number; percent: number | null }
  answer_key_version: string
  grader_version: string
}

// --- cups: grader ids 1-4 <-> the app's (x,y) grid -----------------------------------------
export const CUP_IDS = ["1", "2", "3", "4"] as const
export const CUP_ID_TO_KEY: Record<string, CupKey> = { "1": "(0,0)", "2": "(1,0)", "3": "(0,1)", "4": "(1,1)" }
export const CUP_KEY_TO_ID = Object.fromEntries(Object.entries(CUP_ID_TO_KEY).map(([id, key]) => [key, id])) as Record<CupKey, string>
/** Labels CupGrid shows under each cell: the cup letters the model and operator use. */
export const CUP_NUMBER_LABELS: Partial<Record<CupKey, string>> = { "(0,0)": "cup A", "(1,0)": "cup B", "(0,1)": "cup C", "(1,1)": "cup D" }
const LETTER: Record<string, string> = { "1": "A", "2": "B", "3": "C", "4": "D" }
export const cupLetter = (v: unknown) => LETTER[String(v)] ?? String(v ?? "?")

export function toGrid(state: Record<string, unknown> | null | undefined): CupState {
  const out: CupState = {}
  for (const [k, v] of Object.entries(state ?? {})) {
    const key = CUP_ID_TO_KEY[k]
    if (key && typeof v === "string") out[key] = v
  }
  return out
}

export function fromGrid(state: CupState): GraderState {
  const out: GraderState = {}
  for (const [k, v] of Object.entries(state)) {
    const id = CUP_KEY_TO_ID[k as CupKey]
    if (id && v) out[id as keyof GraderState] = v === "clear water" ? "clear" : v
  }
  return out
}

export function describeAction(a: PlanAction): string {
  if (a.action === "pour") return `pour(${cupLetter(a.source)} → ${cupLetter(a.destination)})`
  return `${a.action}()`
}

export const RESOLUTION_LABEL: Record<string, string> = { pour: "pours + finish", skip: "skip", declare_infeasible: "declare infeasible" }

export const RUN_STATUS: Record<RunStatus, { label: string; tone: string; live?: boolean }> = {
  queued: { label: "Queued", tone: "text-neutral-400 border-neutral-700" },
  awaiting_setup: { label: "Paused · reset cups", tone: "text-warning border-warning/40" },
  preparing: { label: "Preparing cups", tone: "text-info border-info/40", live: true },
  capturing_initial: { label: "Photographing", tone: "text-info border-info/40", live: true },
  running: { label: "Running", tone: "text-info border-info/40", live: true },
  capturing_final: { label: "Final photo", tone: "text-info border-info/40", live: true },
  completed: { label: "Completed", tone: "text-success border-success/40" },
  failed: { label: "Failed", tone: "text-destructive border-destructive/50" },
  aborted: { label: "Aborted", tone: "text-neutral-400 border-neutral-700" },
  superseded: { label: "Replaced by retry", tone: "text-neutral-500 border-neutral-800" },
}

export const PHASE_LABEL: Record<string, string> = { planning: "model reporting state + plan", acting: "model issuing actions", pouring: "robot pouring" }

export const fmtScore = (v: number | null | undefined, digits = 2) => (v === null || v === undefined ? "—" : v.toFixed(digits).replace(/\.?0+$/, "") || "0")

export interface Suite {
  suite_id: string
  vlm_key: string
  vlm_label: string
  vlm_vendor: string | null
  vlm_model_id: string
  vlm_route: string
  created_at: string
  live: boolean
  complete: boolean
  total: number | null
  partial_total: number | null
  evaluations_completed: number
  runs: EvalRunDetail[]
}
