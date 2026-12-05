# Prism Bench

Benchmark of VLM judgement: a VLM sees one overhead photo of a 2x2 cup grid plus an operator prompt, and plans pours that an SO101 arm replays.

## Run

```bash
make setup   # uv sync (backend) + npm install (frontend)
make sim     # no hardware, no API keys: sim camera/robot + "Fake VLM (dev)"
make dev     # real camera + robot (needs backend/.env, see below)
make test    # backend tests + supplied grader tests + eval integration tests
make reproduce   # regrade all saved evaluation traces offline (see below)
```

Requirements: [uv](https://docs.astral.sh/uv/) (Python 3.12) and Node 22+. `make setup` installs everything.

Open http://localhost:5173. Alternatively, run `make build` and then `make backend`, and use http://localhost:8000.

## Configure

Copy `backend/.env.example` to `backend/.env` and fill in:

- **Vercel AI Gateway** (Fable 5.2, GPT-6.2 Astra, Gemini 4 Neon): `AI_GATEWAY_API_KEY`.
- **Modal** (Kimi K3.1 Pro, GLM-5.4): `MODAL_KIMI_BASE_URL`, `MODAL_KIMI_API_KEY`, `MODAL_KIMI_MODEL` and the matching `MODAL_GLM_*` variables.
- **Camera**: `CAMERA_INDEX`, `CAMERA_ROTATE`, `CAMERA_CROP`. Rotate so the robot is at the bottom of the image. Run `uv run python -m app.tools.camera_check` to find the index.

Then use **Test vision** on each model card. It sends a red square and checks that the returned model matches the requested one.

## Graded evaluations (PrismBench)

The **Run** page runs the benchmark: pick a model and press **Run eval**. Scoring uses the deterministic grader in `backend/grading/`, copied verbatim from the supplied package. **Leaderboard** compares every model you've run.

| Evaluation | Instructions | Optimal actions | Max |
|---|---:|---:|---:|
| Basic Causal Reasoning | 1 | 1 | 25 |
| Spatial Reasoning | 2 | 2 | 25 |
| Memory | 3 | 3 | 25 |
| Adaptive Reasoning | 3 | 3 | 25 |

Each evaluation scores four metrics, using the grader's formulas unchanged: State Understanding /5, Reasoning & Planning /5, Action Execution /10 and Goal Completion /5. A model gets a total out of 100 once all four are complete.

### Running the benchmark
1. On **Run**, choose a model. Set the cups as shown for Basic Causal Reasoning (A top-left, B top-right, C bottom-left, D bottom-right), then press **Run eval**. Pressing it confirms the setup.
2. The four evaluations run in order. After each one the run **pauses**. Reset the cups to the layout shown for the next evaluation and press **Resume eval**. With the simulated robot, the simulator is also reset automatically.
3. Grades appear on the same page as they come in. For each evaluation you see:
   - the starting photo,
   - for each instruction: the model-reported state compared with ground truth, the proposed plan and the actual action trace,
   - the four metrics and the score out of 25,
   - physical verification, human review and the full model transcript.
4. If an evaluation fails (model API error, robot failure, turn limit), the run still moves on to the next evaluation after the pause. **Stop eval** ends the whole run. A pour that has already started always finishes.

### Protocol (identical for every model)
The system prompt is `backend/prompts/eval_system_prompt.md`. Its version hash is stored with every run. It contains no color-mixing rules. For each evaluation, the conversation goes:

1. A fresh conversation starts with the system prompt.
2. The first instruction is sent together with the **only** photo of the evaluation. Cups are named A–D, as everywhere else in the app.
3. The model replies with `{"state", "feasible", "plan"}`. The reply is saved before anything moves.
4. A fixed message tells the model to execute.
5. The model sends **one action per reply**: `pour` (with source and destination letters), `finish`, `skip` or `declare_infeasible`. Each action is validated with the grader's own `parse_action` and passed to the existing robot adapter. The model then receives an execution confirmation.
6. This continues until a terminal action, or until `EVAL_MAX_ACTION_TURNS` (default 8) is reached.
7. The next instruction is sent as text only.

The model only ever receives instruction texts, the fixed execute message, and confirmations (`executed`, `failed` or `rejected`). It never receives cup contents, the answer key, grades or other feedback. Tests enforce this.

The model and operator use cups A–D. The grader uses cups 1–4, and the app converts between them internally: A=1 (top-left), B=2 (top-right), C=3 (bottom-left), D=4 (bottom-right).

### Symbolic vs verified
- **Symbolic** (default): the grader replays the confirmed action log. This measures command-level behavior. It is not proof of physical success.
- **Verified:** needs independent cup states for every instruction, from one of two sources:
  - **human review labels** (these take precedence),
  - **the simulator's own volume-based readout** (sim mode only).

  If these disagree with the replay, the run is flagged as a **discrepancy** and is not reported as verified. On hardware, a run stays unverified until someone labels it.
- **Agreement:** grader-human agreement = matching labels / total reviewed labels × 100. The labels compared are the initial cups, the cups after each instruction, and the goal verdicts.

### Leaderboard and exports
- Only completed runs count. Repeated runs of an evaluation are averaged as trials.
- A model gets a total out of 100 only when all four evaluations are complete. Until then it is shown as *incomplete* with a partial sum, and missing evaluations are never shown as zero.
- Latency and timing are shown as supplementary figures and are not part of the score.
- Downloads: leaderboard CSV, results JSON, runs CSV, raw traces JSON, and a trace for each run. They are also available from `/api/evals/export/*`.

### Reproducing scores (no API credits, no hardware)
```bash
make reproduce                                              # from the local database
make reproduce TRACES=/abs/path/prismbench-traces.json      # from a downloaded export
make reproduce MODE=verified
```
This command:
- regrades every trace with `grading/grader_common.py`,
- rebuilds the leaderboard and writes it to `backend/data/reproduced/`,
- exits non-zero if any stored grade differs from the reproduced one.

It also writes `model_logs/*.json` in the supplied `example_model.json` format, so you can cross-check the results with the original CLI: `python3 backend/grading/grade_all.py backend/data/reproduced/model_logs/*.json`.

### Known limitations and assumptions
- **Mixing model:** the grader uses idealized, symbolic color mixing (for example, black dominates and clear water adds no pigment). Calibrate it against real dyes before trusting physical results.
- **Strict grading:** the grader is deliberately strict. Any rejected or invalid action attempt within an instruction makes that instruction's goal fail, and its trailing `finish` is then counted as an attempt. Reported state labels must exactly match the allowed vocabulary (`clear`, not `clear water`).
- **Fixed targets:** the reference targets are fixed. After an earlier mistake, later instructions still target the intended cups, as the grader specifies.
- **Robot failures end that evaluation:** a failed robot motion ends the current evaluation, because the arm's state is uncertain. It is marked failed and shows as incomplete on the leaderboard. After you reset the cups and press Resume eval, the next evaluation runs.
- **Rejected actions do not move the arm:** a rejected action (malformed input, or cups outside 1–4) is logged and counted, but the arm does not move.
- **Pours from empty cups run:** a pour from an empty cup is executed physically so that cup state is not leaked to the model. The grader treats it as an illegal pour.
- **Verified mode on hardware needs labels:** there is no automatic color measurement, so verified mode on hardware relies on human labels. The state before instruction n+1 is assumed to equal the state after instruction n.
- **Fake model:** the dev "Fake VLM" reads the simulator instead of the image. It exercises the pipeline and is not a baseline.
- **Hardware preflight:** hardware runs are refused if the robot reports a problem (for example, a serial port or trajectory folder is missing; see `config/robot.yaml`).
- **History:** History still lists benchmarks from the old single-prompt Run flow, which has been replaced by Run eval. Those benchmarks are not graded by PrismBench.

## Robot motions

1. Record the 12 directed pours as LeRobot episodes. Every episode should start and end at the same rest pose, out of the camera's view.
2. In `backend/config/robot.yaml`, fill in the motion→episode map plus `port`, `robot_id`, `dataset_repo_id` and `replay_bin`.
3. Test each motion with empty cups: `uv run python -m app.tools.robot_test A_to_B`. Use `--list` to see all motions, or `--dry-run` to print the command without running it.

## Plug-in points

| What | Where |
|---|---|
| Command language | `backend/app/robot/commands.py` (spec text is injected into the system prompt) |
| Graded evals | `backend/app/evals/` (runner, protocol, grader bridge, leaderboard), grader in `backend/grading/` |
| Eval system prompt | `backend/prompts/eval_system_prompt.md` |
| Evaluator | implement `Evaluator` in `backend/app/eval/`, register it, set `EVALUATOR=` in `.env`; then **Re-run eval** on old benchmarks |
| System prompt | `backend/prompts/system_prompt.md` |
| Models / routes | `backend/config/models.yaml` |

Data is stored in `backend/data/`: `prism.db` plus the images. Each benchmark can be exported as a `.zip` containing `payload.json` and its images.
