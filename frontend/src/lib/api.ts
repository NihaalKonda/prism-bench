import type {
  BenchmarkDetail,
  BenchmarkList,
  CupState,
  Health,
  ModelInfo,
  PingResult,
  Session,
  SimState,
} from "./types"

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: init?.body ? { "Content-Type": "application/json", ...init.headers } : init?.headers,
  })
  if (!res.ok) {
    let message = `${res.status} ${res.statusText}`
    try {
      const body = await res.json()
      const detail = body?.detail
      if (typeof detail === "string") message = detail
      else if (Array.isArray(detail)) message = detail.map((d) => d.msg ?? JSON.stringify(d)).join("; ")
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, message)
  }
  return res.json() as Promise<T>
}

const post = <T>(path: string, body?: unknown) =>
  request<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) })

export const api = {
  health: () => request<Health>("/api/health"),
  models: () => request<ModelInfo[]>("/api/models"),
  ping: (key: string) => post<PingResult>(`/api/models/${encodeURIComponent(key)}/ping`),
  systemPrompt: () => request<{ text: string; version: string }>("/api/system-prompt"),

  benchmarks: () => request<BenchmarkList>("/api/benchmarks"),
  activeBenchmark: () => request<BenchmarkDetail | null>("/api/benchmarks/active"),
  benchmark: (id: string) => request<BenchmarkDetail>(`/api/benchmarks/${id}`),
  startBenchmark: (body: { vlm_key: string; name?: string | null }) => post<BenchmarkDetail>("/api/benchmarks", body),
  endBenchmark: (id: string) => post<BenchmarkDetail>(`/api/benchmarks/${id}/end`),
  evaluate: (id: string) => post<BenchmarkDetail>(`/api/benchmarks/${id}/evaluate`),
  deleteBenchmark: (id: string) => request<{ ok: boolean }>(`/api/benchmarks/${id}`, { method: "DELETE" }),
  exportUrl: (id: string) => `/api/benchmarks/${id}/export.zip`,

  createSession: (benchId: string, body: { prompt: string; repeat_of?: string | null; gt_initial_state?: CupState | null }) =>
    post<Session>(`/api/benchmarks/${benchId}/sessions`, body),
  session: (id: string) => request<Session>(`/api/sessions/${id}`),
  abort: (id: string) => post<Session>(`/api/sessions/${id}/abort`),
  patchGroundTruth: (id: string, body: { initial_state?: CupState | null; success?: boolean | null; notes?: string | null }) =>
    request<Session>(`/api/sessions/${id}/ground-truth`, { method: "PATCH", body: JSON.stringify(body) }),

  simState: () => request<SimState>("/api/sim/state"),
  setSimState: (cups: CupState) => post<SimState>("/api/sim/state", { cups }),
}
