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
import { fmtScore, type Leaderboard, type LeaderboardRow } from "@/lib/evals"
import { formatMs } from "@/lib/format"
import { cn } from "@/lib/utils"

export function LeaderboardPage() {
  const [mode, setMode] = useState<"symbolic" | "verified">("symbolic")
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
        <div className="flex rounded-lg border p-0.5 text-sm">
          {(["symbolic", "verified"] as const).map((m) => (
            <button
              key={m}
              type="button"
              onClick={() => setMode(m)}
              className={cn("rounded-md px-3 py-1 capitalize transition-colors", mode === m ? "bg-accent text-foreground" : "text-muted-foreground hover:text-foreground")}
            >
              {m}
            </button>
          ))}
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
                <Trophy className="size-4 text-muted-foreground" /> PrismBench · {mode}
              </CardTitle>
              <CardDescription>
                {mode === "symbolic"
                  ? "Scores replay confirmed robot actions through the deterministic grader. They are not, on their own, evidence of physical success."
                  : "Only runs whose independent cup observations (human labels or the simulator) agree with the replay. Others show as unverified."}{" "}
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
                          <TableCell className="text-right font-mono text-muted-foreground">{formatMs(r.supplementary.avg_vlm_latency_ms)}</TableCell>
                          <TableCell className="text-right font-mono text-muted-foreground">{formatMs(r.supplementary.avg_evaluation_ms)}</TableCell>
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
