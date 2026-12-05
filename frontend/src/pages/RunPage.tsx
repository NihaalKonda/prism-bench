import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Flag, Loader2, Play, ServerCrash } from "lucide-react"
import { useState } from "react"
import { useNavigate } from "react-router"
import { toast } from "sonner"

import { CameraFeed } from "@/components/CameraFeed"
import { GroundTruthPanel } from "@/components/GroundTruthPanel"
import { ModelPicker } from "@/components/ModelPicker"
import { PromptComposer } from "@/components/PromptComposer"
import { SessionCard } from "@/components/session/SessionCard"
import { SessionList } from "@/components/session/SessionList"
import { SystemPromptDialog } from "@/components/SystemPromptDialog"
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
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Skeleton } from "@/components/ui/skeleton"
import { useSessionStream } from "@/hooks/useSessionStream"
import { api } from "@/lib/api"
import { hasAnyCup } from "@/lib/cups"
import { formatTime, routeLabel } from "@/lib/format"
import { isTerminal, type BenchmarkDetail, type CupState, type Session } from "@/lib/types"

export function RunPage() {
  const active = useQuery({
    queryKey: ["benchmarks", "active"],
    queryFn: api.activeBenchmark,
    // Keep the session list and the Run button in step while a session runs,
    // even when the operator is looking at an older session (no SSE open for the running one).
    refetchInterval: (query) => (query.state.data?.sessions.some((s) => !isTerminal(s.status)) ? 2000 : false),
  })
  if (active.isPending) return <Skeleton className="h-[480px] rounded-xl" />
  if (active.isError) return <BackendDown message={active.error.message} />
  return active.data ? <ActiveBenchmark key={active.data.id} bench={active.data} /> : <StartBenchmark />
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

function StartBenchmark() {
  const queryClient = useQueryClient()
  const models = useQuery({ queryKey: ["models"], queryFn: api.models })
  const [selected, setSelected] = useState<string | null>(null)
  const [name, setName] = useState("")
  const selectedModel = models.data?.find((m) => m.key === selected)

  const start = useMutation({
    mutationFn: () => api.startBenchmark({ vlm_key: selected!, name: name.trim() || null }),
    onSuccess: (bench) => {
      queryClient.setQueryData(["benchmarks", "active"], bench)
      queryClient.invalidateQueries({ queryKey: ["health"] })
      toast.success(`Benchmark started for ${bench.vlm_label}`)
    },
    onError: (e: Error) => toast.error(e.message),
  })

  return (
    <div className="space-y-10">
      <section className="bg-grid relative overflow-hidden rounded-2xl border px-8 py-12">
        <div className="pointer-events-none absolute inset-0 bg-gradient-to-b from-transparent via-black/40 to-black" />
        <div className="relative max-w-2xl space-y-3">
          <p className="font-mono text-xs tracking-widest text-muted-foreground uppercase">Robotics × VLM judgement</p>
          <h1 className="text-4xl font-semibold tracking-tight">Can a VLM mix colors with a robot arm?</h1>
          <p className="text-muted-foreground">
            The VLM sees one overhead photo of four clear cups and your instruction, then plans the pours. The SO101 carries them out. Every session is recorded from
            prompt to final photo and scored when you end the benchmark.
          </p>
        </div>
      </section>

      <section className="space-y-4">
        <div className="flex items-end justify-between">
          <h2 className="text-lg font-medium tracking-tight">Choose a model</h2>
          <span className="text-xs text-muted-foreground">One model per benchmark</span>
        </div>
        <ModelPicker models={models.data} selected={selected} onSelect={setSelected} />
        {models.isError && <p className="text-sm text-destructive">{models.error.message}</p>}
      </section>

      <section className="flex flex-col gap-4 rounded-xl border bg-card p-5 sm:flex-row sm:items-end">
        <div className="flex-1 space-y-1.5">
          <Label htmlFor="bench-name">
            Benchmark name <span className="font-normal text-muted-foreground">(optional)</span>
          </Label>
          <Input id="bench-name" value={name} onChange={(e) => setName(e.target.value)} placeholder={selectedModel ? `${selectedModel.label} · lab lighting` : "e.g. Fable · lab lighting"} />
        </div>
        <Button size="lg" disabled={!selected || start.isPending} onClick={() => start.mutate()}>
          {start.isPending ? <Loader2 className="animate-spin" /> : <Play />}
          {selectedModel ? `Start benchmark with ${selectedModel.label}` : "Start benchmark"}
        </Button>
      </section>
    </div>
  )
}

function ActiveBenchmark({ bench }: { bench: BenchmarkDetail }) {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const health = useQuery({ queryKey: ["health"], queryFn: api.health, refetchInterval: 5000 })
  const sessions = bench.sessions

  const [viewId, setViewId] = useState<string | null>(sessions.at(-1)?.id ?? null)
  const [created, setCreated] = useState<Session | null>(null)
  const viewed = sessions.find((s) => s.id === viewId) ?? (created?.id === viewId ? created : null)
  const [live, setLive] = useSessionStream(viewId, viewed)

  const [prompt, setPrompt] = useState("")
  const [groundTruth, setGroundTruth] = useState<CupState>({})
  const [repeatOf, setRepeatOf] = useState<Session | null>(null)

  const running = sessions.some((s) => !isTerminal(s.status)) || (!!live && !isTerminal(live.status))
  const unlabeled = sessions.filter((s) => isTerminal(s.status) && s.gt_success === null).length

  const run = useMutation({
    mutationFn: () =>
      api.createSession(bench.id, {
        prompt: prompt.trim(),
        repeat_of: repeatOf?.id ?? null,
        gt_initial_state: hasAnyCup(groundTruth) ? groundTruth : null,
      }),
    onSuccess: (s) => {
      setCreated(s)
      setViewId(s.id)
      setRepeatOf(null)
      queryClient.invalidateQueries({ queryKey: ["benchmarks", "active"] })
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const end = useMutation({
    mutationFn: () => api.endBenchmark(bench.id),
    onSuccess: (b) => {
      queryClient.setQueryData(["benchmarks", "active"], null)
      queryClient.invalidateQueries({ queryKey: ["benchmarks"] })
      toast.success("Benchmark ended", {
        description: b.eval_result?.status === "not_connected" ? "All sessions saved. The evaluator isn't connected yet." : undefined,
      })
      navigate(`/history/${b.id}`)
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const repeat = (s: Session) => {
    setPrompt(s.prompt)
    setGroundTruth(s.gt_initial_state ?? {})
    setRepeatOf(s)
    window.scrollTo({ top: 0, behavior: "smooth" })
    toast("Prompt loaded", { description: "Reset the cups to the same starting state, then press Run." })
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border bg-card px-5 py-4">
        <div className="flex items-center gap-4">
          <span className="relative flex size-2.5">
            <span className="absolute inline-flex size-full animate-ping rounded-full bg-info opacity-60" />
            <span className="relative inline-flex size-2.5 rounded-full bg-info" />
          </span>
          <div>
            <div className="flex flex-wrap items-baseline gap-x-2">
              <span className="text-lg font-medium tracking-tight">{bench.vlm_label}</span>
              <span className="text-xs text-muted-foreground">
                {bench.vlm_vendor} · {routeLabel(bench.vlm_route)}
              </span>
            </div>
            <div className="font-mono text-xs text-muted-foreground">
              {bench.name ? `${bench.name} · ` : ""}
              {bench.vlm_model_id} · started {formatTime(bench.started_at)}
            </div>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-5">
          <BarStat label="Sessions" value={String(bench.stats.sessions)} />
          <BarStat label="Pass" value={`${bench.stats.passed}/${bench.stats.labeled}`} />
          <SystemPromptDialog text={bench.system_prompt} version={bench.system_prompt_version} />
          <AlertDialog>
            <AlertDialogTrigger asChild>
              <Button variant="outline" disabled={running || end.isPending}>
                {end.isPending ? <Loader2 className="animate-spin" /> : <Flag />} End benchmark
              </Button>
            </AlertDialogTrigger>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>End this benchmark?</AlertDialogTitle>
                <AlertDialogDescription>
                  All {sessions.length} session{sessions.length === 1 ? "" : "s"} go to the evaluator and the benchmark moves to History. You can't add sessions to it afterwards.
                </AlertDialogDescription>
              </AlertDialogHeader>
              {unlabeled > 0 && (
                <p className="text-sm text-warning">
                  {unlabeled} session{unlabeled === 1 ? " has" : "s have"} no pass/fail verdict yet. You can still label them from History later.
                </p>
              )}
              <AlertDialogFooter>
                <AlertDialogCancel>Keep going</AlertDialogCancel>
                <AlertDialogAction onClick={() => end.mutate()}>End and evaluate</AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_400px]">
        <div className="min-w-0 space-y-6">
          <CameraFeed mode={health.data?.camera.mode} />
          {live ? (
            <SessionCard session={live} live onSessionChange={setLive} onRepeat={repeat} />
          ) : (
            <div className="rounded-xl border border-dashed px-6 py-12 text-center text-sm text-muted-foreground">
              Set up the cups, label them on the right, and run your first prompt.
            </div>
          )}
        </div>
        <div className="space-y-6">
          <PromptComposer
            value={prompt}
            onChange={setPrompt}
            onSubmit={() => run.mutate()}
            disabled={running}
            pending={run.isPending}
            repeatOf={repeatOf}
            onClearRepeat={() => setRepeatOf(null)}
          />
          <GroundTruthPanel value={groundTruth} onChange={setGroundTruth} sim={!!health.data?.sim} disabled={running} />
          <Card>
            <CardHeader>
              <CardTitle>Sessions</CardTitle>
              <CardDescription>
                {bench.stats.completed} completed · {bench.stats.failed} failed · {unlabeled} awaiting verdict
              </CardDescription>
            </CardHeader>
            <CardContent>
              <SessionList sessions={sessions} selectedId={viewId} onSelect={setViewId} />
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  )
}

function BarStat({ label, value }: { label: string; value: string }) {
  return (
    <div className="text-right">
      <div className="text-[11px] text-muted-foreground">{label}</div>
      <div className="font-mono text-sm tabular-nums">{value}</div>
    </div>
  )
}
