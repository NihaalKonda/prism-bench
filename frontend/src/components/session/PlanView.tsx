import { AlertTriangle, Check, ChevronRight, CircleSlash, Clock, Loader2, X } from "lucide-react"
import { useState, type ReactNode } from "react"

import DecryptedText from "@/components/reactbits/DecryptedText"
import { CupGrid } from "@/components/CupGrid"
import { Badge } from "@/components/ui/badge"
import { formatMs } from "@/lib/format"
import type { CupState, ExecutionStep, Session } from "@/lib/types"
import { cn } from "@/lib/utils"

interface PlanViewProps {
  session: Session
  /** Present when ground truth can be edited. */
  onGroundTruthChange?: (next: CupState) => void
}

/** What the VLM saw and decided, next to the operator's ground truth, plus live command status. */
export function PlanView({ session: s, onGroundTruthChange }: PlanViewProps) {
  const hasReply = s.vlm_raw_text !== null
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start gap-6">
        <Labeled label="VLM saw">
          {s.plan_observations ? (
            <CupGrid value={s.plan_observations} compareTo={s.gt_initial_state} size="sm" />
          ) : (
            <Placeholder>{hasReply ? "No observations in reply" : "Waiting for VLM"}</Placeholder>
          )}
        </Labeled>
        <Labeled label="Ground truth" hint="never sent to the VLM">
          <CupGrid value={s.gt_initial_state} onChange={onGroundTruthChange} size="sm" />
        </Labeled>
        <div className="min-w-56 flex-1 space-y-3">
          <div className="flex flex-wrap gap-1.5">
            {s.plan_feasible === true && <Badge variant="outline" className="border-success/40 font-normal text-success">Feasible</Badge>}
            {s.plan_feasible === false && <Badge variant="outline" className="border-warning/40 font-normal text-warning">Says infeasible</Badge>}
            {s.parse_ok === false && <Badge variant="outline" className="border-destructive/50 font-normal text-destructive">Reply not parseable</Badge>}
            {s.vlm_model_match === false && (
              <Badge variant="outline" className="border-warning/40 font-normal text-warning">
                Answered by {s.vlm_returned_model}
              </Badge>
            )}
          </div>
          {s.parse_error && <p className="text-xs text-destructive">{s.parse_error}</p>}
          {s.plan_reasoning ? (
            <p className="text-sm leading-relaxed text-neutral-300">{s.plan_reasoning}</p>
          ) : (
            hasReply && <p className="text-sm text-muted-foreground">No reasoning given.</p>
          )}
        </div>
      </div>

      <CommandList session={s} />

      {hasReply && (
        <div className="space-y-1.5">
          <Disclosure title="Raw VLM reply">
            <Pre>{s.vlm_raw_text}</Pre>
          </Disclosure>
          {s.vlm_reasoning_trace && (
            <Disclosure title="Reasoning trace">
              <Pre>{s.vlm_reasoning_trace}</Pre>
            </Disclosure>
          )}
          {s.execution.some((e) => e.log_tail) && (
            <Disclosure title="Robot logs">
              {s.execution.map((e) => (
                <div key={e.index} className="space-y-1">
                  <div className="font-mono text-xs text-muted-foreground">
                    {e.index + 1}. {e.command} {e.episode !== undefined && e.episode !== null && `· episode ${e.episode}`}
                  </div>
                  <Pre>{e.log_tail || "(no output)"}</Pre>
                </div>
              ))}
            </Disclosure>
          )}
          <Disclosure title="Request details">
            <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 font-mono text-xs">
              <Meta k="returned model" v={s.vlm_returned_model} />
              <Meta k="latency" v={formatMs(s.vlm_latency_ms)} />
              <Meta k="attempts" v={s.vlm_attempts} />
              <Meta k="finish reason" v={s.vlm_finish_reason} />
              <Meta k="usage" v={s.vlm_usage ? JSON.stringify(s.vlm_usage) : null} />
              <Meta k="params" v={s.vlm_params ? JSON.stringify(s.vlm_params) : null} />
            </dl>
          </Disclosure>
        </div>
      )}
    </div>
  )
}

function CommandList({ session: s }: { session: Session }) {
  if (s.plan_commands.length === 0) {
    if (s.parse_ok === null) return null
    return <p className="text-sm text-muted-foreground">No commands: the robot did not move.</p>
  }
  return (
    <div className="overflow-hidden rounded-lg border">
      {s.plan_commands.map((c, i) => {
        const step = s.execution.find((e) => e.index === i)
        return (
          <div key={i} className="flex items-center gap-3 border-b px-3 py-2 last:border-b-0">
            <span className="w-5 font-mono text-xs text-muted-foreground">{i + 1}</span>
            <CommandStatus valid={c.valid} step={step} />
            <div className="min-w-0 flex-1">
              <DecryptedText
                text={c.raw}
                animateOn="view"
                speed={30}
                maxIterations={8}
                className="font-mono text-sm"
                encryptedClassName="font-mono text-sm text-neutral-600"
              />
              {c.error && <div className="text-xs text-destructive">{c.error}</div>}
              {step?.error && <div className="text-xs text-destructive">{step.error}</div>}
            </div>
            {c.motion && <span className="hidden font-mono text-[11px] text-muted-foreground sm:inline">{c.motion}</span>}
            <span className="w-14 text-right font-mono text-xs text-muted-foreground">{step?.duration_ms !== undefined ? formatMs(step.duration_ms) : ""}</span>
          </div>
        )
      })}
    </div>
  )
}

function CommandStatus({ valid, step }: { valid: boolean; step?: ExecutionStep }) {
  const base = "size-4 shrink-0"
  if (!valid) return <X className={cn(base, "text-destructive")} />
  if (!step) return <Clock className={cn(base, "text-neutral-600")} />
  switch (step.status) {
    case "running":
      return <Loader2 className={cn(base, "animate-spin text-warning")} />
    case "done":
      return <Check className={cn(base, "text-success")} />
    case "failed":
      return <AlertTriangle className={cn(base, "text-destructive")} />
    case "skipped":
      return <CircleSlash className={cn(base, "text-neutral-600")} />
    default:
      return <Clock className={cn(base, "text-neutral-500")} />
  }
}

function Labeled({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <div className="space-y-2">
      <div className="text-xs text-muted-foreground">
        {label}
        {hint && <span className="ml-1 text-neutral-600">· {hint}</span>}
      </div>
      {children}
    </div>
  )
}

function Placeholder({ children }: { children: ReactNode }) {
  return <div className="flex h-[150px] w-[160px] items-center justify-center rounded-lg border border-dashed text-center text-xs text-muted-foreground">{children}</div>
}

function Disclosure({ title, children }: { title: string; children: ReactNode }) {
  const [open, setOpen] = useState(false)
  return (
    <div>
      <button type="button" onClick={() => setOpen((o) => !o)} className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground">
        <ChevronRight className={cn("size-3.5 transition-transform", open && "rotate-90")} />
        {title}
      </button>
      {open && <div className="mt-2 space-y-3">{children}</div>}
    </div>
  )
}

function Pre({ children }: { children: ReactNode }) {
  return <pre className="max-h-80 overflow-auto rounded-md border bg-neutral-950 p-3 font-mono text-xs leading-relaxed whitespace-pre-wrap text-neutral-300">{children}</pre>
}

function Meta({ k, v }: { k: string; v: ReactNode }) {
  return (
    <>
      <dt className="text-muted-foreground">{k}</dt>
      <dd className="break-all text-neutral-300">{v ?? "—"}</dd>
    </>
  )
}
