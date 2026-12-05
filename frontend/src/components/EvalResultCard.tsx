import { ChevronRight, PlugZap } from "lucide-react"
import { useState } from "react"

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { formatDate } from "@/lib/format"
import type { EvalResult } from "@/lib/types"
import { cn } from "@/lib/utils"

function formatMetric(key: string, value: unknown): string {
  if (value === null || value === undefined) return "—"
  if (typeof value === "number") {
    if (key.endsWith("_rate")) return `${Math.round(value * 100)}%`
    if (key.endsWith("_ms")) return `${(value / 1000).toFixed(1)} s`
    return Number.isInteger(value) ? String(value) : value.toFixed(2)
  }
  return typeof value === "object" ? JSON.stringify(value) : String(value)
}

const ACRONYMS: Record<string, string> = { vlm: "VLM", ok: "OK", id: "ID", gt: "GT" }

/** "avg_vlm_latency_ms" -> "Avg VLM latency" (the unit moves into the value, see formatMetric). */
function metricLabel(key: string): string {
  const words = key.replace(/_ms$/, "").split("_").map((w) => ACRONYMS[w] ?? w)
  const text = words.join(" ")
  return text.charAt(0).toUpperCase() + text.slice(1)
}

export function EvalResultCard({ result }: { result: EvalResult | null }) {
  const [showJson, setShowJson] = useState(false)
  if (!result) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Eval</CardTitle>
          <CardDescription>Runs when the benchmark ends.</CardDescription>
        </CardHeader>
      </Card>
    )
  }
  const metrics = Object.entries(result.metrics)
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          Eval
          <span className="font-mono text-xs font-normal text-muted-foreground">{result.evaluator}</span>
        </CardTitle>
        <CardDescription>Evaluated {formatDate(result.evaluated_at)}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-5">
        {result.status === "not_connected" && (
          <div className="flex items-start gap-3 rounded-lg border border-dashed border-neutral-700 p-4 text-sm">
            <PlugZap className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
            <div>
              <div className="font-medium">Evaluator not connected yet</div>
              <div className="text-muted-foreground">
                Everything is saved. Plug the real eval into backend/app/eval and press Re-run eval to score this benchmark. The numbers below are plain stats, not a score.
              </div>
            </div>
          </div>
        )}
        {result.status === "error" && (
          <div className="rounded-lg border border-destructive/40 bg-destructive/10 p-4 text-sm text-destructive">
            Evaluator failed: {String(result.details.error ?? "unknown error")}
          </div>
        )}
        {result.status === "scored" && result.score !== null && (
          <div>
            <div className="text-xs text-muted-foreground">Score</div>
            <div className="text-4xl font-semibold tracking-tight">{result.score.toFixed(2)}</div>
          </div>
        )}
        {metrics.length > 0 && (
          <dl className="grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-3 lg:grid-cols-4">
            {metrics.map(([k, v]) => (
              <div key={k}>
                <dt className="text-xs text-muted-foreground">{metricLabel(k)}</dt>
                <dd className="font-mono text-sm">{formatMetric(k, v)}</dd>
              </div>
            ))}
          </dl>
        )}
        <div>
          <button type="button" onClick={() => setShowJson((s) => !s)} className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground">
            <ChevronRight className={cn("size-3.5 transition-transform", showJson && "rotate-90")} /> Raw result
          </button>
          {showJson && (
            <pre className="mt-2 max-h-96 overflow-auto rounded-md border bg-neutral-950 p-3 font-mono text-xs text-neutral-300">{JSON.stringify(result, null, 2)}</pre>
          )}
        </div>
      </CardContent>
    </Card>
  )
}
