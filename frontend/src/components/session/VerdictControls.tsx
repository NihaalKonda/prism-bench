import { ThumbsDown, ThumbsUp } from "lucide-react"
import { useEffect, useState } from "react"

import { Button } from "@/components/ui/button"
import { Textarea } from "@/components/ui/textarea"
import type { Session } from "@/lib/types"
import { cn } from "@/lib/utils"

interface VerdictControlsProps {
  session: Session
  onPatch: (body: { success?: boolean | null; notes?: string | null }) => void
  saving?: boolean
}

/** Operator's pass/fail verdict on the final photo. Stored for the eval; never sent to the VLM. */
export function VerdictControls({ session, onPatch, saving }: VerdictControlsProps) {
  const [notes, setNotes] = useState(session.gt_notes ?? "")
  useEffect(() => setNotes(session.gt_notes ?? ""), [session.id, session.gt_notes])

  const toggle = (value: boolean) => onPatch({ success: session.gt_success === value ? null : value })

  return (
    <div className="space-y-3 rounded-lg border bg-neutral-950/60 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="text-sm font-medium">Did the robot achieve the goal?</div>
          <div className="text-xs text-muted-foreground">Your verdict on the final photo. Goes to the eval, never to the VLM.</div>
        </div>
        <div className="flex gap-2">
          <Button
            size="sm"
            variant="outline"
            disabled={saving}
            onClick={() => toggle(true)}
            className={cn(session.gt_success === true && "border-success/60 bg-success/10 text-success hover:bg-success/15 hover:text-success")}
          >
            <ThumbsUp /> Pass
          </Button>
          <Button
            size="sm"
            variant="outline"
            disabled={saving}
            onClick={() => toggle(false)}
            className={cn(session.gt_success === false && "border-destructive/60 bg-destructive/10 text-destructive hover:bg-destructive/15 hover:text-destructive")}
          >
            <ThumbsDown /> Fail
          </Button>
        </div>
      </div>
      <Textarea
        value={notes}
        onChange={(e) => setNotes(e.target.value)}
        onBlur={() => {
          if ((session.gt_notes ?? "") !== notes.trim()) onPatch({ notes })
        }}
        rows={2}
        placeholder="Notes (optional): what went wrong, spills, odd colors…"
        className="text-sm"
      />
    </div>
  )
}
