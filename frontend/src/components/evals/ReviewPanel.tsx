import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Loader2, Save, UserCheck } from "lucide-react"
import { useState } from "react"
import { toast } from "sonner"

import { CupGrid } from "@/components/CupGrid"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { api } from "@/lib/api"
import { CUP_NUMBER_LABELS, fromGrid, toGrid, type EvalRunDetail, type Review } from "@/lib/evals"
import type { CupState } from "@/lib/types"
import { cn } from "@/lib/utils"

/**
 * Evaluator-side verification: label what the cups actually looked like and whether each goal was
 * met, independently of the grader. Feeds verified mode and grader-human agreement. Never sent to
 * a model. Label from the photos or the physical cups, not from the grader's columns.
 */
export function ReviewPanel({ run }: { run: EvalRunDetail }) {
  const queryClient = useQueryClient()
  const review = run.review ?? {}
  const [initial, setInitial] = useState<CupState>(toGrid(review.initial))
  const [after, setAfter] = useState<Record<string, CupState>>(() =>
    Object.fromEntries(run.records.map((r) => [String(r.prompt), toGrid(review.prompts?.[String(r.prompt)]?.after)])),
  )
  const [goals, setGoals] = useState<Record<string, boolean | null>>(() =>
    Object.fromEntries(run.records.map((r) => [String(r.prompt), review.prompts?.[String(r.prompt)]?.goal ?? null])),
  )
  const [reviewer, setReviewer] = useState(review.reviewer ?? "")

  const save = useMutation({
    mutationFn: () => {
      const body: Review = {
        initial: Object.keys(initial).length ? fromGrid(initial) : null,
        prompts: Object.fromEntries(
          run.records.map((r) => {
            const k = String(r.prompt)
            return [k, { after: Object.keys(after[k] ?? {}).length ? fromGrid(after[k]) : null, goal: goals[k] ?? null }]
          }),
        ),
        reviewer: reviewer.trim() || null,
      }
      return api.reviewEvalRun(run.id, body)
    },
    onSuccess: (r) => {
      queryClient.invalidateQueries({ queryKey: ["evals", "suite"] })
      queryClient.invalidateQueries({ queryKey: ["evals", "leaderboard"] })
      toast.success("Review saved", { description: r.agreement ? `Grader-human agreement ${r.agreement.percent}%` : undefined })
    },
    onError: (e: Error) => toast.error(e.message),
  })

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <UserCheck className="size-4 text-muted-foreground" /> Human verification
        </CardTitle>
        <CardDescription>
          Label the cups from the photos or the physical setup and judge each goal yourself, without looking at the grader. Complete labels enable verified scoring; every label counts toward grader-human agreement.
          The state before instruction n+1 is taken to be the state after instruction n.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-6">
        <div className="flex flex-wrap gap-6">
          <LabelGrid title="Observed setup (before 1)" value={initial} onChange={setInitial} />
          {run.records.map((r) => {
            const k = String(r.prompt)
            return (
              <div key={k} className="space-y-2">
                <LabelGrid title={`After instruction ${k}`} value={after[k] ?? {}} onChange={(v) => setAfter((s) => ({ ...s, [k]: v }))} />
                <div className="flex items-center justify-center gap-1">
                  <span className="mr-1 text-xs text-muted-foreground">Goal met?</span>
                  {([true, false, null] as const).map((v) => (
                    <button
                      key={String(v)}
                      type="button"
                      onClick={() => setGoals((g) => ({ ...g, [k]: v }))}
                      className={cn(
                        "rounded-full border px-2 py-0.5 text-xs transition-colors",
                        goals[k] === v ? "border-neutral-500 bg-accent text-foreground" : "text-muted-foreground hover:text-foreground",
                      )}
                    >
                      {v === null ? "—" : v ? "Yes" : "No"}
                    </button>
                  ))}
                </div>
              </div>
            )
          })}
        </div>
        <div className="flex flex-wrap items-end justify-between gap-3">
          <Input value={reviewer} onChange={(e) => setReviewer(e.target.value)} placeholder="Reviewer (optional)" className="max-w-xs" />
          <div className="flex items-center gap-4">
            {run.agreement && (
              <span className="text-sm text-muted-foreground">
                Agreement <span className="font-mono text-foreground">{run.agreement.percent}%</span> ({run.agreement.matching}/{run.agreement.total} labels)
              </span>
            )}
            <Button onClick={() => save.mutate()} disabled={save.isPending}>
              {save.isPending ? <Loader2 className="animate-spin" /> : <Save />} Save review
            </Button>
          </div>
        </div>
        {run.agreement?.items && run.agreement.items.some((i) => !i.match) && (
          <div className="rounded-lg border border-warning/40 bg-warning/10 p-3 text-sm">
            <div className="mb-1 font-medium text-warning">Labels that disagree with the grader</div>
            <ul className="space-y-0.5 font-mono text-xs">
              {run.agreement.items
                .filter((i) => !i.match)
                .map((i, n) => (
                  <li key={n}>
                    instruction {i.prompt} · {i.field}: human {String(i.human)} vs grader {String(i.grader)}
                  </li>
                ))}
            </ul>
          </div>
        )}
      </CardContent>
    </Card>
  )
}

function LabelGrid({ title, value, onChange }: { title: string; value: CupState; onChange: (v: CupState) => void }) {
  return (
    <div className="space-y-2">
      <div className="text-center text-xs text-muted-foreground">{title}</div>
      <CupGrid value={value} onChange={onChange} size="sm" cupLabels={CUP_NUMBER_LABELS} />
    </div>
  )
}
