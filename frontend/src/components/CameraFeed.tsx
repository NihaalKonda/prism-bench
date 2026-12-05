import { RefreshCw, VideoOff } from "lucide-react"
import { useEffect, useRef, useState } from "react"

import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Switch } from "@/components/ui/switch"
import { cn } from "@/lib/utils"

/** Live MJPEG feed of the overhead camera, with an optional 2x2 coordinate overlay. */
export function CameraFeed({ mode, className }: { mode?: string; className?: string }) {
  const [attempt, setAttempt] = useState(0)
  const [offline, setOffline] = useState(false)
  const [overlay, setOverlay] = useState(true)
  const imgRef = useRef<HTMLImageElement>(null)

  // The stream URL is set here, not in JSX, so cleanup can take it away again: removing `src`
  // closes the long-lived MJPEG connection without firing an error event (src="" would fire one,
  // which flipped the feed to "unavailable" under StrictMode's mount/unmount/mount).
  useEffect(() => {
    const img = imgRef.current
    if (!img || offline) return
    let current = true
    const onError = () => {
      if (current) setOffline(true)
    }
    img.addEventListener("error", onError)
    img.src = `/api/camera/stream?attempt=${attempt}`
    return () => {
      current = false
      img.removeEventListener("error", onError)
      img.removeAttribute("src")
    }
  }, [attempt, offline])

  return (
    <Card className={cn("gap-0 overflow-hidden py-0", className)}>
      <div className="flex items-center justify-between border-b px-4 py-2.5">
        <div className="flex items-center gap-2 text-sm">
          <span className={cn("size-2 rounded-full", offline ? "bg-destructive" : "bg-success")} />
          Overhead camera
          {mode && <span className="font-mono text-xs text-muted-foreground">{mode}</span>}
        </div>
        <label className="flex items-center gap-2 text-xs text-muted-foreground">
          Grid
          <Switch checked={overlay} onCheckedChange={setOverlay} />
        </label>
      </div>
      <div className="relative min-h-48 bg-neutral-950">
        {offline ? (
          <div className="flex aspect-video flex-col items-center justify-center gap-3 text-sm text-muted-foreground">
            <VideoOff className="size-6" />
            Camera feed unavailable
            <Button
              size="sm"
              variant="outline"
              onClick={() => {
                setOffline(false)
                setAttempt((a) => a + 1)
              }}
            >
              <RefreshCw /> Retry
            </Button>
          </div>
        ) : (
          <img ref={imgRef} alt="Live overhead view of the cup grid" className="block w-full" />
        )}
        {overlay && !offline && <GridOverlay />}
      </div>
    </Card>
  )
}

function GridOverlay() {
  const label = "absolute rounded bg-black/60 px-1.5 py-0.5 font-mono text-[10px] text-white/80"
  return (
    <div className="pointer-events-none absolute inset-0">
      <div className="absolute inset-y-0 left-1/2 w-px bg-white/25" />
      <div className="absolute inset-x-0 top-1/2 h-px bg-white/25" />
      <span className={cn(label, "top-2 left-2")}>(0,0)</span>
      <span className={cn(label, "top-2 right-2")}>(1,0)</span>
      <span className={cn(label, "bottom-2 left-2")}>(0,1)</span>
      <span className={cn(label, "right-2 bottom-2")}>(1,1)</span>
      <span className={cn(label, "bottom-2 left-1/2 -translate-x-1/2")}>robot ↓</span>
    </div>
  )
}
