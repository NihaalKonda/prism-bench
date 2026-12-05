.PHONY: setup backend frontend dev sim test build serve

# Install backend (uv) and frontend (npm) dependencies.
setup:
	cd backend && uv sync
	cd frontend && npm install

backend:
	cd backend && uv run uvicorn app.main:app --reload --port 8000

frontend:
	cd frontend && npm run dev

# Backend on :8000 and frontend on :5173. Ctrl+C stops both.
dev:
	@trap 'kill 0' INT TERM EXIT; \
	(cd backend && uv run uvicorn app.main:app --reload --port 8000) & \
	(cd frontend && npm run dev) & \
	wait

# Same as dev, with the simulated camera + robot and the fake VLM: no hardware or API keys needed.
sim:
	@DEV_MODE=1 CAMERA_MODE=sim ROBOT_MODE=sim $(MAKE) dev

test:
	cd backend && uv run pytest -q

build:
	cd frontend && npm run build

# One process for demos: FastAPI serves the built frontend at http://localhost:8000
serve: build
	cd backend && uv run uvicorn app.main:app --port 8000
