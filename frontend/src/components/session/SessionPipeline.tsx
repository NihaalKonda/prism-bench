import { AlertTriangle, Bot, Brain, Camera, Check, CircleSlash, FileText, ListChecks, Loader2, X } from "lucide-react"
import { useEffect, useState, type ReactNode } from "react"

import { formatMs } from "@/lib/format"
import type { Session } from "@/lib/types"
import { cn } from "@/lib/utils"

type StepState = "pending" | "active" | "done" | "warn" | "failed" | "skipped"

interface Step {
  key: string
  label: string
  icon: ReactNode
  state: StepState
  detail?: string
}

const SKIP_LABEL: Record<string, string> = {
  parse_error: "Unparseable",
  invalid_command: "Invalid command",
  infeasible: "Infeasible",
  no_commands: "No commands",
  aborted: "Aborted",
}

function useElapsed(active: boolean) {
  const [startedAt, setStartedAt] = useState<number | null>(null)
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (!active) {
      setStartedAt(null)
      return
    }
    setStartedAt(Date.now())
    const id = window.setInterval(() => setNow(Date.now()), 250)
    return () => window.clearInterval(id)
  }, [active])
  return startedAt === null ? null : Math.max(0, now - startedAt)
}

function steps(s: Session, vlmElapsed: number | null): Step[] {
  const terminal = ["completed", "failed", "aborted"].includes(s.status)
  const failedAt = s.status === "failed" ? s.failure_kind : null
  const done = s.execution.filter((e) => e.status === "done").length
  const total = s.execution.length

  const photo1: StepState = s.initial_image_url ? "done" : s.status === "capturing_initial" ? "active" : failedAt === "camera" ? "failed" : terminal ? "skipped" : "pending"

  let vlm: StepState = "pending"
  if (s.vlm_raw_text !== null) vlm = "done"
  else if (s.status === "querying_vlm") vlm = "active"
  else if (failedAt === "vlm_api") vlm = "failed"
  else if (terminal) vlm = "skipped"

  let plan: StepState = "pending"
  if (s.parse_ok !== null) plan = s.skip_reason && s.skip_reason !== "aborted" ? (s.skip_reason === "infeasible" || s.skip_reason === "no_commands" ? "warn" : "failed") : "done"
  else if (terminal) plan = "skipped"

  let robot: StepState = "pending"
  if (s.execution.some((e) => e.status === "failed")) robot = "failed"
  else if (s.status === "executing") robot = "active"
  else if (total > 0 && done === total) robot = "done"
  else if (total > 0 && done > 0) robot = "warn"
  else if (terminal || s.skip_reason) robot = "skipped"

  const photo2: StepState = s.final_image_url ? "done" : s.status === "capturing_final" ? "active" : terminal ? (failedAt === "camera" && s.initial_image_url ? "failed" : "skipped") : "pending"

  return [
    { key: "prompt", label: "Prompt saved", icon: <FileText />, state: "done" },
    { key: "photo1", label: "Initial photo", icon: <Camera />, state: photo1, detail: s.timings.capture_initial_ms ? formatMs(s.timings.capture_initial_ms) : undefined },
    {
      key: "vlm",
      label: "VLM",
      icon: <Brain />,
      state: vlm,
      detail: vlm === "active" ? formatMs(vlmElapsed) : s.vlm_latency_ms !== null ? formatMs(s.vlm_latency_ms) : undefined,
    },
    {
      key: "plan",
      label: "Plan check",
      icon: <ListChecks />,
      state: plan,
      detail: s.skip_reason ? SKIP_LABEL[s.skip_reason] : s.plan_valid ? `${s.plan_commands.length} command${s.plan_commands.length === 1 ? "" : "s"}` : undefined,
    },
    { key: "robot", label: "Robot", icon: <Bot />, state: robot, detail: total > 0 ? `${done}/${total}` : undefined },
    { key: "photo2", label: "Final photo", icon: <Camera />, state: photo2 },
  ]
}

const TONE: Record<StepState, string> = {
  pending: "border-neutral-800 text-neutral-600",
  active: "border-info/60 text-info",
  done: "border-success/50 text-success",
  warn: "border-warning/50 text-warning",
  failed: "border-destructive/60 text-destructive",
  skipped: "border-neutral-800 text-neutral-600",
}

function StepIcon({ state, icon }: { state: StepState; icon: ReactNode }) {
  if (state === "active") return <Loader2 className="animate-spin" />
  if (state === "done") return <Check />
  if (state === "failed") return <X />
  if (state === "warn") return <AlertTriangle />
  if (state === "skipped") return <CircleSlash />
  return <>{icon}</>
}

export function SessionPipeline({ session }: { session: Session }) {
  const vlmElapsed = useElapsed(session.status === "querying_vlm")
  const list = steps(session, vlmElapsed)
  return (
    <ol className="grid grid-cols-3 gap-y-4 sm:grid-cols-6">
      {list.map((step, i) => (
        <li key={step.key} className="relative flex flex-col items-center gap-1.5 text-center">
          {i > 0 && (
            <span
              className={cn(
                "absolute top-4 right-1/2 hidden h-px w-full sm:block",
                step.state === "pending" || step.state === "skipped" ? "bg-neutral-800" : "bg-neutral-600",
              )}
              aria-hidden
            />
          )}
          <span className={cn("relative z-10 flex size-8 items-center justify-center rounded-full border bg-card [&_svg]:size-4", TONE[step.state])}>
            <StepIcon state={step.state} icon={step.icon} />
          </span>
          <span className={cn("text-xs", step.state === "pending" || step.state === "skipped" ? "text-muted-foreground" : "text-foreground")}>{step.label}</span>
          <span className="h-4 font-mono text-[11px] text-muted-foreground">{step.detail}</span>
        </li>
      ))}
    </ol>
  )
}
