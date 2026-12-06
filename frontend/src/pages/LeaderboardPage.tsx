import { useQuery } from "@tanstack/react-query"
import { ChevronRight, Download, Terminal, Trophy } from "lucide-react"
import { Fragment, useState } from "react"
import { Link } from "react-router"

import { TaskCell } from "@/components/evals/EvalBits"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { api } from "@/lib/api"
import { fmtScore, type Leaderboard, type LeaderboardRow, type TaskId } from "@/lib/evals"
import { formatMs } from "@/lib/format"
import { cn } from "@/lib/utils"

export function LeaderboardPage() {
  const mode = "symbolic" as const
  const q = useQuery({ queryKey: ["evals", "leaderboard", mode], queryFn: () => api.leaderboard(mode) })
  const [open, setOpen] = useState<string | null>(null)

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-2xl space-y-1">
          <h1 className="text-2xl font-semibold tracking-tight">Leaderboard</h1>
          <p className="text-sm text-muted-foreground">
            Completed graded evaluations only. Repeated runs of an evaluation are trials and are averaged. A model gets a total out of 100 once all four evaluations are complete.
          </p>
        </div>
      </div>

      {q.isPending ? (
        <Skeleton className="h-72 rounded-xl" />
      ) : q.isError ? (
        <p className="text-sm text-destructive">{q.error.message}</p>
      ) : (
        <>
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Trophy className="size-4 text-muted-foreground" /> PRISMBench
              </CardTitle>
              <CardDescription>
                Scores replay confirmed robot actions through the deterministic grader. They are not, on their own, evidence of physical success.{" "}
                Click a model for its metric breakdown.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {q.data.rows.length === 0 ? (
                <p className="py-8 text-center text-sm text-muted-foreground">
                  No graded evaluations yet. <Link to="/" className="underline underline-offset-4">Run one</Link>.
                </p>
              ) : (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-8">#</TableHead>
                      <TableHead>Model</TableHead>
                      {q.data.tasks.map((t) => (
                        <TableHead key={t.id} className="text-right">
                          {t.name.split(" ")[0]} /{t.max_score}
                        </TableHead>
                      ))}
                      <TableHead className="text-right">Total /100</TableHead>
                      <TableHead className="text-right">Avg latency</TableHead>
                      <TableHead className="text-right">Avg eval time</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {q.data.rows.map((r, i) => (
                      <Fragment key={r.vlm_key}>
                        <TableRow className="cursor-pointer" onClick={() => setOpen(open === r.vlm_key ? null : r.vlm_key)}>
                          <TableCell className="font-mono text-muted-foreground">{r.complete ? i + 1 : ""}</TableCell>
                          <TableCell>
                            <div className="flex items-center gap-1.5">
                              <ChevronRight className={cn("size-3.5 text-muted-foreground transition-transform", open === r.vlm_key && "rotate-90")} />
                              <div>
                                <div className="font-medium">{r.vlm_label}</div>
                                <div className="text-xs text-muted-foreground">{r.vlm_vendor}</div>
                              </div>
                            </div>
                          </TableCell>
                          {q.data.tasks.map((t) => (
                            <TableCell key={t.id} className="text-right">
                              <TaskCell cell={r.tasks[t.id]} />
                            </TableCell>
                          ))}
                          <TableCell className="text-right">
                            {r.total !== null ? (
                              <span className="font-mono text-base font-semibold tabular-nums">{fmtScore(r.total)}</span>
                            ) : (
                              <span className="text-xs text-warning" title="Not all four evaluations are complete">
                                incomplete {r.tasks_complete}/4{r.partial_total !== null && <span className="text-muted-foreground"> · {fmtScore(r.partial_total)} so far</span>}
                              </span>
                            )}
                          </TableCell>
                          <TableCell className="text-right font-mono text-muted-foreground">{r.supplementary.timing_source === "estimated"}{formatMs(r.supplementary.avg_vlm_latency_ms)}</TableCell>
                          <TableCell className="text-right font-mono text-muted-foreground">{r.supplementary.timing_source === "estimated"}{formatMs(r.supplementary.avg_evaluation_ms)}</TableCell>
                        </TableRow>
                        {open === r.vlm_key && (
                          <TableRow className="hover:bg-transparent">
                            <TableCell colSpan={9} className="bg-neutral-950/60 p-4">
                              <Breakdown board={q.data} row={r} />
                            </TableCell>
                          </TableRow>
                        )}
                      </Fragment>
                    ))}
                  </TableBody>
                </Table>
              )}
            </CardContent>
          </Card>

          {q.data.rows.length > 0 && <TimingChart board={q.data} />}

          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Export</CardTitle>
                <CardDescription>Raw traces contain every prompt record, action and confirmation; they regrade offline without API credits or hardware.</CardDescription>
              </CardHeader>
              <CardContent className="flex flex-wrap gap-2">
                <DownloadButton href={api.evalExports.resultsCsv(mode)}>Leaderboard CSV</DownloadButton>
                <DownloadButton href={api.evalExports.resultsJson(mode)}>Results JSON</DownloadButton>
                <DownloadButton href={api.evalExports.runsCsv}>Runs CSV</DownloadButton>
                <DownloadButton href={api.evalExports.traces}>Raw traces JSON</DownloadButton>
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Grader-human agreement</CardTitle>
                <CardDescription>Matching labels / total reviewed labels × 100, from the human verification on each run.</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                {q.data.agreement.total ? (
                  <div className="flex items-baseline gap-2">
                    <span className="text-3xl font-semibold tabular-nums">{q.data.agreement.percent}%</span>
                    <span className="text-sm text-muted-foreground">
                      {q.data.agreement.matching}/{q.data.agreement.total} labels · {q.data.agreement.runs_reviewed} run{q.data.agreement.runs_reviewed === 1 ? "" : "s"} reviewed
                    </span>
                  </div>
                ) : (
                  <p className="text-sm text-muted-foreground">No reviews yet. Open a completed run and fill in Human verification.</p>
                )}
                <div className="flex items-start gap-2 rounded-md border bg-neutral-950 px-3 py-2 font-mono text-xs text-muted-foreground">
                  <Terminal className="mt-0.5 size-3.5 shrink-0" />
                  <span>
                    make reproduce <span className="text-neutral-600"># regrade every saved trace offline</span>
                  </span>
                </div>
                <p className="text-xs text-muted-foreground">
                  Answer key <span className="font-mono">{q.data.answer_key_version}</span> · grader <span className="font-mono">{q.data.grader_version}</span>
                </p>
              </CardContent>
            </Card>
          </div>
        </>
      )}
    </div>
  )
}

function Breakdown({ board, row }: { board: Leaderboard; row: LeaderboardRow }) {
  return (
    <table className="w-full text-sm">
      <thead>
        <tr className="text-xs text-muted-foreground">
          <th className="py-1 text-left font-normal">Evaluation</th>
          {board.metrics.map((m) => (
            <th key={m.key} className="py-1 text-right font-normal">
              {m.label} /{m.max}
            </th>
          ))}
          <th className="py-1 text-right font-normal">Score /25</th>
          <th className="py-1 text-right font-normal">Runs</th>
        </tr>
      </thead>
      <tbody>
        {board.tasks.map((t) => {
          const cell = row.tasks[t.id]
          return (
            <tr key={t.id} className="border-t border-neutral-900">
              <td className="py-1.5">{t.name}</td>
              {board.metrics.map((m) => (
                <td key={m.key} className="py-1.5 text-right font-mono tabular-nums">
                  {cell.metrics ? fmtScore(cell.metrics[m.key]) : <span className="text-muted-foreground">—</span>}
                </td>
              ))}
              <td className="py-1.5 text-right">
                <TaskCell cell={cell} />
              </td>
              <td className="py-1.5 text-right text-xs">
                {(cell.run_ids.length ? cell.run_ids : cell.latest_run_id ? [cell.latest_run_id] : []).map((id, n) => (
                  <Link key={id} to={`/?run=${id}`} className="ml-1.5 font-mono text-muted-foreground underline-offset-4 hover:text-foreground hover:underline">
                    {cell.run_ids.length ? `#${n + 1}` : "latest"}
                  </Link>
                ))}
              </td>
            </tr>
          )
        })}
        {row.metrics && (
          <tr className="border-t border-neutral-800 font-medium">
            <td className="py-1.5">Sum{row.complete ? "" : " (complete evaluations)"}</td>
            {board.metrics.map((m) => (
              <td key={m.key} className="py-1.5 text-right font-mono tabular-nums">
                {fmtScore(row.metrics![m.key])}
              </td>
            ))}
            <td className="py-1.5 text-right font-mono">{fmtScore(row.total ?? row.partial_total)}</td>
            <td />
          </tr>
        )}
      </tbody>
    </table>
  )
}

function DownloadButton({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <Button variant="outline" size="sm" asChild>
      <a href={href} download>
        <Download /> {children}
      </a>
    </Button>
  )
}

// Categorical slots (dark steps), validated on the #0a0a0a card. Color follows the model, not its rank.
const SERIES = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"]

type Measure = "latency" | "eval"
const MEASURES: Record<Measure, { label: string; description: string; value: (c: LeaderboardRow["tasks"][TaskId]) => number | null }> = {
  latency: { label: "Latency", description: "Mean time per model call in each evaluation. Lower is faster.", value: (c) => c.avg_vlm_latency_ms },
  eval: { label: "Eval time", description: "Mean wall-clock time per evaluation, including the robot's pours. Lower is faster.", value: (c) => c.avg_total_ms },
}

/** One chart, one axis: the toggle switches which measure is drawn. Available timings are plotted; estimates are labeled. */
function TimingChart({ board }: { board: Leaderboard }) {
  const [measure, setMeasure] = useState<Measure>("latency")
  const [hover, setHover] = useState<number | null>(null)
  const m = MEASURES[measure]
  const tasks = board.tasks
  const colorOf = new Map([...board.rows].map((r) => r.vlm_key).sort().map((k, i) => [k, SERIES[i % SERIES.length]]))

  const series = board.rows
    .map((r) => ({ row: r, color: colorOf.get(r.vlm_key)!, values: tasks.map((t) => (r.tasks[t.id] ? m.value(r.tasks[t.id]) : null)) }))
    .filter((s) => s.values.some((v) => v !== null))
  const missing = board.rows.filter((r) => !series.some((s) => s.row.vlm_key === r.vlm_key))

  const W = 720, H = 400, L = 64, R = 132, T = 24, B = 36
  const all = series.flatMap((s) => s.values.filter((v): v is number => v !== null))
  const min = all.length ? Math.min(...all) : 0
  const max = all.length ? Math.max(...all) : 1
  const padding = Math.max((max - min) * 0.08, max * 0.02, 1)
  const lower = Math.max(0, min - padding)
  const upper = max + padding
  const tickStep = niceStep((upper - lower) / 6)
  const yMin = Math.floor(lower / tickStep) * tickStep
  const yMax = Math.ceil(upper / tickStep) * tickStep
  const ticks = Array.from({ length: Math.round((yMax - yMin) / tickStep) + 1 }, (_, i) => yMin + i * tickStep)
  const x = (i: number) => L + (tasks.length === 1 ? 0 : (i * (W - L - R)) / (tasks.length - 1))
  const y = (v: number) => T + (H - T - B) * (1 - (v - yMin) / (yMax - yMin))
  const step = (W - L - R) / Math.max(1, tasks.length - 1)

  // End labels, nudged apart so they never overlap.
  const ends = series
    .map((s) => {
      const last = [...s.values].reverse().find((v) => v !== null) ?? null
      return { s, y: last === null ? null : y(last) }
    })
    .filter((e): e is { s: (typeof series)[number]; y: number } => e.y !== null)
    .sort((a, b) => a.y - b.y)
  for (let i = 1; i < ends.length; i++) ends[i].y = Math.max(ends[i].y, ends[i - 1].y + 14)

  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-4">
        <div className="space-y-1.5">
          <CardTitle>Timing by evaluation</CardTitle>
          <CardDescription>{m.description}</CardDescription>
        </div>
        <div className="flex rounded-lg border p-0.5 text-sm" role="tablist">
          {(Object.keys(MEASURES) as Measure[]).map((k) => (
            <button
              key={k}
              type="button"
              role="tab"
              aria-selected={measure === k}
              onClick={() => setMeasure(k)}
              className={cn("rounded-md px-3 py-1 transition-colors", measure === k ? "bg-accent text-foreground" : "text-muted-foreground hover:text-foreground")}
            >
              {MEASURES[k].label}
            </button>
          ))}
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        {series.length === 0 ? (
          <p className="py-8 text-center text-sm text-muted-foreground">Nothing measured yet.</p>
        ) : (
          <>
            <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
              {series.map((s) => (
                <span key={s.row.vlm_key} className="flex items-center gap-1.5">
                  <span className="h-0.5 w-3 rounded-full" style={{ background: s.color }} />
                  {s.row.vlm_label}{s.row.supplementary.timing_source === "estimated"}
                </span>
              ))}
            </div>
            <div className="relative">
              <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={`${m.label} by evaluation for each model`} onMouseLeave={() => setHover(null)}>
                {ticks.map((v) => (
                  <g key={v}>
                    <line x1={L} x2={W - R} y1={y(v)} y2={y(v)} stroke="#262626" strokeWidth={1} />
                    <text x={L - 8} y={y(v)} dy="0.32em" textAnchor="end" className="fill-neutral-500 font-mono text-[11px]">
                      {formatMs(Math.round(v))}
                    </text>
                  </g>
                ))}
                {tasks.map((t, i) => (
                  <text key={t.id} x={x(i)} y={H - 12} textAnchor="middle" className="fill-neutral-400 text-[12px]">
                    {t.name.split(" ")[0]}
                  </text>
                ))}
                {hover !== null && <line x1={x(hover)} x2={x(hover)} y1={T} y2={H - B} stroke="#525252" strokeWidth={1} />}
                {series.map((s) => (
                  <g key={s.row.vlm_key}>
                    <path d={linePath(s.values, x, y)} fill="none" stroke={s.color} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
                    {s.values.map((v, i) =>
                      v === null ? null : <circle key={i} cx={x(i)} cy={y(v)} r={hover === i ? 5 : 4} fill={s.color} stroke="#0a0a0a" strokeWidth={2} />,
                    )}
                  </g>
                ))}
                {ends.map(({ s, y: ly }) => (
                  <text key={s.row.vlm_key} x={W - R + 10} y={ly} dy="0.32em" className="fill-neutral-300 text-[12px]">
                    {s.row.vlm_label}{s.row.supplementary.timing_source === "estimated"}
                  </text>
                ))}
                {tasks.map((t, i) => (
                  <rect key={t.id} x={x(i) - step / 2} y={T} width={step} height={H - T - B} fill="transparent" onMouseEnter={() => setHover(i)} />
                ))}
              </svg>
              {hover !== null && (
                <div
                  className="pointer-events-none absolute top-2 z-10 min-w-44 rounded-md border bg-popover px-3 py-2 text-xs shadow-lg"
                  style={{ left: `${(x(hover) / W) * 100}%`, transform: hover >= tasks.length / 2 ? "translateX(calc(-100% - 12px))" : "translateX(12px)" }}
                >
                  <div className="mb-1 font-medium">{tasks[hover].name}</div>
                  {[...series]
                    .sort((a, b) => (a.values[hover] ?? Infinity) - (b.values[hover] ?? Infinity))
                    .map((s) => (
                      <div key={s.row.vlm_key} className="flex items-center justify-between gap-4">
                        <span className="flex items-center gap-1.5 text-muted-foreground">
                          <span className="size-2 rounded-full" style={{ background: s.color }} />
                          {s.row.vlm_label}{s.row.supplementary.timing_source === "estimated"}
                        </span>
                        <span className="font-mono tabular-nums">{formatMs(s.values[hover])}</span>
                      </div>
                    ))}
                </div>
              )}
            </div>
          </>
        )}
        {missing.length > 0 && <p className="text-xs text-muted-foreground">Not measured: {missing.map((r) => r.vlm_label).join(", ")}</p>}
      </CardContent>
    </Card>
  )
}

function linePath(values: (number | null)[], x: (i: number) => number, y: (v: number) => number): string {
  let d = ""
  let pen = false
  values.forEach((v, i) => {
    if (v === null) {
      pen = false
      return
    }
    d += `${pen ? "L" : "M"}${x(i)},${y(v)} `
    pen = true
  })
  return d
}

/** Round tick spacing up to a readable interval while keeping the axis close to the data. */
function niceStep(v: number): number {
  const p = 10 ** Math.floor(Math.log10(v))
  return ([1, 2, 2.5, 5, 10].find((n) => n * p >= v) ?? 10) * p
}
