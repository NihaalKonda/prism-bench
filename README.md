# Prism Bench

Benchmark of VLM judgement: a VLM sees one overhead photo of a 2x2 cup grid plus an operator prompt, and plans pours that an SO101 arm replays.

## Run

```bash
make setup   # uv sync (backend) + npm install (frontend)
make sim     # no hardware, no API keys: sim camera/robot + "Fake VLM (dev)"
make dev     # real camera + robot (needs backend/.env, see below)
make test    # backend tests
```

Open http://localhost:5173. Alternatively, run `make build` and then `make backend`, and use http://localhost:8000.

## Configure

Copy `backend/.env.example` to `backend/.env` and fill in:

- **Vercel AI Gateway** (Fable 5.2, GPT-6.2 Astra, Gemini 4 Neon): `AI_GATEWAY_API_KEY`.
- **Modal** (Kimi K3.1 Pro, GLM-5.4): `MODAL_KIMI_BASE_URL`, `MODAL_KIMI_API_KEY`, `MODAL_KIMI_MODEL` and the matching `MODAL_GLM_*` variables.
- **Camera**: `CAMERA_INDEX`, `CAMERA_ROTATE`, `CAMERA_CROP`. Rotate so the robot is at the bottom of the image. Run `uv run python -m app.tools.camera_check` to find the index.

Then use **Test vision** on each model card. It sends a red square and checks that the returned model matches the requested one.

## Robot motions

1. Record the 12 directed pours as LeRobot episodes. Every episode should start and end at the same rest pose, out of the camera's view.
2. In `backend/config/robot.yaml`, fill in the motion→episode map plus `port`, `robot_id`, `dataset_repo_id` and `replay_bin`.
3. Test each motion with empty cups: `uv run python -m app.tools.robot_test pour_00_10`. Use `--list` to see all motions, or `--dry-run` to print the command without running it.

## Plug-in points

| What | Where |
|---|---|
| Command language | `backend/app/robot/commands.py` (spec text is injected into the system prompt) |
| Evaluator | implement `Evaluator` in `backend/app/eval/`, register it, set `EVALUATOR=` in `.env`; then **Re-run eval** on old benchmarks |
| System prompt | `backend/prompts/system_prompt.md` |
| Models / routes | `backend/config/models.yaml` |

Data is stored in `backend/data/`: `prism.db` plus the images. Each benchmark can be exported as a `.zip` containing `payload.json` and its images.
