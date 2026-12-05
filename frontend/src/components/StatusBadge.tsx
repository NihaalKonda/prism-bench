import { Badge } from "@/components/ui/badge"
import type { BenchmarkStatus, Session, SessionStatus } from "@/lib/types"
import { cn } from "@/lib/utils"

const SESSION: Record<SessionStatus, { label: string; tone: string; live?: boolean }> = {
  queued: { label: "Queued", tone: "text-neutral-400 border-neutral-700" },
  capturing_initial: { label: "Photographing", tone: "text-info border-info/40", live: true },
  querying_vlm: { label: "VLM thinking", tone: "text-info border-info/40", live: true },
  executing: { label: "Pouring", tone: "text-warning border-warning/40", live: true },
  capturing_final: { label: "Final photo", tone: "text-info border-info/40", live: true },
  completed: { label: "Completed", tone: "text-success border-success/40" },
  failed: { label: "Failed", tone: "text-destructive border-destructive/50" },
  aborted: { label: "Aborted", tone: "text-neutral-400 border-neutral-700" },
}

const SKIP: Record<string, { label: string; tone: string }> = {
  parse_error: { label: "Unparseable reply", tone: "text-destructive border-destructive/50" },
  invalid_command: { label: "Invalid command", tone: "text-destructive border-destructive/50" },
  infeasible: { label: "Said infeasible", tone: "text-warning border-warning/40" },
  no_commands: { label: "No commands", tone: "text-neutral-400 border-neutral-700" },
}

export function SessionStatusBadge({ status, className }: { status: SessionStatus; className?: string }) {
  const s = SESSION[status]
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

export function OutcomeBadges({ session }: { session: Session }) {
  const skip = session.skip_reason && session.skip_reason !== "aborted" ? SKIP[session.skip_reason] : null
  return (
    <span className="flex flex-wrap items-center gap-1.5">
      <SessionStatusBadge status={session.status} />
      {skip && (
        <Badge variant="outline" className={cn("font-normal", skip.tone)}>
          {skip.label}
        </Badge>
      )}
    </span>
  )
}

export function VerdictBadge({ success }: { success: boolean | null }) {
  if (success === null) return <span className="text-xs text-muted-foreground">unlabeled</span>
  return (
    <Badge variant="outline" className={cn("font-normal", success ? "border-success/40 text-success" : "border-destructive/50 text-destructive")}>
      {success ? "Pass" : "Fail"}
    </Badge>
  )
}

const BENCH: Record<BenchmarkStatus, { label: string; tone: string }> = {
  active: { label: "Running", tone: "text-info border-info/40" },
  ended: { label: "Ended", tone: "text-neutral-300 border-neutral-700" },
  evaluated: { label: "Scored", tone: "text-success border-success/40" },
}

export function BenchmarkStatusBadge({ status }: { status: BenchmarkStatus }) {
  const s = BENCH[status]
  return (
    <Badge variant="outline" className={cn("font-normal", s.tone)}>
      {s.label}
    </Badge>
  )
}
