# Prism Bench: context for agents

## What this is
This is a hackathon project (Robotics + VLMs track). It is a local platform that benchmarks how well a VLM judges a scene and plans actions when it drives a real **SO101 robot arm** to mix colored water.

**Physical setup**
- 4 clear cups in a 2x2 grid, coordinates `(x,y)` = (column,row):
  - `(0,0)` top-left, `(1,0)` top-right
  - `(0,1)` bottom-left, `(1,1)` bottom-right
  - The operator and the VLM name cups by letter: A top-left, B top-right, C bottom-left, D bottom-right.
- The robot sits at the bottom of the image.
- Each cup is empty, holds clear water, or holds colored water (starting colors: red, blue, green, yellow).
- The robot's only action is to pick up one cup and pour it into another. The 12 directed pours are hand-recorded LeRobot episodes, played back with `lerobot-replay`.
- An overhead camera takes the initial and final photos.

**Models** (one model per benchmark):

| Model | Route |
|---|---|
| Claude Fable 5.2, GPT-6.2 Astra, Gemini 4 Neon | Vercel AI Gateway |
| Kimi K3.1 Pro, GLM-5.4 | Modal |

All five go through one OpenAI-compatible client.

## Hard rules
1. **The VLM receives only the system prompt, the operator's prompt and the initial image.** No text may describe the cup contents. Ground truth (operator-labeled starting cups and pass/fail) is stored for the eval and must never reach the VLM. A test enforces this (`backend/tests/test_api_flow.py`, the spy client test).
2. The system prompt must not contain color-mixing rules, because color knowledge is what is being tested.
3. Safety is soft only:
   - A motion that has started always finishes, because killing it mid-pour could drop the cup. Abort only cancels the pending VLM call and the remaining steps.
   - One active benchmark and one running session at a time.
   - If any command in a plan is invalid, nothing runs.
4. Do not commit unless the user asks. `backend/.env` holds secrets and is gitignored.

## Session flow
```
Operator prompt → stored → initial photo → VLM (system + prompt + image)
→ parse JSON {observations, reasoning, feasible, commands} → validate
→ lerobot-replay per command (sequential) → settle → final photo → saved
(SSE pushes a full session snapshot on every change)
End benchmark → payload of all sessions → Evaluator → History
```
- **Session states:** `capturing_initial → querying_vlm → executing → capturing_final → completed | failed | aborted`.
- **`skip_reason`** (the session completes but the arm does not move): `parse_error`, `infeasible`, `invalid_command`, `no_commands` or `aborted`.
- **`failure_kind`:** `camera`, `vlm_api`, `robot` or `internal`.

## Stack and layout
- **Backend** (`backend/`, Python 3.12, uv):
  - FastAPI with SQLModel/SQLite (`data/prism.db`, WAL) and sse-starlette.
  - OpenCV camera on a background grabber thread, with an MJPEG stream.
  - OpenAI SDK for every VLM call.
  - LeRobot runs in its own environment, called by subprocess.
- **Frontend** (`frontend/`): Vite 8, React 19, TypeScript 7, Tailwind v4, shadcn/ui, react-router 7, TanStack Query, sonner. Also uses ReactBits components: ShinyText, SpotlightCard, CountUp, DecryptedText and AnimatedList. The dark theme is Vercel-like (Geist fonts, `#000`/`#0a0a0a` surfaces, `#262626` borders).

**Backend files** (`backend/app/`)
- `main.py`: app factory. Serves the built SPA from `frontend/dist`.
- `settings.py`: settings read from env and `backend/.env`.
- `pipeline.py`: `SessionRun`, the session state machine.
- `routes/`: `benchmarks.py`, `sessions.py` (includes SSE and abort), `models.py` (includes the vision ping), `hardware.py` (health, camera, sim).
- `vlm/`:
  - `client.py`: `OpenAICompatClient`, retries, returned-model check.
  - `registry.py`: reads `config/models.yaml`.
  - `response_parser.py`
  - `fake.py`: dev-only fake VLM.
- `robot/`:
  - **`commands.py`**: the command language, `POUR A -> B` (the older `POUR (x1,y1) -> (x2,y2)` is still accepted), mapping to motion `A_to_B`. At most 6 commands.
  - `lerobot_replay.py`
  - `sim.py`
- `camera/`: `opencv_cam.py`, `sim_cam.py`, `imaging.py`.
- `sim/world.py`: simulated cups with paint-like mixing and a rendered overhead image.
- `eval/`: `base.py` (`Evaluator` protocol), `placeholder.py` (stats only, returns `status=not_connected`), `payload.py` (also used by export).
- `tools/`: `robot_test.py`, `camera_check.py` (hardware bring-up CLIs).

**Backend config and tests**
- `config/models.yaml`: routes and models.
- `config/robot.yaml`: lerobot-replay settings and the motion→episode map.
- `prompts/system_prompt.md`: template with `{{COMMAND_SPEC}}` and `{{OUTPUT_SCHEMA}}` placeholders.
- `tests/`: 57 pytest tests.

**Frontend files** (`frontend/src/`)
- `pages/`:
  - `RunPage.tsx`: start a benchmark, or run sessions in the active one.
  - `HistoryPage.tsx`: leaderboard and table of benchmarks.
  - `BenchmarkDetailPage.tsx`: stats, eval result, session accordion, re-run eval, export, delete.
- `components/`:
  - `session/`: SessionCard, SessionPipeline, PlanView, VerdictControls, SessionList.
  - CupGrid (both display and labeling), CameraFeed, ModelPicker, PromptComposer, GroundTruthPanel, TopNav, EvalResultCard, StatTile, SystemPromptDialog.
- `lib/`: `api.ts`, `types.ts` (mirrors the backend dicts in `schemas.py`), `cups.ts`, `format.ts`.
- `hooks/useSessionStream.ts`: SSE live view of one session. Closes the stream on a terminal status.

**API:** all routes are under `/api` (health, models, camera/stream, benchmarks, sessions, sim/state). The full table is in the routes files. Images are served from `/media`.

## Run and verify
```bash
make setup && make sim     # sim camera/robot + "Fake VLM (dev)", http://localhost:5173
make test                  # backend tests
cd frontend && npm run build   # tsc -b + vite build
```
- In sim mode, set `DEV_MODE=1 CAMERA_MODE=sim ROBOT_MODE=sim`. The data directory can be overridden with `DATA_DIR`.
- **Status:**
  - The full UI flow was verified in headless Chrome: start, feasible run, repeat, infeasible run, abort, labeling, end, detail page, export, re-run eval, History.
  - There were no console errors.
  - 40 backend tests pass and the build is clean.

## Pending (waiting on the user)
1. **Command language:** replace `backend/app/robot/commands.py`. Keep the exports `command_spec`, `validate_plan`, `RobotCommand.motion_key` and `ALL_MOTIONS`. The system prompt picks up the spec automatically.
2. **Eval system:** implement `Evaluator` in `backend/app/eval/`, register it in `EVALUATORS`, and set `EVALUATOR=` in `.env`.
3. **Modal endpoints:** base URL, model name and key for Kimi and GLM. GLM-5.4 on Modal is unconfirmed (Modal's public list showed GLM 5.3) and may need a self-hosted deployment with vision enabled.
4. **Motions:** all 12 are recorded in `trajectories/<A_to_B…>` (one local dataset each, episode 0) and mapped in `robot.yaml`. Test each on the arm with `uv run python -m app.tools.robot_test A_to_B`.
5. **Styling pass** on the frontend. The user said styling comes later.

## Gotchas
- **TypeScript 7:**
  - `baseUrl` is removed (use `paths` only).
  - `@types` are not auto-included, so `tsconfig.app.json` needs `"types": ["vite/client"]`.
- **`cn` package:** `cn` comes from the official shadcn npm package `cn`, which replaces clsx and tailwind-merge. `lib/utils.ts` re-exports it.
- **CameraFeed:** the MJPEG `src` is set in an effect, and cleanup calls `removeAttribute("src")`. Do not use `src=""`: it fires an error event, and under StrictMode that breaks the feed.
- **ReactBits animations:** DecryptedText (`animateOn="view"`) and AnimatedList only animate in when an IntersectionObserver fires. Full-page screenshots therefore show them scrambled or invisible. Scroll them into view before judging.
- **Run page polling:** the active-benchmark query polls every 2 s while a session is running, so the list and the Run button stay current even when an older session is being viewed.
- **Wrapping:** `TooltipProvider` wraps the app in `main.tsx`.
