# PRISM Bench results

Snapshot of every evaluation run on the SO-101 rig.

- `prism.db`: SQLite snapshot of the app database (all runs, traces, grades). To browse it in the app, copy it to `backend/data/prism.db` and copy `images/` to `backend/data/images/`.
- `images/`: the overhead photos taken before and after each run.
- `exports/`: the app's own exports. `leaderboard.csv` / `.json` hold the symbolic scores, `leaderboard_verified.csv` the verified ones, `runs.csv` has one row per run, and `traces.json` holds every raw trace, enough to regrade offline.

Notes on the data:

- Runs marked `superseded` were replaced by a retry and are not counted on the leaderboard.
- The GLM-5.4 Adaptive run hung and was scored 0 by the operator (`failure_kind: hung`).
- Gemini 4 Neon's four results were entered manually by the operator; no trace or photos were recorded. Its timings are estimates taken from other models' runs (`timing_source: estimated`), not measurements.
