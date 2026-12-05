import { useState } from "react"

import { Input } from "@/components/ui/input"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { CUP_LAYOUT, CUP_NAMES, CUP_OPTIONS, cupColor, cupsDiffer, isDiluted } from "@/lib/cups"
import type { CupKey, CupState } from "@/lib/types"
import { cn } from "@/lib/utils"

interface CupGridProps {
  value: CupState | null | undefined
  onChange?: (next: CupState) => void
  /** Highlights cells whose contents disagree with this state (e.g. VLM vs ground truth). */
  compareTo?: CupState | null
  compareLabel?: string
  size?: "sm" | "md"
  /** Overrides the small coordinate label under each cell (e.g. "cup 1" in graded evaluations). */
  cupLabels?: Partial<Record<CupKey, string>>
  className?: string
}

/** The 2x2 cup grid as seen from the overhead camera, with the robot at the bottom. */
export function CupGrid({ value, onChange, compareTo, compareLabel = "ground truth", size = "md", cupLabels, className }: CupGridProps) {
  const state = value ?? {}
  return (
    <div className={cn("inline-flex flex-col items-center gap-1.5", className)}>
      <div className={cn("grid grid-cols-2", size === "sm" ? "gap-1.5" : "gap-2")}>
        {CUP_LAYOUT.flat().map((key) => (
          <CupCell
            key={key}
            cup={key}
            text={state[key]}
            other={compareTo?.[key]}
            compareLabel={compareLabel}
            size={size}
            label={cupLabels?.[key]}
            onChange={onChange ? (text) => onChange(withCup(state, key, text)) : undefined}
          />
        ))}
      </div>
      <div className="flex items-center gap-1 text-[10px] uppercase tracking-wider text-muted-foreground">
        <span className="h-px w-4 bg-neutral-700" />
        robot
        <span className="h-px w-4 bg-neutral-700" />
      </div>
    </div>
  )
}

function withCup(state: CupState, key: CupKey, text: string | null): CupState {
  const next = { ...state }
  if (text) next[key] = text
  else delete next[key]
  return next
}

function CupCell({
  cup,
  text,
  other,
  compareLabel,
  size,
  label,
  onChange,
}: {
  cup: CupKey
  label?: string
  text: string | undefined
  other: string | undefined
  compareLabel: string
  size: "sm" | "md"
  onChange?: (text: string | null) => void
}) {
  const [open, setOpen] = useState(false)
  const [custom, setCustom] = useState("")
  const mismatch = cupsDiffer(text, other)
  const color = cupColor(text)

  const cell = (
    <div
      className={cn(
        "flex flex-col items-center justify-center gap-1 rounded-lg border bg-neutral-950 text-center transition-colors",
        size === "sm" ? "h-[68px] w-[76px] p-1.5" : "h-[92px] w-[104px] p-2",
        onChange && "cursor-pointer hover:border-neutral-600 hover:bg-neutral-900",
        mismatch && "border-destructive/70 bg-destructive/10",
      )}
    >
      <span
        className={cn(
          "rounded-full border",
          size === "sm" ? "size-5" : "size-7",
          !text && "border-dashed border-neutral-700",
          text && !color && "border-neutral-500",
          color && "border-white/20",
        )}
        style={color ? { backgroundColor: color, opacity: isDiluted(text) ? 0.55 : 1 } : undefined}
      />
      <span className={cn("max-w-full truncate leading-tight", size === "sm" ? "text-[11px]" : "text-xs", text ? "text-foreground" : "text-muted-foreground")}>
        {text ?? (onChange ? "Not set" : "—")}
      </span>
      <span className="font-mono text-[10px] leading-none text-muted-foreground">{label ?? cup}</span>
    </div>
  )

  const withTooltip = mismatch ? (
    <Tooltip>
      <TooltipTrigger asChild>{cell}</TooltipTrigger>
      <TooltipContent>
        {compareLabel}: {other}
      </TooltipContent>
    </Tooltip>
  ) : (
    cell
  )

  if (!onChange) return withTooltip

  const choose = (value: string | null) => {
    onChange(value)
    setOpen(false)
    setCustom("")
  }

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <button type="button" aria-label={`${CUP_NAMES[cup]} cup`} className="rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-ring">
          {cell}
        </button>
      </PopoverTrigger>
      <PopoverContent className="w-56 p-2" align="center">
        <div className="mb-1.5 px-1 text-xs text-muted-foreground">
          {CUP_NAMES[cup]} <span className="font-mono">{label ?? cup}</span>
        </div>
        <div className="grid grid-cols-2 gap-1">
          {CUP_OPTIONS.map((o) => (
            <button
              key={o.value}
              type="button"
              onClick={() => choose(o.value)}
              className={cn(
                "flex items-center gap-2 rounded-md px-2 py-1.5 text-left text-xs hover:bg-accent",
                text === o.value && "bg-accent",
              )}
            >
              <span
                className={cn("size-3 rounded-full border", o.color ? "border-white/20" : "border-dashed border-neutral-600")}
                style={o.color ? { backgroundColor: o.color } : undefined}
              />
              {o.label}
            </button>
          ))}
        </div>
        <form
          className="mt-2 flex gap-1"
          onSubmit={(e) => {
            e.preventDefault()
            if (custom.trim()) choose(custom.trim())
          }}
        >
          <Input value={custom} onChange={(e) => setCustom(e.target.value)} placeholder="Other, e.g. light purple" className="h-7 text-xs" />
        </form>
        {text && (
          <button type="button" onClick={() => choose(null)} className="mt-1 w-full rounded-md px-2 py-1 text-left text-xs text-muted-foreground hover:bg-accent">
            Clear
          </button>
        )}
      </PopoverContent>
    </Popover>
  )
}
