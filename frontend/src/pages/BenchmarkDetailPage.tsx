import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { ArrowLeft, Download, FileText, RefreshCw, Trash2 } from "lucide-react"
import { Link, useNavigate, useParams } from "react-router"
import { toast } from "sonner"

import { EvalResultCard } from "@/components/EvalResultCard"
import { SessionCard } from "@/components/session/SessionCard"
import { StatTile } from "@/components/StatTile"
import { BenchmarkStatusBadge, OutcomeBadges, VerdictBadge } from "@/components/StatusBadge"
import { SystemPromptDialog } from "@/components/SystemPromptDialog"
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { api } from "@/lib/api"
import { formatDate, routeLabel } from "@/lib/format"
import { cn } from "@/lib/utils"

const pct = (rate: number | null) => (rate === null ? null : Math.round(rate * 100))

export function BenchmarkDetailPage() {
  const { id = "" } = useParams()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const q = useQuery({ queryKey: ["benchmarks", "detail", id], queryFn: () => api.benchmark(id) })

  const evaluate = useMutation({
    mutationFn: () => api.evaluate(id),
    onSuccess: (b) => {
      queryClient.setQueryData(["benchmarks", "detail", id], b)
      queryClient.invalidateQueries({ queryKey: ["benchmarks", "list"] })
      toast.success("Eval re-run")
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const remove = useMutation({
    mutationFn: () => api.deleteBenchmark(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["benchmarks"] })
      navigate("/history")
      toast.success("Benchmark deleted")
    },
    onError: (e: Error) => toast.error(e.message),
  })

  if (q.isPending) return <Skeleton className="h-96 rounded-xl" />
  if (q.isError) return <p className="text-sm text-destructive">{q.error.message}</p>
  const b = q.data

  return (
    <div className="space-y-8">
      <Link to="/history" className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
        <ArrowLeft className="size-3.5" /> History
      </Link>

      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-semibold tracking-tight">{b.name ?? b.vlm_label}</h1>
            <BenchmarkStatusBadge status={b.status} />
          </div>
          <p className="text-sm text-muted-foreground">
            {b.vlm_label} · {b.vlm_vendor} · {routeLabel(b.vlm_route)} · <span className="font-mono">{b.vlm_model_id}</span>
          </p>
          <p className="text-xs text-muted-foreground">
            {formatDate(b.started_at)} → {b.ended_at ? formatDate(b.ended_at) : "still running"}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <SystemPromptDialog
            text={b.system_prompt}
            version={b.system_prompt_version}
            trigger={
              <Button variant="outline" size="sm">
                <FileText /> Prompt <span className="font-mono text-xs text-muted-foreground">{b.system_prompt_version}</span>
              </Button>
            }
          />
          {b.status !== "active" && (
            <Button variant="outline" size="sm" disabled={evaluate.isPending} onClick={() => evaluate.mutate()}>
              <RefreshCw className={cn(evaluate.isPending && "animate-spin")} /> Re-run eval
            </Button>
          )}
          <Button variant="outline" size="sm" asChild>
            <a href={api.exportUrl(b.id)} download>
              <Download /> Export .zip
            </a>
          </Button>
          <AlertDialog>
            <AlertDialogTrigger asChild>
              <Button variant="ghost" size="sm" className="text-muted-foreground hover:text-destructive" disabled={remove.isPending}>
                <Trash2 /> Delete
              </Button>
            </AlertDialogTrigger>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>Delete this benchmark?</AlertDialogTitle>
                <AlertDialogDescription>
                  Removes its {b.stats.sessions} session{b.stats.sessions === 1 ? "" : "s"}, their photos and the eval result. This can't be undone. Export it first if you might need it.
                </AlertDialogDescription>
              </AlertDialogHeader>
              <AlertDialogFooter>
                <AlertDialogCancel>Cancel</AlertDialogCancel>
                <AlertDialogAction onClick={() => remove.mutate()} className="bg-destructive text-white hover:bg-destructive/90">
                  Delete
                </AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        </div>
      </div>

      {b.status === "active" && (
        <div className="rounded-lg border border-info/40 bg-info/10 px-4 py-3 text-sm">
          This benchmark is still running.{" "}
          <Link to="/" className="underline underline-offset-4">
            Go to Run
          </Link>
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-3 lg:grid-cols-5">
        <StatTile label="Sessions" value={b.stats.sessions} hint={`${b.stats.completed} completed · ${b.stats.failed} failed`} />
        <StatTile label="Operator pass rate" value={pct(b.stats.pass_rate)} suffix="%" hint={`${b.stats.passed}/${b.stats.labeled} labeled`} />
        <StatTile label="Parseable replies" value={pct(b.stats.parse_ok_rate)} suffix="%" />
        <StatTile label="Avg VLM latency" value={b.stats.avg_latency_ms === null ? null : b.stats.avg_latency_ms / 1000} suffix=" s" decimals={1} />
        <StatTile label="Eval score" value={b.score} decimals={2} hint={b.eval_result?.status === "not_connected" ? "evaluator not connected" : undefined} />
      </div>

      <EvalResultCard result={b.eval_result} />

      <section className="space-y-3">
        <h2 className="text-lg font-medium tracking-tight">Sessions</h2>
        {b.sessions.length === 0 ? (
          <p className="text-sm text-muted-foreground">No sessions were run.</p>
        ) : (
          <Accordion type="multiple" className="rounded-xl border bg-card">
            {b.sessions.map((s) => (
              <AccordionItem key={s.id} value={s.id} className="px-5">
                <AccordionTrigger className="hover:no-underline">
                  <div className="flex min-w-0 flex-1 items-center gap-3 text-left">
                    <span className="font-mono text-xs text-muted-foreground">#{s.seq}</span>
                    <span className="truncate">{s.prompt}</span>
                    <span className="ml-auto flex shrink-0 items-center gap-2 pr-2">
                      <OutcomeBadges session={s} />
                      <VerdictBadge success={s.gt_success} />
                    </span>
                  </div>
                </AccordionTrigger>
                <AccordionContent className="pt-2 pb-6">
                  <SessionCard session={s} bare />
                </AccordionContent>
              </AccordionItem>
            ))}
          </Accordion>
        )}
      </section>
    </div>
  )
}
