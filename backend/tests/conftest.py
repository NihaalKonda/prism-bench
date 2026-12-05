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
