.PHONY: setup backend frontend dev sim test grader-test reproduce build serve

# Install backend (uv) and frontend (npm) dependencies.
setup:
	cd backend && uv sync
	cd frontend && npm install

backend:
	cd backend && uv run uvicorn app.main:app --reload --timeout-graceful-shutdown 3 --port 8000

frontend:
	cd frontend && npm run dev

# Backend on :8000 and frontend on :5173. Ctrl+C stops both.
dev:
	@trap 'kill 0' INT TERM EXIT; \
	(cd backend && uv run uvicorn app.main:app --reload --timeout-graceful-shutdown 3 --port 8000) & \
	(cd frontend && npm run dev) & \
	wait

# Same as dev, with the simulated camera + robot and the fake VLM: no hardware or API keys needed.
sim:
	@DEV_MODE=1 CAMERA_MODE=sim ROBOT_MODE=sim $(MAKE) dev

# Backend tests, the supplied grader unit tests (backend/grading) and the eval integration tests.
test:
	cd backend && uv run pytest -q

# Only the supplied grader's own unit tests, exactly as shipped (stdlib only).
grader-test:
	cd backend/grading && python3 -m unittest -v

# Regrade every saved evaluation trace and rebuild the leaderboard offline (no API calls, no robot).
# Reads the local database, or a downloaded export: make reproduce TRACES=/abs/path/prismbench-traces.json
reproduce:
	cd backend && uv run python -m app.tools.reproduce $(TRACES) $(if $(MODE),--mode $(MODE))

build:
	cd frontend && npm run build

# One process for demos: FastAPI serves the built frontend at http://localhost:8000
serve: build
	cd backend && uv run uvicorn app.main:app --port 8000
