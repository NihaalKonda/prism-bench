import { Loader2, Play, Repeat2, X } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import type { Session } from "@/lib/types"

/** The one instruction every eval run sends. Operators don't type prompts. */
export const EVAL_PROMPT = "Make green"

interface PromptComposerProps {
  onSubmit: () => void
  disabled: boolean
  pending: boolean
  repeatOf: Session | null
  onClearRepeat: () => void
}

export function PromptComposer({ onSubmit, disabled, pending, repeatOf, onClearRepeat }: PromptComposerProps) {
  const canRun = !disabled && !pending
  return (
    <Card>
      <CardHeader>
        <CardTitle>Eval</CardTitle>
        <CardDescription>The VLM gets a fixed instruction, the system prompt and one overhead photo. Nothing else.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {repeatOf && (
          <div className="flex items-center justify-between gap-2 rounded-md border border-dashed border-neutral-700 px-3 py-2 text-xs text-muted-foreground">
            <span className="flex items-center gap-1.5">
              <Repeat2 className="size-3.5" /> Repeating #{repeatOf.seq}. Reset the cups to the same start first.
            </span>
            <Button size="icon-xs" variant="ghost" onClick={onClearRepeat} aria-label="Cancel repeat">
              <X />
            </Button>
          </div>
        )}
        <div className="flex items-center justify-between">
          <span className="text-xs text-muted-foreground">{disabled ? "A session is running…" : "Set up the cups, then run."}</span>
          <Button onClick={() => canRun && onSubmit()} disabled={!canRun}>
            {pending ? <Loader2 className="animate-spin" /> : <Play />} Run eval
          </Button>
        </div>
      </CardContent>
    </Card>
  )
}
