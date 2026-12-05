import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { ArrowDownToLine, ArrowUpFromLine, Eraser } from "lucide-react"
import { toast } from "sonner"

import { CupGrid } from "@/components/CupGrid"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { api } from "@/lib/api"
import { hasAnyCup } from "@/lib/cups"
import type { CupState } from "@/lib/types"

interface GroundTruthPanelProps {
  value: CupState
  onChange: (next: CupState) => void
  sim: boolean
  disabled?: boolean
}

/** Starting cup contents for the next session, as the operator sets them up. Never sent to the VLM. */
export function GroundTruthPanel({ value, onChange, sim, disabled }: GroundTruthPanelProps) {
  const queryClient = useQueryClient()
  const simState = useQuery({ queryKey: ["sim"], queryFn: api.simState, enabled: sim })
  const apply = useMutation({
    mutationFn: () => api.setSimState(value),
    onSuccess: (s) => {
      queryClient.setQueryData(["sim"], s)
      toast.success("Simulator updated")
    },
    onError: (e: Error) => toast.error(e.message),
  })

  return (
    <Card>
      <CardHeader>
        <CardTitle>Starting cups</CardTitle>
        <CardDescription>Ground truth for the next run. Saved for the eval; the VLM never sees it.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="flex justify-center">
          <CupGrid value={value} onChange={onChange} />
        </div>
        <div className="flex flex-wrap justify-center gap-2">
          {hasAnyCup(value) && (
            <Button size="xs" variant="ghost" onClick={() => onChange({})}>
              <Eraser /> Clear
            </Button>
          )}
          {sim && (
            <>
              <Button size="xs" variant="outline" disabled={disabled || !hasAnyCup(value) || apply.isPending} onClick={() => apply.mutate()}>
                <ArrowUpFromLine /> Set up simulator
              </Button>
              <Button
                size="xs"
                variant="outline"
                disabled={!simState.data}
                onClick={async () => {
                  const s = await simState.refetch()
                  if (s.data) onChange(s.data.cups)
                }}
              >
                <ArrowDownToLine /> Copy from simulator
              </Button>
            </>
          )}
        </div>
      </CardContent>
    </Card>
  )
}
