import { useMutation, useQueryClient } from "@tanstack/react-query"
import { ImageOff, Loader2, Repeat2, Square } from "lucide-react"
import { toast } from "sonner"

import { OutcomeBadges } from "@/components/StatusBadge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader } from "@/components/ui/card"
import { api } from "@/lib/api"
import { formatTime } from "@/lib/format"
import { isTerminal, type CupState, type Session } from "@/lib/types"

import { PlanView } from "./PlanView"
import { SessionPipeline } from "./SessionPipeline"
import { VerdictControls } from "./VerdictControls"

interface SessionCardProps {
  session: Session
  onSessionChange?: (session: Session) => void
  onRepeat?: (session: Session) => void
  /** Show the abort button while the session runs. */
  live?: boolean
  bare?: boolean
}

export function SessionCard({ session: s, onSessionChange, onRepeat, live, bare }: SessionCardProps) {
  const queryClient = useQueryClient()
  const terminal = isTerminal(s.status)

  const patch = useMutation({
    mutationFn: (body: { initial_state?: CupState | null; success?: boolean | null; notes?: string | null }) => api.patchGroundTruth(s.id, body),
    onSuccess: (updated) => {
      onSessionChange?.(updated)
      queryClient.invalidateQueries({ queryKey: ["benchmarks"] })
    },
    onError: (e: Error) => toast.error(`Could not save: ${e.message}`),
  })

  const abort = useMutation({
    mutationFn: () => api.abort(s.id),
    onSuccess: (updated) => {
      onSessionChange?.(updated)
      toast("Abort requested", { description: "A pour that has already started will finish first." })
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const body = (
    <>
      <SessionPipeline session={s} />
      {s.error && (
        <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive">
          {s.failure_kind && <span className="mr-1 font-mono text-xs uppercase">{s.failure_kind}</span>}
          {s.error}
        </div>
      )}
      <div className="grid gap-4 md:grid-cols-2">
        <ImageTile label="Initial · what the VLM saw" url={s.initial_image_url} rawUrl={s.initial_image_raw_url} pending={!terminal} />
        <ImageTile label="Final" url={s.final_image_url} rawUrl={s.final_image_raw_url} pending={!terminal} />
      </div>
      <PlanView session={s} onGroundTruthChange={(next) => patch.mutate({ initial_state: Object.keys(next).length ? next : null })} />
      {terminal && <VerdictControls session={s} onPatch={(b) => patch.mutate(b)} saving={patch.isPending} />}
    </>
  )

  if (bare) return <div className="space-y-6">{body}</div>

  return (
    <Card>
      <CardHeader className="flex flex-row items-start justify-between gap-4">
        <div className="min-w-0 space-y-1">
          <div className="flex items-center gap-2 font-mono text-xs text-muted-foreground">
            <span>#{s.seq}</span>
            <span>·</span>
            <span>{formatTime(s.created_at)}</span>
            {s.repeat_of && <span className="rounded border px-1 text-[10px]">repeat</span>}
          </div>
          <p className="text-base leading-snug">Eval run #{s.seq}</p>
        </div>
        <div className="flex shrink-0 flex-col items-end gap-2">
          <OutcomeBadges session={s} />
          {live && !terminal && (
            <Button size="sm" variant="outline" disabled={s.abort_requested || abort.isPending} onClick={() => abort.mutate()}>
              {s.abort_requested ? <Loader2 className="animate-spin" /> : <Square />}
              {s.abort_requested ? "Aborting…" : "Abort"}
            </Button>
          )}
          {terminal && onRepeat && (
            <Button size="sm" variant="secondary" onClick={() => onRepeat(s)}>
              <Repeat2 /> Repeat prompt
            </Button>
          )}
        </div>
      </CardHeader>
      <CardContent className="space-y-6">{body}</CardContent>
    </Card>
  )
}

function ImageTile({ label, url, rawUrl, pending }: { label: string; url: string | null; rawUrl: string | null; pending: boolean }) {
  return (
    <figure className="space-y-1.5">
      <figcaption className="flex items-center justify-between text-xs text-muted-foreground">
        {label}
        {rawUrl && (
          <a href={rawUrl} target="_blank" rel="noreferrer" className="hover:text-foreground">
            full res ↗
          </a>
        )}
      </figcaption>
      <div className="flex aspect-[4/3] items-center justify-center overflow-hidden rounded-lg border bg-neutral-950">
        {url ? (
          <img src={url} alt={label} className="h-full w-full object-contain" />
        ) : pending ? (
          <Loader2 className="size-5 animate-spin text-neutral-600" />
        ) : (
          <ImageOff className="size-5 text-neutral-700" />
        )}
      </div>
    </figure>
  )
}
