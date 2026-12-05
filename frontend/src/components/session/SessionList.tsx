import { AlertTriangle, Check, CircleSlash, Loader2, X } from "lucide-react"
import type { CSSProperties } from "react"

import AnimatedList, { type AnimatedListEntry } from "@/components/reactbits/AnimatedList"
import { formatMs } from "@/lib/format"
import { isTerminal, type Session } from "@/lib/types"

// Neutral, Vercel-like overrides for AnimatedList's default (purple-tinted) dark theme.
const LIST_THEME = {
  "--al-tile": "linear-gradient(180deg, #141414 0%, #0e0e0e 100%)",
  "--al-tile-edge": "rgba(255, 255, 255, 0.06)",
  "--al-tile-highlight": "rgba(255, 255, 255, 0.04)",
  "--al-tile-shadow": "none",
  "--al-well": "rgba(255, 255, 255, 0.06)",
  "--al-ink": "#ededed",
  "--al-muted": "#8f8f8f",
  "--al-ring": "rgba(237, 237, 237, 0.35)",
  "--al-ring-fill": "rgba(237, 237, 237, 0.03)",
} as CSSProperties

function StatusIcon({ session: s }: { session: Session }) {
  if (!isTerminal(s.status)) return <Loader2 className="size-4 animate-spin text-info" />
  if (s.status === "failed") return <X className="size-4 text-destructive" />
  if (s.status === "aborted") return <CircleSlash className="size-4 text-neutral-500" />
  if (s.skip_reason) return <AlertTriangle className="size-4 text-warning" />
  return <Check className="size-4 text-success" />
}

function summary(s: Session): string {
  if (!isTerminal(s.status)) return s.status.replace("_", " ")
  if (s.status === "failed") return `failed · ${s.failure_kind ?? "error"}`
  if (s.status === "aborted") return "aborted"
  if (s.skip_reason) return s.skip_reason.replace("_", " ")
  const n = s.execution.filter((e) => e.status === "done").length
  return `${n} pour${n === 1 ? "" : "s"} · ${formatMs(s.vlm_latency_ms)}`
}

function verdict(s: Session) {
  if (s.gt_success === true) return <span className="text-success">Pass</span>
  if (s.gt_success === false) return <span className="text-destructive">Fail</span>
  return <span className="text-neutral-600">—</span>
}

interface SessionListProps {
  sessions: Session[]
  selectedId: string | null
  onSelect: (id: string) => void
}

export function SessionList({ sessions, selectedId, onSelect }: SessionListProps) {
  if (sessions.length === 0) {
    return <p className="py-6 text-center text-sm text-muted-foreground">No sessions yet. Run a prompt to start.</p>
  }
  const ordered = [...sessions].reverse()
  const items: AnimatedListEntry[] = ordered.map((s) => ({
    id: s.id,
    icon: <StatusIcon session={s} />,
    title: (
      <span>
        <span className="mr-1.5 font-mono text-xs text-neutral-500">#{s.seq}</span>
        {s.prompt}
      </span>
    ),
    description: summary(s),
    meta: verdict(s),
  }))
  return (
    <AnimatedList
      // remount when sessions are added so the highlight follows the newest one
      key={sessions.length}
      items={items}
      initialSelectedIndex={Math.max(0, ordered.findIndex((s) => s.id === selectedId))}
      onItemSelect={(item) => {
        if (typeof item === "object" && item.id) onSelect(String(item.id))
      }}
      selectOnHover={false}
      frame={false}
      width="100%"
      maxHeight={380}
      radius={10}
      gap={6}
      style={LIST_THEME}
    />
  )
}
