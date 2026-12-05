import { useQuery } from "@tanstack/react-query"
import { Trophy } from "lucide-react"
import { useState } from "react"
import { useNavigate } from "react-router"

import { BenchmarkStatusBadge } from "@/components/StatusBadge"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { api } from "@/lib/api"
import { duration, formatDate, formatMs, formatPct } from "@/lib/format"
import { cn } from "@/lib/utils"

export function HistoryPage() {
  const q = useQuery({ queryKey: ["benchmarks", "list"], queryFn: api.benchmarks })
  const [filter, setFilter] = useState("all")
  const navigate = useNavigate()

  if (q.isPending) return <Skeleton className="h-96 rounded-xl" />
  if (q.isError) return <p className="text-sm text-destructive">{q.error.message}</p>

  const { benchmarks, leaderboard } = q.data
  const models = Array.from(new Map(benchmarks.map((b) => [b.vlm_key, b.vlm_label])).entries())
  const shown = filter === "all" ? benchmarks : benchmarks.filter((b) => b.vlm_key === filter)

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">History</h1>
        <p className="text-sm text-muted-foreground">Every benchmark, one VLM each. Open one to see its sessions, label verdicts, re-run the eval or export.</p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Trophy className="size-4 text-muted-foreground" /> Leaderboard
          </CardTitle>
          <CardDescription>Per model, across all of its benchmarks. The eval score appears once the real evaluator is connected.</CardDescription>
        </CardHeader>
        <CardContent>
          {leaderboard.length === 0 ? (
            <Empty>No benchmarks yet.</Empty>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-10">#</TableHead>
                  <TableHead>Model</TableHead>
                  <TableHead className="text-right">Benchmarks</TableHead>
                  <TableHead className="text-right">Sessions</TableHead>
                  <TableHead className="text-right">Operator pass rate</TableHead>
                  <TableHead className="text-right">Parseable replies</TableHead>
                  <TableHead className="text-right">Avg VLM latency</TableHead>
                  <TableHead className="text-right">Best eval score</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {leaderboard.map((row, i) => (
                  <TableRow key={row.vlm_key}>
                    <TableCell className="font-mono text-muted-foreground">{i + 1}</TableCell>
                    <TableCell>
                      <div className="font-medium">{row.vlm_label}</div>
                      <div className="text-xs text-muted-foreground">{row.vlm_vendor}</div>
                    </TableCell>
                    <TableCell className="text-right font-mono">{row.benchmarks}</TableCell>
                    <TableCell className="text-right font-mono">{row.sessions}</TableCell>
                    <TableCell className="text-right font-mono">
                      {formatPct(row.pass_rate)}
                      {row.labeled > 0 && <span className="ml-1 text-xs text-muted-foreground">({row.labeled})</span>}
                    </TableCell>
                    <TableCell className="text-right font-mono">{formatPct(row.parse_ok_rate)}</TableCell>
                    <TableCell className="text-right font-mono">{formatMs(row.avg_latency_ms)}</TableCell>
                    <TableCell className="text-right font-mono">{row.best_score?.toFixed(2) ?? "—"}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
          <CardTitle>Benchmarks</CardTitle>
          {models.length > 1 && (
            <div className="flex flex-wrap gap-1.5">
              {[["all", "All models"], ...models].map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setFilter(key)}
                  className={cn(
                    "rounded-full border px-2.5 py-1 text-xs transition-colors",
                    filter === key ? "border-neutral-500 bg-accent text-foreground" : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  {label}
                </button>
              ))}
            </div>
          )}
        </CardHeader>
        <CardContent>
          {shown.length === 0 ? (
            <Empty>Finished benchmarks show up here.</Empty>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Started</TableHead>
                  <TableHead>Model</TableHead>
                  <TableHead>Name</TableHead>
                  <TableHead className="text-right">Sessions</TableHead>
                  <TableHead className="text-right">Pass</TableHead>
                  <TableHead className="text-right">Parseable</TableHead>
                  <TableHead className="text-right">Duration</TableHead>
                  <TableHead className="text-right">Score</TableHead>
                  <TableHead className="text-right">Status</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {shown.map((b) => (
                  <TableRow key={b.id} className="cursor-pointer" onClick={() => navigate(`/history/${b.id}`)}>
                    <TableCell className="whitespace-nowrap text-muted-foreground">{formatDate(b.started_at)}</TableCell>
                    <TableCell className="font-medium">{b.vlm_label}</TableCell>
                    <TableCell className="max-w-48 truncate text-muted-foreground">{b.name ?? "—"}</TableCell>
                    <TableCell className="text-right font-mono">{b.stats.sessions}</TableCell>
                    <TableCell className="text-right font-mono">
                      {b.stats.labeled ? `${b.stats.passed}/${b.stats.labeled}` : "—"}
                    </TableCell>
                    <TableCell className="text-right font-mono">{formatPct(b.stats.parse_ok_rate)}</TableCell>
                    <TableCell className="text-right font-mono">{formatMs(duration(b.started_at, b.ended_at))}</TableCell>
                    <TableCell className="text-right font-mono">{b.score?.toFixed(2) ?? "—"}</TableCell>
                    <TableCell className="text-right">
                      <BenchmarkStatusBadge status={b.status} />
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  )
}

function Empty({ children }: { children: React.ReactNode }) {
  return <p className="py-8 text-center text-sm text-muted-foreground">{children}</p>
}
