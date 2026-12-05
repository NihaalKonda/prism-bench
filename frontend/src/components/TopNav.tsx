import { useQuery } from "@tanstack/react-query"
import { NavLink } from "react-router"

import ShinyText from "@/components/reactbits/ShinyText"
import { SystemPromptDialog } from "@/components/SystemPromptDialog"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { api } from "@/lib/api"
import { cn } from "@/lib/utils"

export function TopNav() {
  return (
    <header className="sticky top-0 z-40 border-b bg-black/80 backdrop-blur-md">
      <div className="mx-auto flex h-14 max-w-7xl items-center gap-6 px-6">
        <NavLink to="/" className="flex items-center gap-2.5">
          <PrismMark />
          <ShinyText text="Prism Bench" speed={3} delay={2} color="#d4d4d4" shineColor="#ffffff" className="text-[15px] font-semibold tracking-tight" />
        </NavLink>
        <nav className="flex items-center gap-1 text-sm">
          <Tab to="/">Run</Tab>
          <Tab to="/history">History</Tab>
          <Tab to="/leaderboard">Leaderboard</Tab>
        </nav>
        <div className="ml-auto flex items-center gap-3">
          <HardwareStatus />
          <SystemPromptDialog />
        </div>
      </div>
    </header>
  )
}

function Tab({ to, children }: { to: string; children: string }) {
  return (
    <NavLink
      to={to}
      end={to === "/"}
      className={({ isActive }) =>
        cn("rounded-md px-3 py-1.5 transition-colors", isActive ? "bg-accent text-foreground" : "text-muted-foreground hover:text-foreground")
      }
    >
      {children}
    </NavLink>
  )
}

function HardwareStatus() {
  const health = useQuery({ queryKey: ["health"], queryFn: api.health, refetchInterval: 5000 })
  if (!health.data) {
    return <Pill ok={health.isError ? false : null} label={health.isError ? "Backend offline" : "Connecting…"} detail="Start it with: make dev" />
  }
  const { camera, robot, evaluator } = health.data
  return (
    <div className="hidden items-center gap-2 md:flex">
      <Pill ok={camera.ok} label={`Camera · ${camera.mode}`} detail={camera.error ?? camera.resolution ?? undefined} />
      <Pill
        ok={robot.ok}
        label={`Robot · ${robot.mode} ${robot.motions_mapped}/${robot.motions_total}`}
        detail={robot.issues.length ? robot.issues.join("\n") : "All 12 pour motions mapped"}
      />
      <Pill ok={evaluator === "placeholder" ? null : true} label={`Eval · ${evaluator}`} detail={evaluator === "placeholder" ? "Real evaluator not connected yet" : undefined} />
    </div>
  )
}

function Pill({ ok, label, detail }: { ok: boolean | null; label: string; detail?: string }) {
  const pill = (
    <span className="flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs text-muted-foreground">
      <span className={cn("size-1.5 rounded-full", ok === true && "bg-success", ok === false && "bg-destructive", ok === null && "bg-neutral-500")} />
      {label}
    </span>
  )
  if (!detail) return pill
  return (
    <Tooltip>
      <TooltipTrigger asChild>{pill}</TooltipTrigger>
      <TooltipContent className="max-w-xs whitespace-pre-line">{detail}</TooltipContent>
    </Tooltip>
  )
}

function PrismMark() {
  return (
    <svg viewBox="0 0 24 24" className="size-5" aria-hidden>
      <defs>
        <linearGradient id="prism-g" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#ef4444" />
          <stop offset="0.35" stopColor="#eab308" />
          <stop offset="0.65" stopColor="#22c55e" />
          <stop offset="1" stopColor="#3b82f6" />
        </linearGradient>
      </defs>
      <path d="M12 2.5 22 20.5H2L12 2.5Z" fill="none" stroke="url(#prism-g)" strokeWidth="2" strokeLinejoin="round" />
    </svg>
  )
}
