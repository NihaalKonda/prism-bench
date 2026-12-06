import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { FileText, Loader2, Play, ServerCrash, Square, Trophy } from "lucide-react"
import { useEffect, useState } from "react"
import { Link, useSearchParams } from "react-router"
import { toast } from "sonner"

import { CameraFeed } from "@/components/CameraFeed"
import { CupGrid } from "@/components/CupGrid"
import { EvalSection } from "@/components/evals/EvalSection"
import { ModelPicker } from "@/components/ModelPicker"
import { SystemPromptDialog } from "@/components/SystemPromptDialog"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { api } from "@/lib/api"
import { CUP_NUMBER_LABELS, fmtScore, toGrid, type Suite, type TaskInfo } from "@/lib/evals"
import { routeLabel } from "@/lib/format"

/**
 * Run eval: pick a model, press Run eval, and the whole benchmark runs on this page. All four
 * evaluations run in order, each with the standardized system prompt, one photo with its first
 * instruction and its own conversation. After each evaluation the run pauses so the cups can be
 * reset; Resume eval starts the next one. Grades appear here as they come in.
 */
export function RunPage() {
  const queryClient = useQueryClient()
  const [params, setParams] = useSearchParams()
  const linkedRun = params.get("run")

  const health = useQuery({ queryKey: ["health"], queryFn: api.health, refetchInterval: 5000 })
  const models = useQuery({ queryKey: ["models"], queryFn: api.models })
  const catalog = useQuery({ queryKey: ["evals", "tasks"], queryFn: api.evalTasks })
  const prompt = useQuery({ queryKey: ["evals", "system-prompt"], queryFn: api.evalSystemPrompt })

  const [model, setModel] = useState<string | null>(null)
  const [suiteId, setSuiteId] = useState<string | null>(null)

  // Keep an explicitly opened or active suite; otherwise show the selected model's latest run.
  const linked = useQuery({ queryKey: ["evals", "run", linkedRun], queryFn: () => api.evalRun(linkedRun!), enabled: !!linkedRun })
  const latest = useQuery({
    queryKey: ["evals", "suite", "latest", model],
    queryFn: () => api.latestSuite(model ?? undefined),
    enabled: !linkedRun && !suiteId,
    refetchInterval: (q) => (q.state.data?.live ? 1000 : false),
  })
  useEffect(() => {
    const m = linked.data?.vlm_key ?? latest.data?.vlm_key
    if (m && !model) setModel(m)
  }, [linked.data, latest.data, model])
  const displayedSuiteId = suiteId ?? linked.data?.suite_id

  const suite = useQuery({
    queryKey: ["evals", "suite", displayedSuiteId],
    queryFn: () => api.suite(displayedSuiteId!),
    enabled: !!displayedSuiteId,
    refetchInterval: (q) => (q.state.data?.live ? 1000 : false),
  })
  const current = displayedSuiteId ? suite.data : latest.data ?? undefined
  const live = !!current?.live
  const paused = current?.runs.find((r) => r.status === "awaiting_setup")
  const nextTask = catalog.data?.tasks.find((t) => t.id === (paused?.task_id ?? "basic"))
  const selected = models.data?.find((m) => m.key === model)

  useEffect(() => {
    if (current && !current.live) {
      queryClient.invalidateQueries({ queryKey: ["evals", "leaderboard"] })
      if (suiteId) {
        setSuiteId(null)
        queryClient.invalidateQueries({ queryKey: ["evals", "suite", "latest"] })
      }
    }
  }, [current?.live, current, queryClient, suiteId])

  const start = useMutation({
    mutationFn: () => api.startEvalSuite({ vlm_key: model! }),
    onSuccess: (s) => {
      setSuiteId(s.suite_id)
      setParams({})
      queryClient.setQueryData(["evals", "suite", s.suite_id], s)
      toast.success(`Evaluation started for ${s.vlm_label}`, { description: "Four evaluations. The run pauses after each one so you can reset the cups." })
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const resume = useMutation({
    mutationFn: () => api.resumeSuite(current!.suite_id),
    onSuccess: (s) => queryClient.setQueryData(["evals", "suite", s.suite_id], s),
    onError: (e: Error) => toast.error(e.message),
  })
  const stop = useMutation({
    mutationFn: () => api.abortSuite(current!.suite_id),
    onSuccess: () => toast("Stopping", { description: "A pour that has started always finishes. Evaluations not started yet are skipped." }),
    onError: (e: Error) => toast.error(e.message),
  })

  if (health.isError) return <BackendDown message={health.error.message} />

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-2xl space-y-1">
          <h1 className="text-2xl font-semibold tracking-tight">Run eval</h1>
          <p className="text-sm text-muted-foreground">
            Pick a model and press Run eval. It runs all four PRISMBench evaluations (Basic, Spatial, Memory, Adaptive). Every model gets the same system prompt and instructions, and one
            photo at the start of each evaluation. After each evaluation the run pauses so you can reset the cups, then Resume eval continues.
          </p>
        </div>
        <div className="flex gap-2">
          {prompt.data && (
            <SystemPromptDialog
              text={prompt.data.text}
              version={prompt.data.version}
              trigger={
                <Button variant="outline" size="sm">
                  <FileText /> System prompt <span className="font-mono text-xs text-muted-foreground">{prompt.data.version}</span>
                </Button>
              }
            />
          )}
          <Button variant="outline" size="sm" asChild>
            <Link to="/leaderboard">
              <Trophy /> Leaderboard
            </Link>
          </Button>
        </div>
      </div>

      <section className="space-y-4">
        <h2 className="text-lg font-medium tracking-tight">Model</h2>
        <ModelPicker models={models.data} selected={model} onSelect={(k) => {
          if (live || start.isPending) return
          setModel(k)
          setSuiteId(null)
          setParams({})
        }} />
      </section>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_380px]">
        <CameraFeed mode={health.data?.camera.mode} />
        <ControlCard
          suite={current}
          live={live}
          pausedTask={paused ? nextTask : undefined}
          firstTask={catalog.data?.tasks[0]}
          modelLabel={selected?.label}
          canStart={!!model && !live && !!selected?.ready}
          auto={catalog.data?.auto_environment ?? false}
          onStart={() => start.mutate()}
          onResume={() => resume.mutate()}
          onStop={() => stop.mutate()}
          starting={start.isPending}
          resuming={resume.isPending}
          stopping={stop.isPending || !!current?.runs.some((r) => r.abort_requested)}
        />
      </div>

      {((displayedSuiteId && suite.isPending) || (!suiteId && !linkedRun && latest.isPending)) && <Skeleton className="h-64 rounded-xl" />}
      {(suite.isError || (!suiteId && !linkedRun && latest.isError)) && (
        <p className="text-sm text-destructive">{suite.error?.message ?? latest.error?.message}</p>
      )}
      {model && !linkedRun && !suiteId && latest.isSuccess && !latest.data && (
        <p className="text-sm text-muted-foreground">No evaluations recorded for {selected?.label ?? model} yet.</p>
      )}
      {current && <SuiteResults suite={current} metrics={catalog.data?.metrics ?? []} onRetried={(s) => setSuiteId(s.suite_id)} />}
    </div>
  )
}

interface ControlCardProps {
  suite: Suite | undefined
  live: boolean
  pausedTask: TaskInfo | undefined
  firstTask: TaskInfo | undefined
  modelLabel: string | undefined
  canStart: boolean
  auto: boolean
  onStart: () => void
  onResume: () => void
  onStop: () => void
  starting: boolean
  resuming: boolean
  stopping: boolean
}

function ControlCard({ suite, live, pausedTask, firstTask, modelLabel, canStart, auto, onStart, onResume, onStop, starting, resuming, stopping }: ControlCardProps) {
  const running = suite?.runs.find((r) => !["queued", "awaiting_setup", "completed", "failed", "aborted"].includes(r.status))
  const setupTask = pausedTask ?? (!live ? firstTask : undefined)
  return (
    <Card>
      <CardHeader>
        <CardTitle>{pausedTask ? "Paused: reset the cups" : running ? `Running: ${running.task_name}` : "Run eval"}</CardTitle>
        <CardDescription>
          {pausedTask
            ? `Set the cups as shown for ${pausedTask.name}, then press Resume eval.`
            : running
              ? `Instruction ${running.current_prompt ?? "…"} of ${running.prompts_total}. Grades fill in below.`
              : `Set the cups as shown for ${firstTask?.name ?? "the first evaluation"}, then press Run eval.${auto ? " (Simulator: cups are reset automatically.)" : ""}`}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {setupTask && (
          <div className="flex flex-col items-center gap-2">
            <CupGrid value={toGrid(setupTask.initial_state)} size="sm" cupLabels={CUP_NUMBER_LABELS} />
            <span className="text-xs text-muted-foreground">Starting cups · {setupTask.name}</span>
          </div>
        )}
        {pausedTask ? (
          <Button className="w-full" size="lg" disabled={resuming} onClick={onResume}>
            {resuming ? <Loader2 className="animate-spin" /> : <Play />} Resume eval
          </Button>
        ) : (
          <Button className="w-full" size="lg" disabled={!canStart || starting} onClick={onStart}>
            {starting || running ? <Loader2 className="animate-spin" /> : <Play />}
            {running ? "Running…" : modelLabel ? `Run eval with ${modelLabel}` : "Choose a model"}
          </Button>
        )}
        {live && (
          <Button variant="outline" className="w-full" disabled={stopping} onClick={onStop}>
            <Square /> {stopping ? "Stopping…" : "Stop eval"}
          </Button>
        )}
      </CardContent>
    </Card>
  )
}

function SuiteResults({ suite, metrics, onRetried }: { suite: Suite; metrics: Parameters<typeof EvalSection>[0]["metrics"]; onRetried: (s: Suite) => void }) {
  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-4 rounded-xl border bg-card px-5 py-4">
        <div>
          <div className="text-xs text-muted-foreground">
            {suite.vlm_vendor} · {routeLabel(suite.vlm_route)} · <span className="font-mono">{suite.vlm_model_id}</span>
          </div>
          <div className="text-lg font-medium tracking-tight">{suite.vlm_label}</div>
        </div>
        <div className="text-right">
          <div className="text-xs text-muted-foreground">Benchmark score</div>
          {suite.total !== null ? (
            <div className="tabular-nums">
              <span className="text-4xl font-semibold tracking-tight">{fmtScore(suite.total)}</span>
              <span className="text-muted-foreground"> / 100</span>
            </div>
          ) : (
            <div className="text-sm">
              <span className="font-mono text-2xl tabular-nums">{fmtScore(suite.partial_total ?? 0)}</span>
              <span className="text-muted-foreground"> so far · {suite.evaluations_completed}/4 evaluations complete</span>
            </div>
          )}
        </div>
      </div>
      {suite.runs.map((run) => (
        <EvalSection key={run.id} run={run} metrics={metrics} suiteId={suite.suite_id} onRetried={onRetried} />
      ))}
    </section>
  )
}

function BackendDown({ message }: { message: string }) {
  return (
    <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed py-20 text-center">
      <ServerCrash className="size-6 text-muted-foreground" />
      <div className="font-medium">Can't reach the backend</div>
      <p className="max-w-md text-sm text-muted-foreground">
        Start it with <code className="font-mono">make dev</code> (or <code className="font-mono">make sim</code> without hardware). {message}
      </p>
    </div>
  )
}
