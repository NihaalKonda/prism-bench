import { useMutation, useQueryClient } from "@tanstack/react-query"
import { ChevronRight, Download, RefreshCw, RotateCcw, TriangleAlert } from "lucide-react"
import { useState } from "react"
import { toast } from "sonner"

import { CupGrid } from "@/components/CupGrid"
import { RunStatusBadge, ScoreTiles, VerifiedBadge } from "@/components/evals/EvalBits"
import { InstructionCard } from "@/components/evals/InstructionCard"
import { ReviewPanel } from "@/components/evals/ReviewPanel"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { api } from "@/lib/api"
import { CUP_NUMBER_LABELS, fmtScore, isRunTerminal, PHASE_LABEL, toGrid, type EvalRunDetail, type GraderState, type MetricInfo, type Suite } from "@/lib/evals"
import { formatMs } from "@/lib/format"
import { cn } from "@/lib/utils"

/** One evaluation of a suite: live progress, scores, per-instruction trace and evaluator tools. */
const describeState = (s: GraderState) =>
  (["1", "2", "3", "4"] as const).map((k) => `Cup ${k}: ${s[k] ?? "?"}`).join("\n")

export function EvalSection({
  run,
  metrics,
  suiteId,
  onRetried,
}: {
  run: EvalRunDetail
  metrics: MetricInfo[]
  suiteId: string
  onRetried?: (suite: Suite) => void
}) {
  const queryClient = useQueryClient()
  const live = !isRunTerminal(run.status) && run.status !== "queued" && run.status !== "awaiting_setup"
  const [open, setOpen] = useState(false)
  const showBody = live || open

  const regrade = useMutation({
    mutationFn: () => api.regradeEvalRun(run.id),
    onSuccess: (r) => {
      queryClient.invalidateQueries({ queryKey: ["evals", "suite", suiteId] })
      toast.success("Regraded from the saved trace", { description: `${fmtScore(r.score)} / 25` })
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const retry = useMutation({
    mutationFn: () => api.retryEvalRun(run.id),
    onSuccess: (s) => {
      queryClient.setQueryData(["evals", "suite", s.suite_id], s)
      queryClient.invalidateQueries({ queryKey: ["evals"] })
      toast.success(`Retrying ${run.task_name}`, { description: "The old result no longer counts on the leaderboard." })
      onRetried?.(s)
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const askRetry = () => {
    const setup = describeState(run.answer_key.initial_state)
    if (window.confirm(`Retry ${run.task_name}?\n\nSet the cups to this evaluation's start first:\n${setup}\n\nThe arm moves as soon as the retry starts. The current result will be replaced and stop counting on the leaderboard.`)) {
      retry.mutate()
    }
  }

  return (
    <Card className="gap-0 py-0">
      <button type="button" onClick={() => setOpen((o) => !o)} className="flex w-full flex-wrap items-center gap-3 px-5 py-4 text-left">
        <ChevronRight className={cn("size-4 text-muted-foreground transition-transform", showBody && "rotate-90")} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-medium tracking-tight">{run.task_name}</span>
            <RunStatusBadge status={run.status} />
            {run.status === "completed" && <VerifiedBadge status={run.verified_status} source={run.verified?.source} reason={run.verified?.reason} />}
          </div>
          <div className="text-xs text-muted-foreground">
            {live && run.current_prompt
              ? `Instruction ${run.current_prompt} of ${run.prompts_total}${run.phase ? ` · ${PHASE_LABEL[run.phase]}` : ""}`
              : `${run.prompts_done}/${run.prompts_total} instructions`}
          </div>
        </div>
        <div className="text-right tabular-nums">
          <span className={cn("text-2xl font-semibold", run.score === null && "text-neutral-600")}>{run.status === "queued" || run.status === "awaiting_setup" ? "—" : fmtScore(run.score)}</span>
          <span className="text-sm text-muted-foreground"> / 25</span>
        </div>
      </button>

      {showBody && (
        <CardContent className="space-y-6 border-t px-5 py-5">
          {run.error && (
            <div className="flex items-start gap-2 rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
              <TriangleAlert className="mt-0.5 size-4 shrink-0" />
              <div>
                {run.error}
                {run.status !== "completed" && run.status !== "superseded" && <div className="text-destructive/80">This evaluation is incomplete: unreached instructions score zero and the leaderboard lists it as incomplete.</div>}
              </div>
            </div>
          )}

          <ScoreTiles scores={run.scores} total={run.score} metrics={metrics} />

          <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_300px]">
            <div className="overflow-hidden rounded-xl border">
              <div className="flex items-center justify-between border-b px-4 py-2 text-sm">
                <span>Initial camera observation</span>
                <span className="text-xs text-muted-foreground">the only image the model receives</span>
              </div>
              {run.initial_image_url ? (
                <img src={run.initial_image_url} alt="Initial overhead photo sent to the model" className="w-full bg-neutral-950" />
              ) : (
                <div className="flex aspect-[4/3] items-center justify-center text-sm text-muted-foreground">Waiting for the photo…</div>
              )}
            </div>
            <div className="space-y-4">
              <div className="space-y-2">
                <div className="text-xs text-muted-foreground">Starting cups</div>
                <CupGrid value={toGrid(run.answer_key.initial_state)} size="sm" cupLabels={CUP_NUMBER_LABELS} />
              </div>
              <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
                <Stat label="Model calls" value={String(run.supplementary.model_calls)} />
                <Stat label="Avg latency" value={formatMs(run.supplementary.avg_vlm_latency_ms)} />
                <Stat label="Robot time" value={formatMs(run.supplementary.robot_ms)} />
                <Stat label="Total" value={formatMs(run.supplementary.total_ms)} />
              </dl>
              <p className="text-xs text-muted-foreground">Latency and time are supplementary, not part of the score. {run.supplementary.timing_source === "estimated" && "Timings and model call count are estimates based on other models; original timings were not recorded."}</p>
              {isRunTerminal(run.status) && (
                <div className="flex flex-wrap gap-2">
                  <Button variant="outline" size="xs" disabled={regrade.isPending} onClick={() => regrade.mutate()} title="Recompute every grade from the saved trace: no model call, no robot">
                    <RefreshCw className={cn(regrade.isPending && "animate-spin")} /> Regrade
                  </Button>
                  {run.status !== "superseded" && (
                    <Button variant="outline" size="xs" disabled={retry.isPending} onClick={askRetry} title="Run this evaluation again with the same model; the new result replaces this one">
                      <RotateCcw className={cn(retry.isPending && "animate-spin")} /> Retry
                    </Button>
                  )}
                  <Button variant="outline" size="xs" asChild>
                    <a href={api.evalExports.runTrace(run.id)} download>
                      <Download /> Trace JSON
                    </a>
                  </Button>
                </div>
              )}
            </div>
          </div>

          <div className="space-y-4">
            {run.records.map((rec, i) => (
              <InstructionCard key={rec.prompt} record={rec} grade={run.grade?.prompts[i]} reference={run.answer_key.prompts[i]} live={live} phase={run.phase && PHASE_LABEL[run.phase]} />
            ))}
          </div>

          {isRunTerminal(run.status) && run.verified && <Verification run={run} />}
          {isRunTerminal(run.status) && run.records.length > 0 && <ReviewPanel key={run.review?.updated_at ?? "new"} run={run} />}
          <Transcript run={run} />
        </CardContent>
      )}
    </Card>
  )
}

function Verification({ run }: { run: EvalRunDetail }) {
  const v = run.verified!
  return (
    <div className="space-y-2 rounded-xl border p-4 text-sm">
      <div className="flex items-center gap-2 font-medium">
        Physical verification <VerifiedBadge status={v.status} source={v.source} reason={v.reason} />
      </div>
      <p className="text-muted-foreground">
        The score above replays confirmed robot actions; it is not, on its own, proof the robot physically succeeded. Verified scoring needs independent cup observations that agree with the
        replay.
      </p>
      {v.status === "verified" && v.grade && (
        <div>
          Verified score <span className="font-mono">{fmtScore(v.grade.total)}</span> / 25 · observations from the {v.source}
        </div>
      )}
      {v.reason && v.status !== "verified" && <p className="text-muted-foreground">{v.reason}</p>}
      {v.discrepancies.length > 0 && (
        <div className="rounded-lg border border-warning/40 bg-warning/10 p-3">
          <div className="mb-1 font-medium text-warning">Flagged for review: observed cups differ from the replay</div>
          <ul className="space-y-0.5 font-mono text-xs">
            {v.discrepancies.map((d, i) => (
              <li key={i}>
                instruction {d.prompt} {d.when} · cup {CUP_NUMBER_LABELS[toGridKey(d.cup)] ?? d.cup}: observed {d.observed ?? "—"} vs replay {d.symbolic ?? "—"}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

const toGridKey = (cup: string) => Object.keys(toGrid({ [cup]: "x" }))[0] as keyof typeof CUP_NUMBER_LABELS

function Transcript({ run }: { run: EvalRunDetail }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="rounded-xl border">
      <button type="button" onClick={() => setOpen((o) => !o)} className="flex w-full items-center gap-2 px-4 py-3 text-left text-sm">
        <ChevronRight className={cn("size-4 text-muted-foreground transition-transform", open && "rotate-90")} />
        Model transcript
        <span className="text-xs text-muted-foreground">exactly what the model was sent and replied ({run.messages.length} messages)</span>
      </button>
      {open && (
        <div className="space-y-2 border-t p-4">
          {run.messages.map((m, i) => (
            <div key={i} className={cn("rounded-lg border p-3", m.role === "assistant" ? "border-info/30 bg-info/5" : "bg-neutral-950")}>
              <div className="mb-1 font-mono text-[11px] tracking-wider text-muted-foreground uppercase">{m.role}</div>
              {typeof m.content === "string" ? (
                <pre className="max-h-72 overflow-auto font-mono text-xs whitespace-pre-wrap text-neutral-300">{m.content}</pre>
              ) : (
                m.content.map((part, j) =>
                  part.type === "image" ? (
                    <div key={j} className="mb-1 text-xs text-muted-foreground">
                      [image: {part.file}]
                    </div>
                  ) : (
                    <pre key={j} className="font-mono text-xs whitespace-pre-wrap text-neutral-300">
                      {part.text}
                    </pre>
                  ),
                )
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="font-mono">{value}</dd>
    </div>
  )
}

