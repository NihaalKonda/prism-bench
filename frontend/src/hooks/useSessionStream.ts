import { useQueryClient } from "@tanstack/react-query"
import { useEffect, useState } from "react"

import { isTerminal, type Session } from "@/lib/types"

/**
 * Live view of one session over SSE (/api/sessions/:id/events). Starts from `initial`
 * (e.g. the copy inside the benchmark) and replaces it with every server snapshot.
 * Closes the stream once the session is finished, so the browser does not reconnect.
 */
export function useSessionStream(sessionId: string | null, initial: Session | null) {
  const [session, setSession] = useState<Session | null>(initial)
  const queryClient = useQueryClient()

  useEffect(() => {
    setSession(initial)
    if (!sessionId || (initial && isTerminal(initial.status))) return
    const source = new EventSource(`/api/sessions/${sessionId}/events`)
    source.addEventListener("update", (event) => {
      const data = JSON.parse((event as MessageEvent<string>).data) as Session
      setSession(data)
      if (isTerminal(data.status)) {
        source.close()
        queryClient.invalidateQueries({ queryKey: ["benchmarks"] })
        queryClient.invalidateQueries({ queryKey: ["health"] })
      }
    })
    return () => source.close()
    // `initial` is only the starting point for a newly selected session
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sessionId])

  return [session, setSession] as const
}
