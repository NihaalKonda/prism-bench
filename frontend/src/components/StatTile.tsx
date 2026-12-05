import CountUp from "@/components/reactbits/CountUp"
import { cn } from "@/lib/utils"

interface StatTileProps {
  label: string
  value: number | null | undefined
  suffix?: string
  decimals?: number
  hint?: string
  className?: string
}

export function StatTile({ label, value, suffix, decimals = 0, hint, className }: StatTileProps) {
  return (
    <div className={cn("rounded-xl border bg-card p-4", className)}>
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="mt-1 text-2xl font-semibold tracking-tight tabular-nums">
        {value === null || value === undefined ? (
          <span className="text-neutral-600">—</span>
        ) : (
          <CountUp to={value} decimals={decimals} suffix={suffix} duration={0.9} trigger="load" />
        )}
      </div>
      {hint && <div className="mt-0.5 text-xs text-muted-foreground">{hint}</div>}
    </div>
  )
}
