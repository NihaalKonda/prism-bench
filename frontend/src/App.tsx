import { Link, Route, Routes } from "react-router"

import { TopNav } from "@/components/TopNav"
import { BenchmarkDetailPage } from "@/pages/BenchmarkDetailPage"
import { HistoryPage } from "@/pages/HistoryPage"
import { LeaderboardPage } from "@/pages/LeaderboardPage"
import { RunPage } from "@/pages/RunPage"

export default function App() {
  return (
    <div className="min-h-screen">
      <TopNav />
      <main className="mx-auto max-w-7xl px-6 py-8">
        <Routes>
          <Route path="/" element={<RunPage />} />
          <Route path="/history" element={<HistoryPage />} />
          <Route path="/history/:id" element={<BenchmarkDetailPage />} />
          <Route path="/leaderboard" element={<LeaderboardPage />} />
          <Route
            path="*"
            element={
              <p className="text-sm text-muted-foreground">
                Page not found. <Link to="/" className="underline underline-offset-4">Back to Run</Link>
              </p>
            }
          />
        </Routes>
      </main>
    </div>
  )
}
