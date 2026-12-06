import time

import pytest
from fastapi.testclient import TestClient

TERMINAL = {"completed", "failed", "aborted"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    """The full app in sim mode with fast timings and a throwaway data directory."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("DEV_MODE", "1")
    monkeypatch.setenv("CAMERA_MODE", "sim")
    monkeypatch.setenv("ROBOT_MODE", "sim")
    monkeypatch.setenv("SIM_MOTION_SECONDS", "0.05")
    monkeypatch.setenv("SETTLE_SECONDS", "0")
    monkeypatch.setenv("FAKE_VLM_LATENCY_S", "0.3")
    monkeypatch.setenv("EVALUATOR", "placeholder")
    monkeypatch.setenv("FRONTEND_DIST", str(tmp_path / "no-dist"))
    from app.settings import get_settings

    get_settings.cache_clear()
    from app.main import create_app

    with TestClient(create_app()) as c:
        yield c
    get_settings.cache_clear()


def wait_terminal(client: TestClient, session_id: str, timeout: float = 15) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        s = client.get(f"/api/sessions/{session_id}").json()
        if s["status"] in TERMINAL:
            return s
        time.sleep(0.05)
    raise AssertionError(f"session {session_id} did not finish: {s['status']}")


EVAL_TERMINAL = {"completed", "failed", "aborted"}


def wait_runs(client: TestClient, run_ids: list[str], timeout: float = 30, resume: bool = True) -> list[dict]:
    """Waits for every run to finish, pressing Resume eval whenever the suite pauses between evaluations."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        runs = [client.get(f"/api/evals/runs/{rid}").json() for rid in run_ids]
        if all(r["status"] in EVAL_TERMINAL for r in runs):
            return runs
        if resume:
            for r in runs:
                if r["status"] == "awaiting_setup":
                    client.post(f"/api/evals/runs/{r['id']}/setup-confirmed")
        time.sleep(0.05)
    raise AssertionError(f"eval runs did not finish: {[r['status'] for r in runs]}")


@pytest.fixture
def eval_client(tmp_path, monkeypatch):
    """Sim mode with no motion delay, plus a second model (Claude via the gateway) made 'ready'
    with a dummy key so sessions across models can be compared. Its client is always replaced
    by a scripted stand-in in tests; no network call is ever made."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("DEV_MODE", "1")
    monkeypatch.setenv("CAMERA_MODE", "sim")
    monkeypatch.setenv("ROBOT_MODE", "sim")
    monkeypatch.setenv("SIM_MOTION_SECONDS", "0")
    monkeypatch.setenv("SETTLE_SECONDS", "0")
    monkeypatch.setenv("FAKE_VLM_LATENCY_S", "0")
    monkeypatch.setenv("EVAL_MAX_ACTION_TURNS", "5")
    monkeypatch.setenv("AI_GATEWAY_API_KEY", "test-not-a-real-key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-not-a-real-key")
    monkeypatch.setenv("FRONTEND_DIST", str(tmp_path / "no-dist"))
    from app.settings import get_settings

    get_settings.cache_clear()
    from app.main import create_app

    with TestClient(create_app()) as c:
        yield c
    get_settings.cache_clear()
