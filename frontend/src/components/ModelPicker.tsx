import { useMutation } from "@tanstack/react-query"
import { Check, Eye, Loader2, X } from "lucide-react"
import type { CSSProperties } from "react"

import SpotlightCard from "@/components/reactbits/SpotlightCard"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { api } from "@/lib/api"
import { formatMs, routeLabel } from "@/lib/format"
import type { ModelInfo } from "@/lib/types"
import { cn } from "@/lib/utils"

interface ModelPickerProps {
  models: ModelInfo[] | undefined
  selected: string | null
  onSelect: (key: string) => void
}

export function ModelPicker({ models, selected, onSelect }: ModelPickerProps) {
  if (!models) {
    return (
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {Array.from({ length: 5 }, (_, i) => (
          <Skeleton key={i} className="h-40 rounded-xl" />
        ))}
      </div>
    )
  }
  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
      {models.map((m) => (
        <ModelCard key={m.key} model={m} selected={selected === m.key} onSelect={() => onSelect(m.key)} />
      ))}
    </div>
  )
}

function ModelCard({ model, selected, onSelect }: { model: ModelInfo; selected: boolean; onSelect: () => void }) {
  const ping = useMutation({ mutationFn: () => api.ping(model.key) })
  const select = () => model.ready && onSelect()

  return (
    <SpotlightCard
      role="button"
      tabIndex={model.ready ? 0 : -1}
      aria-pressed={selected}
      aria-disabled={!model.ready}
      onClick={select}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault()
          select()
        }
      }}
      spotlightColor="rgba(255, 255, 255, 0.9)"
      intensity={0.08}
      className={cn(
        "flex flex-col gap-4 rounded-xl! p-5! outline-none transition-[box-shadow,opacity]",
        model.ready ? "cursor-pointer" : "cursor-not-allowed opacity-60",
      )}
      style={
        {
          "--spotlight-card-surface": "#0a0a0a",
          ...(selected ? { "--spotlight-card-shadow": "0 0 0 1px rgba(237, 237, 237, 0.85)" } : {}),
        } as CSSProperties
      }
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="text-xs text-muted-foreground">{model.vendor}</div>
          <div className="mt-0.5 text-lg font-medium tracking-tight">{model.label}</div>
        </div>
        {selected ? (
          <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-foreground text-background">
            <Check className="size-3.5" />
          </span>
        ) : (
          <Badge variant="outline" className="shrink-0 font-normal text-muted-foreground">
            {routeLabel(model.route)}
          </Badge>
        )}
      </div>
      <div className="truncate font-mono text-xs text-muted-foreground" title={model.model}>
        {model.model}
      </div>
      <div className="mt-auto flex items-center justify-between gap-2">
        {model.ready ? (
          <span className="flex items-center gap-1.5 text-xs text-success">
            <span className="size-1.5 rounded-full bg-success" /> Ready
          </span>
        ) : (
          <span className="line-clamp-2 text-xs text-warning" title={model.issues.join("\n")}>
            {model.issues[0]}
          </span>
        )}
        <Button
          size="xs"
          variant="ghost"
          disabled={!model.ready || ping.isPending}
          onClick={(e) => {
            e.stopPropagation()
            ping.mutate()
          }}
          title="Send a solid red image and check the model names the color"
        >
          {ping.isPending ? <Loader2 className="animate-spin" /> : <Eye />} Test vision
        </Button>
      </div>
      {ping.data && (
        <div className={cn("flex items-start gap-1.5 text-xs", ping.data.ok ? "text-success" : "text-destructive")}>
          {ping.data.ok ? <Check className="mt-0.5 size-3.5 shrink-0" /> : <X className="mt-0.5 size-3.5 shrink-0" />}
          <span className="min-w-0 break-words">
            {ping.data.ok ? `Saw "${ping.data.text}" in ${formatMs(ping.data.latency_ms)}` : ping.data.error}
            {ping.data.model_match === false && <span className="text-warning"> · answered by {ping.data.returned_model}</span>}
          </span>
        </div>
      )}
      {ping.error && <div className="text-xs text-destructive">{(ping.error as Error).message}</div>}
    </SpotlightCard>
  )
}
