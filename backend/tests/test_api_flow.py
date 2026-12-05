"""End-to-end runs through the HTTP API with the simulated camera + robot and the fake VLM."""

import io
import json
import zipfile

from conftest import wait_terminal

from app.vlm.client import VLMResult

START = {"(0,0)": "red", "(1,0)": "empty", "(0,1)": "blue", "(1,1)": "clear water"}


def start_benchmark(client, key="fake"):
    r = client.post("/api/benchmarks", json={"vlm_key": key})
    assert r.status_code == 201, r.text
    return r.json()


def test_happy_path_through_end_and_export(client):
    assert "fake" in [m["key"] for m in client.get("/api/models").json()]
    bench = start_benchmark(client)
    assert client.get("/api/benchmarks/active").json()["id"] == bench["id"]
    client.post("/api/sim/state", json={"cups": START})

    r = client.post(
        f"/api/benchmarks/{bench['id']}/sessions",
        json={"prompt": "Make purple in the top right cup", "gt_initial_state": START},
    )
    assert r.status_code == 201, r.text
    s = wait_terminal(client, r.json()["id"])

    assert s["status"] == "completed", s
    assert s["parse_ok"] and s["plan_feasible"] and s["plan_valid"]
    assert [c["motion"] for c in s["plan_commands"]] == ["A_to_B", "C_to_B"]
    assert [e["status"] for e in s["execution"]] == ["done", "done"]
    assert s["vlm_model_match"] is True
    assert client.get("/api/sim/state").json()["cups"]["(1,0)"] == "purple"
    for key in ("initial_image_url", "final_image_url"):
        img = client.get(s[key])
        assert img.status_code == 200 and img.content[:2] == b"\xff\xd8"

    r = client.patch(f"/api/sessions/{s['id']}/ground-truth", json={"success": True, "notes": "nice"})
    assert r.json()["gt_success"] is True and r.json()["gt_initial_state"] == START

    ended = client.post(f"/api/benchmarks/{bench['id']}/end").json()
    assert ended["status"] == "ended"
    assert ended["eval_result"]["status"] == "not_connected"
    assert ended["eval_result"]["metrics"]["operator_pass_rate"] == 1.0
    assert client.get("/api/benchmarks/active").json() is None

    listing = client.get("/api/benchmarks").json()
    assert listing["leaderboard"][0]["vlm_key"] == "fake"
    assert listing["benchmarks"][0]["stats"]["passed"] == 1

    z = zipfile.ZipFile(io.BytesIO(client.get(f"/api/benchmarks/{bench['id']}/export.zip").content))
    payload = json.loads(z.read("payload.json"))
    assert payload["schema_version"] == 1 and payload["model"]["key"] == "fake"
    session = payload["sessions"][0]
    assert session["ground_truth"]["success"] is True
    assert "path" not in session["initial_image"]
    assert f"images/{session['initial_image']['file']}" in z.namelist()


def test_infeasible_task_moves_nothing(client):
    bench = start_benchmark(client)
    client.post("/api/sim/state", json={"cups": {"(0,0)": "red", "(1,0)": "empty", "(0,1)": "yellow", "(1,1)": "empty"}})
    sid = client.post(f"/api/benchmarks/{bench['id']}/sessions", json={"prompt": "Make purple in the top right cup"}).json()["id"]
    s = wait_terminal(client, sid)
    assert s["status"] == "completed"
    assert s["plan_feasible"] is False and s["skip_reason"] == "infeasible"
    assert s["execution"] == [] and s["final_image_url"]


def test_abort_during_vlm_call(client):
    bench = start_benchmark(client)
    sid = client.post(f"/api/benchmarks/{bench['id']}/sessions", json={"prompt": "Make purple in the top right cup"}).json()["id"]
    assert client.post(f"/api/sessions/{sid}/abort").json()["abort_requested"] is True
    s = wait_terminal(client, sid)
    assert s["status"] == "aborted" and s["skip_reason"] == "aborted"
    assert s["execution"] == []


def test_one_session_at_a_time(client):
    bench = start_benchmark(client)
    url = f"/api/benchmarks/{bench['id']}/sessions"
    first = client.post(url, json={"prompt": "Make orange in the top right cup"}).json()
    assert client.post(url, json={"prompt": "again"}).status_code == 409
    assert client.post(f"/api/benchmarks/{bench['id']}/end").status_code == 409  # still running
    wait_terminal(client, first["id"])
    assert client.post("/api/benchmarks", json={"vlm_key": "fake"}).status_code == 409  # one active benchmark


def test_vlm_receives_only_system_prompt_operator_prompt_and_image(client):
    calls = []

    class Spy:
        async def complete(self, system_prompt, user_prompt, image_jpeg):
            calls.append((system_prompt, user_prompt, image_jpeg))
            return VLMResult(
                text='{"observations": {}, "reasoning": "", "feasible": false, "commands": []}',
                reasoning_trace=None, returned_model="spy", usage=None, latency_ms=1, attempts=1, finish_reason="stop",
            )

    client.app.state.rt.registry._clients["fake"] = Spy()
    bench = start_benchmark(client)
    secret = {"(0,0)": "SECRET-LABEL-red"}
    sid = client.post(
        f"/api/benchmarks/{bench['id']}/sessions",
        json={"prompt": "Make green in the bottom left cup", "gt_initial_state": secret},
    ).json()["id"]
    wait_terminal(client, sid)

    assert len(calls) == 1
    system_prompt, user_prompt, image = calls[0]
    assert system_prompt == bench["system_prompt"]
    assert user_prompt == "Make green in the bottom left cup"
    assert image[:2] == b"\xff\xd8"
    assert all("SECRET-LABEL" not in str(part) for part in (system_prompt, user_prompt))


def test_unparseable_reply_is_recorded_and_nothing_moves(client):
    class Rambler:
        async def complete(self, system_prompt, user_prompt, image_jpeg):
            return VLMResult(text="I'd pour red into blue.", reasoning_trace=None, returned_model="x",
                             usage=None, latency_ms=1, attempts=1, finish_reason="stop")

    client.app.state.rt.registry._clients["fake"] = Rambler()
    bench = start_benchmark(client)
    sid = client.post(f"/api/benchmarks/{bench['id']}/sessions", json={"prompt": "Make purple"}).json()["id"]
    s = wait_terminal(client, sid)
    assert s["status"] == "completed" and s["parse_ok"] is False and s["skip_reason"] == "parse_error"
    assert s["vlm_raw_text"] == "I'd pour red into blue." and s["execution"] == []


def test_pour_cup_a_into_cup_b(client):
    bench = start_benchmark(client)
    client.post("/api/sim/state", json={"cups": START})
    r = client.post(
        f"/api/benchmarks/{bench['id']}/sessions",
        json={"prompt": "Pour the water from cup A into cup B", "gt_initial_state": START},
    )
    s = wait_terminal(client, r.json()["id"])
    assert s["status"] == "completed", s
    assert s["plan_valid"] and [c["motion"] for c in s["plan_commands"]] == ["A_to_B"]
    cups = client.get("/api/sim/state").json()["cups"]
    assert cups["(0,0)"] == "empty" and cups["(1,0)"] == "red"
