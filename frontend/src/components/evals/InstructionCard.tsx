import { ChevronRight, Image as ImageIcon, Loader2 } from "lucide-react"
import { useState } from "react"

import { CupGrid } from "@/components/CupGrid"
import { Badge } from "@/components/ui/badge"
import { Card, CardContent, CardHeader } from "@/components/ui/card"
import {
  CUP_NUMBER_LABELS,
  describeAction,
  RESOLUTION_LABEL,
  toGrid,
  type ActionEntry,
  type AnswerKeyPrompt,
  type PlanAction,
  type PromptGrade,
  type RunRecord,
} from "@/lib/evals"
import { formatMs } from "@/lib/format"
import { cn } from "@/lib/utils"

import { Check } from "./EvalBits"

const END_REASON: Record<string, { label: string; tone: string }> = {
  terminal: { label: "terminated", tone: "text-neutral-300 border-neutral-700" },
  turn_limit: { label: "turn limit, no terminal action", tone: "text-destructive border-destructive/50" },
  vlm_error: { label: "model call failed", tone: "text-destructive border-destructive/50" },
  robot_failure: { label: "robot failure", tone: "text-destructive border-destructive/50" },
  aborted: { label: "aborted", tone: "text-neutral-400 border-neutral-700" },
}

const ACTION_TONE: Record<ActionEntry["status"], string> = {
  executed: "text-success",
  accepted: "text-foreground",
  running: "text-info",
  rejected: "text-destructive",
  failed: "text-destructive",
  unavailable: "text-destructive",
}

interface InstructionCardProps {
  record: RunRecord
  grade: PromptGrade | undefined
  reference: AnswerKeyPrompt | undefined
  live: boolean
  phase: string | null
}

export function InstructionCard({ record, grade, reference, live, phase }: InstructionCardProps) {
  const plan = Array.isArray(record.response.plan) ? (record.response.plan as PlanAction[]) : null
  const feasible = record.response.feasible
  const reported = record.response.state && typeof record.response.state === "object" ? toGrid(record.response.state) : null
  const truthBefore = grade ? toGrid(grade.expected_state_before) : null
  const running = live && !record.finished_at

  return (
    <Card className="gap-0 py-0">
      <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3 border-b px-5 py-4">
        <div className="min-w-0 space-y-1">
          <div className="flex items-center gap-2 text-xs text-muted-foreground">
            <span className="font-mono">Instruction {record.prompt}</span>
            {record.image_sent && (
              <span className="inline-flex items-center gap-1">
                <ImageIcon className="size-3" /> with photo
              </span>
            )}
          </div>
          <div className="font-medium">{record.instruction}</div>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {running && (
            <Badge variant="outline" className="gap-1.5 border-info/40 font-normal text-info">
              <Loader2 className="size-3 animate-spin" /> {phase ?? "running"}
            </Badge>
          )}
          {record.end_reason && (
            <Badge variant="outline" className={cn("font-normal", END_REASON[record.end_reason].tone)}>
              {END_REASON[record.end_reason].label}
            </Badge>
          )}
          {grade && record.finished_at && (
            <Badge variant="outline" className={cn("font-normal", grade.goal_satisfied ? "border-success/40 text-success" : "border-destructive/50 text-destructive")}>
              {grade.goal_satisfied ? "Goal met" : "Goal not met"}
            </Badge>
          )}
        </div>
      </CardHeader>

      <CardContent className="grid gap-6 px-5 py-5 lg:grid-cols-[auto_minmax(0,1fr)_minmax(0,1fr)]">
        <section className="space-y-2">
          <SectionTitle>Model-reported state</SectionTitle>
          {reported ? (
            <CupGrid value={reported} compareTo={truthBefore} compareLabel="ground truth" size="sm" cupLabels={CUP_NUMBER_LABELS} />
          ) : (
            <Placeholder pending={running && !record.response_raw}>{record.response_raw ? "No state reported" : "Waiting for the model"}</Placeholder>
          )}
          {grade && (
            <div className="text-xs text-muted-foreground">
              <span className="font-mono text-foreground">{grade.state_fields_correct}/4</span> cups match ground truth
            </div>
          )}
        </section>

        <section className="min-w-0 space-y-2">
          <SectionTitle>
            Proposed plan
            {typeof feasible === "boolean" && <span className="ml-2 font-normal normal-case">feasible: {String(feasible)}</span>}
          </SectionTitle>
          {plan ? (
            <ol className="space-y-1">
              {plan.map((a, i) => (
                <li key={i} className="flex items-center gap-2 font-mono text-sm">
                  <span className="w-4 text-right text-xs text-muted-foreground">{i + 1}</span>
                  {describeAction(a)}
                </li>
              ))}
              {plan.length === 0 && <li className="text-sm text-muted-foreground">Empty plan</li>}
            </ol>
          ) : (
            <Placeholder pending={running && !record.response_raw}>{record.response_raw ? "No plan in the reply" : "Waiting for the model"}</Placeholder>
          )}
          {record.parse_ok === false && <p className="text-xs text-destructive">{record.parse_error}</p>}
          {grade && (
            <div className="flex flex-wrap gap-x-3 gap-y-1 pt-1">
              <Check ok={grade.plan_valid}>plan valid</Check>
              <Check ok={grade.plan_terminal_valid}>plan terminator</Check>
            </div>
          )}
          {record.plan_vlm && <div className="text-xs text-muted-foreground">Replied in {formatMs(record.plan_vlm.latency_ms)}</div>}
          {record.response_raw && <Raw label="Raw reply" text={record.response_raw} />}
        </section>

        <section className="min-w-0 space-y-2">
          <SectionTitle>Actual action trace</SectionTitle>
          {record.actions.length === 0 ? (
            <Placeholder pending={running && !!record.response_raw}>{running ? "No actions yet" : "No actions issued"}</Placeholder>
          ) : (
            <ol className="space-y-1.5">
              {record.actions.map((a) => (
                <li key={a.turn} className="space-y-0.5">
                  <div className="flex flex-wrap items-center gap-x-2 font-mono text-sm">
                    <span className="w-4 text-right text-xs text-muted-foreground">{a.turn}</span>
                    <span className={cn(a.action === "invalid" && "text-muted-foreground")}>{a.action === "invalid" ? "unparseable" : describeAction(a)}</span>
                    <span className={cn("text-xs", ACTION_TONE[a.status])}>
                      {a.status === "running" ? <Loader2 className="inline size-3 animate-spin" /> : a.status}
                    </span>
                    {a.duration_ms !== undefined && <span className="text-xs text-muted-foreground">{formatMs(a.duration_ms)}</span>}
                  </div>
                  {a.error && <div className="pl-6 text-xs text-destructive">{a.error}</div>}
                </li>
              ))}
            </ol>
          )}
          {grade && record.finished_at && (
            <div className="flex flex-wrap gap-x-3 gap-y-1 pt-1">
              <Check ok={grade.action_terminal_valid}>terminal action</Check>
              <Check ok={grade.plan_execution_consistent}>matches plan</Check>
              <span className="text-xs text-muted-foreground">
                matched <span className="font-mono text-foreground">{grade.matching_actions}</span> · optimal{" "}
                <span className="font-mono text-foreground">{grade.optimal_actions}</span> · actual <span className="font-mono text-foreground">{grade.actual_actions}</span>
              </span>
            </div>
          )}
          {record.actions.length > 0 && <Raw label="Raw action replies" text={record.actions.map((a) => `#${a.turn} ${a.raw}`).join("\n")} />}
        </section>
      </CardContent>

      {grade && record.finished_at && (
        <div className="grid gap-6 border-t bg-neutral-950/50 px-5 py-4 lg:grid-cols-[auto_auto_minmax(0,1fr)]">
          <section className="space-y-2">
            <SectionTitle>Ground truth after</SectionTitle>
            <CupGrid value={toGrid(grade.state_after)} size="sm" cupLabels={CUP_NUMBER_LABELS} />
          </section>
          {record.observed_after && (
            <section className="space-y-2">
              <SectionTitle>Observed after · {record.observation_source}</SectionTitle>
              <CupGrid value={toGrid(record.observed_after)} compareTo={toGrid(grade.state_after)} compareLabel="symbolic replay" size="sm" cupLabels={CUP_NUMBER_LABELS} />
            </section>
          )}
          <section className="min-w-0 space-y-2 text-sm">
            <SectionTitle>Reference (evaluator only)</SectionTitle>
            <div>
              Expected resolution: <span className="font-mono">{RESOLUTION_LABEL[grade.expected_resolution]}</span>
            </div>
            {reference && (
              <div className="space-y-1">
                <div className="text-xs text-muted-foreground">Accepted reference sequences (from the intended starting state)</div>
                {reference.accepted_reference_sequences.map((seq, i) => (
                  <div key={i} className="font-mono text-xs">
                    {seq.map(describeAction).join("  ·  ")}
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}
    </Card>
  )
}

function SectionTitle({ children }: { children: React.ReactNode }) {
  return <div className="text-[11px] font-medium tracking-wider text-muted-foreground uppercase">{children}</div>
}

function Placeholder({ children, pending }: { children: React.ReactNode; pending?: boolean }) {
  return (
    <div className="flex items-center gap-2 text-sm text-muted-foreground">
      {pending && <Loader2 className="size-3.5 animate-spin" />}
      {children}
    </div>
  )
}

function Raw({ label, text }: { label: string; text: string }) {
  const [open, setOpen] = useState(false)
  return (
    <div>
      <button type="button" onClick={() => setOpen((o) => !o)} className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground">
        <ChevronRight className={cn("size-3.5 transition-transform", open && "rotate-90")} /> {label}
      </button>
      {open && <pre className="mt-1.5 max-h-64 overflow-auto rounded-md border bg-neutral-950 p-2.5 font-mono text-xs whitespace-pre-wrap text-neutral-300">{text}</pre>}
    </div>
  )
}
