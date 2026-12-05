export function formatMs(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return "—"
  if (ms < 1000) return `${ms} ms`
  const s = ms / 1000
  if (s < 60) return `${s.toFixed(s < 10 ? 1 : 0)} s`
  return `${Math.floor(s / 60)}m ${Math.round(s % 60)}s`
}

export function formatPct(rate: number | null | undefined): string {
  if (rate === null || rate === undefined) return "—"
  return `${Math.round(rate * 100)}%`
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—"
  return new Date(iso).toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })
}

export function formatTime(iso: string | null | undefined): string {
  if (!iso) return "—"
  return new Date(iso).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit", second: "2-digit" })
}

export function duration(startIso: string | null | undefined, endIso: string | null | undefined): number | null {
  if (!startIso || !endIso) return null
  return new Date(endIso).getTime() - new Date(startIso).getTime()
}

export const ROUTE_LABELS: Record<string, string> = {
  vercel: "Vercel AI Gateway",
  modal_kimi: "Modal",
  modal_glm: "Modal",
  fake: "Simulator",
}

export const routeLabel = (route: string) => ROUTE_LABELS[route] ?? route
