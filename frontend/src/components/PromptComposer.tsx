import { Loader2, Play, Repeat2, X } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Textarea } from "@/components/ui/textarea"
import type { Session } from "@/lib/types"

const EXAMPLES = [
  "Make purple in the top right cup",
  "Make orange in the bottom left cup",
  "Make green in any empty cup",
  "Make the bottom right cup purple without touching the top left cup",
]

interface PromptComposerProps {
  value: string
  onChange: (value: string) => void
  onSubmit: () => void
  disabled: boolean
  pending: boolean
  repeatOf: Session | null
  onClearRepeat: () => void
}

export function PromptComposer({ value, onChange, onSubmit, disabled, pending, repeatOf, onClearRepeat }: PromptComposerProps) {
  const canRun = !disabled && !pending && value.trim().length > 0
  const submit = () => canRun && onSubmit()
  return (
    <Card>
      <CardHeader>
        <CardTitle>Prompt</CardTitle>
        <CardDescription>The VLM gets this, the system prompt and one overhead photo. Nothing else.</CardDescription>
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
        <Textarea
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={(e) => {
            if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
              e.preventDefault()
              submit()
            }
          }}
          rows={3}
          placeholder="e.g. Make purple in the top right cup"
          className="resize-none text-[15px]"
        />
        <div className="flex flex-wrap gap-1.5">
          {EXAMPLES.map((ex) => (
            <button
              key={ex}
              type="button"
              onClick={() => onChange(ex)}
              className="rounded-full border px-2.5 py-1 text-xs text-muted-foreground transition-colors hover:border-neutral-600 hover:text-foreground"
            >
              {ex}
            </button>
          ))}
        </div>
        <div className="flex items-center justify-between">
          <span className="text-xs text-muted-foreground">{disabled ? "A session is running…" : "⌘ ↵ to run"}</span>
          <Button onClick={submit} disabled={!canRun}>
            {pending ? <Loader2 className="animate-spin" /> : <Play />} Run
          </Button>
        </div>
      </CardContent>
    </Card>
  )
}
