import { Badge } from "@/components/ui/badge"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { fmtScore, RUN_STATUS, type LeaderboardTask, type MetricInfo, type MetricKey, type RunStatus, type Verified } from "@/lib/evals"
import { cn } from "@/lib/utils"

export function RunStatusBadge({ status, className }: { status: RunStatus; className?: string }) {
  const s = RUN_STATUS[status]
  return (
    <Badge variant="outline" className={cn("gap-1.5 font-normal", s.tone, className)}>
      {s.live && (
        <span className="relative flex size-1.5">
          <span className="absolute inline-flex size-full animate-ping rounded-full bg-current opacity-60" />
          <span className="relative inline-flex size-1.5 rounded-full bg-current" />
        </span>
      )}
      {s.label}
    </Badge>
  )
}

const VERIFIED: Record<Verified["status"], { label: string; tone: string; hint: string }> = {
  verified: { label: "Verified", tone: "text-success border-success/40", hint: "Independent cup observations agree with the symbolic replay." },
  discrepancy: { label: "Discrepancy", tone: "text-warning border-warning/40", hint: "Observed cups disagree with the symbolic replay. Not reported as verified; review it." },
  unavailable: { label: "Unverified", tone: "text-neutral-400 border-neutral-700", hint: "No complete independent observations yet." },
}

export function VerifiedBadge({ status, source, reason }: { status: Verified["status"] | null; source?: string | null; reason?: string | null }) {
  if (!status) return null
  const v = VERIFIED[status]
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Badge variant="outline" className={cn("font-normal", v.tone)}>
          {v.label}
          {status === "verified" && source ? ` · ${source}` : ""}
        </Badge>
      </TooltipTrigger>
      <TooltipContent className="max-w-xs">{reason ?? v.hint}</TooltipContent>
    </Tooltip>
  )
}

/** The four metrics plus the total, as a row of tiles. */
export function ScoreTiles({ scores, total, metrics, className }: { scores: Record<MetricKey, number> | null; total: number | null; metrics: MetricInfo[]; className?: string }) {
  return (
    <div className={cn("grid gap-3 sm:grid-cols-3 lg:grid-cols-5", className)}>
      {metrics.map((m) => (
        <ScoreTile key={m.key} label={m.label} value={scores?.[m.key] ?? null} max={m.max} />
      ))}
      <ScoreTile label="Evaluation score" value={total} max={25} emphasis />
    </div>
  )
}

function ScoreTile({ label, value, max, emphasis }: { label: string; value: number | null; max: number; emphasis?: boolean }) {
  const pct = value === null ? 0 : Math.max(0, Math.min(1, value / max))
  return (
    <div className={cn("rounded-xl border bg-card p-4", emphasis && "border-neutral-600")}>
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="mt-1 flex items-baseline gap-1 tabular-nums">
        <span className={cn("font-semibold tracking-tight", emphasis ? "text-3xl" : "text-2xl", value === null && "text-neutral-600")}>{fmtScore(value)}</span>
        <span className="text-sm text-muted-foreground">/ {max}</span>
      </div>
      <div className="mt-2 h-1 overflow-hidden rounded-full bg-neutral-900">
        <div className={cn("h-full rounded-full", emphasis ? "bg-foreground" : "bg-neutral-400")} style={{ width: `${pct * 100}%` }} />
      </div>
    </div>
  )
}

/** One leaderboard cell: a score, or a clear marker for anything that isn't a completed evaluation. */
export function TaskCell({ cell }: { cell: LeaderboardTask }) {
  if (cell.status === "complete" && cell.score !== null) {
    return (
      <span className="font-mono tabular-nums">
        {fmtScore(cell.score)}
        {cell.trials > 1 && <span className="ml-1 text-xs text-muted-foreground">×{cell.trials}</span>}
      </span>
    )
  }
  const label = { unverified: "unverified", incomplete: "incomplete", not_run: "not run", complete: "—" }[cell.status]
  const hint =
    cell.status === "incomplete"
      ? `${cell.attempts} attempt${cell.attempts === 1 ? "" : "s"}, none completed (latest: ${cell.latest_status})`
      : cell.status === "unverified"
        ? "Completed, but no verified grade (needs independent observations that agree with the replay)"
        : "No run of this evaluation yet"
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span className={cn("rounded-full border border-dashed px-2 py-0.5 text-xs", cell.status === "incomplete" ? "border-warning/50 text-warning" : "border-neutral-700 text-muted-foreground")}>
          {label}
        </span>
      </TooltipTrigger>
      <TooltipContent>{hint}</TooltipContent>
    </Tooltip>
  )
}

export function Check({ ok, children }: { ok: boolean | null | undefined; children: React.ReactNode }) {
  return (
    <span className={cn("inline-flex items-center gap-1 text-xs", ok === true ? "text-success" : ok === false ? "text-destructive" : "text-muted-foreground")}>
      <span className={cn("size-1.5 rounded-full", ok === true ? "bg-success" : ok === false ? "bg-destructive" : "bg-neutral-600")} />
      {children}
    </span>
  )
}
