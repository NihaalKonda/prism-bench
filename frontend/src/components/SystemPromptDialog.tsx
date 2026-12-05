import { useQuery } from "@tanstack/react-query"
import { FileText } from "lucide-react"
import type { ReactNode } from "react"

import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { api } from "@/lib/api"

interface SystemPromptDialogProps {
  /** A benchmark's stored prompt. Without it, the prompt the next benchmark would use is shown. */
  text?: string
  version?: string
  trigger?: ReactNode
}

export function SystemPromptDialog({ text, version, trigger }: SystemPromptDialogProps) {
  const current = useQuery({ queryKey: ["system-prompt"], queryFn: api.systemPrompt, enabled: text === undefined })
  const shownText = text ?? current.data?.text
  const shownVersion = version ?? current.data?.version
  return (
    <Dialog>
      <DialogTrigger asChild>
        {trigger ?? (
          <Button size="xs" variant="ghost" className="text-muted-foreground">
            <FileText /> System prompt <span className="font-mono">{shownVersion}</span>
          </Button>
        )}
      </DialogTrigger>
      <DialogContent className="max-h-[85vh] sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle>System prompt</DialogTitle>
          <DialogDescription>
            Version <span className="font-mono">{shownVersion}</span>.{" "}
            {text === undefined
              ? "Edit backend/prompts/system_prompt.md (and app/robot/commands.py for the command spec). Benchmarks keep the version they started with."
              : "The exact prompt this benchmark sent with every session."}
          </DialogDescription>
        </DialogHeader>
        <pre className="max-h-[60vh] overflow-auto rounded-md border bg-neutral-950 p-4 font-mono text-xs leading-relaxed whitespace-pre-wrap text-neutral-300">
          {shownText ?? "Loading…"}
        </pre>
      </DialogContent>
    </Dialog>
  )
}
