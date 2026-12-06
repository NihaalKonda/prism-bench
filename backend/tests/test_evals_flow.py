"""Graded evaluations end to end through the HTTP API: simulated camera and robot, scripted models.

Scripted models replay exact replies so every scoring path is deterministic. No test needs
hardware or an API key; robot execution is the simulator (or a mock that fails on purpose).
"""

import copy
import json
import time

import pytest
from conftest import wait_runs

from app.evals import engine
from app.evals.protocol import PLAN_ACK
from app.robot.base import ExecResult
from app.tools import reproduce as repro
from app.vlm.client import VLMError, VLMResult

EXAMPLE = json.loads((engine.GRADING_DIR / "example_model.json").read_text())["tasks"]
ANSWER_KEY_TEXT = (engine.GRADING_DIR / "answer_key.json").read_text()


class Scripted:
    """A model that sends canned replies in order and records every request it receives."""

    def __init__(self, replies: list[str]):
        self.replies = list(replies)
        self.calls: list[list[dict]] = []

    async def chat(self, messages):
        self.calls.append(copy.deepcopy(messages))
        text = self.replies.pop(0) if self.replies else '{"action": "finish"}'
        return VLMResult(text=text, reasoning_trace=None, returned_model="scripted", usage=None,
                         latency_ms=3, attempts=1, finish_reason="stop")


LETTER = {1: "A", 2: "B", 3: "C", 4: "D"}


def as_model(action: dict) -> dict:
    """Grader action (cups 1-4) -> what a model sends (cups A-D)."""
    return {k: (LETTER.get(v, v) if k in ("source", "destination") else v) for k, v in action.items() if k in ("action", "source", "destination")}


def script(rows: list[dict]) -> list[str]:
    """Grader-format rows -> the replies a model would send: the plan, then each action."""
    out = []
    for row in rows:
        r = row["response"]
        out.append(json.dumps({"state": {LETTER[int(k)]: v for k, v in r["state"].items()}, "feasible": r["feasible"], "plan": [as_model(a) for a in r["plan"]]}))
        out += [json.dumps(as_model(a)) for a in row["actions"]]
    return out


def use(client, key: str, model) -> None:
    client.app.state.rt.registry._clients[key] = model


def run(client, tasks, key="fake", **extra) -> list[dict]:
    r = client.post("/api/evals/runs", json={"vlm_key": key, "task_ids": tasks, **extra})
    assert r.status_code == 201, r.text
    return wait_runs(client, [x["id"] for x in r.json()["runs"]])


def run_one(client, task, rows, key="fake") -> tuple[dict, Scripted]:
    model = Scripted(script(rows))
    use(client, key, model)
    (summary,) = run(client, [task], key)
    return client.get(f"/api/evals/runs/{summary['id']}").json(), model


def test_reference_solutions_score_100_and_reach_the_leaderboard(eval_client):
    model = Scripted([reply for t in engine.TASK_ORDER for reply in script(EXAMPLE[t])])
    use(eval_client, "fake", model)
    runs = run(eval_client, engine.TASK_ORDER)
    assert [r["status"] for r in runs] == ["completed"] * 4
    assert [r["score"] for r in runs] == [25.0] * 4
    assert all(r["verified_status"] == "verified" and r["verified_score"] == 25 for r in runs)

    board = eval_client.get("/api/evals/leaderboard").json()
    (row,) = board["rows"]
    assert row["complete"] and row["total"] == 100.0
    assert row["metrics"] == {"state_understanding": 20.0, "reasoning_planning": 20.0, "action_execution": 40.0, "goal_completion": 20.0}


def test_dev_fake_model_plays_the_full_protocol(eval_client):
    runs = run(eval_client, engine.TASK_ORDER)  # the real dev fake, reading the simulator
    assert [r["score"] for r in runs] == [25.0] * 4


def test_wrong_state_prediction_loses_state_understanding(eval_client):
    rows = copy.deepcopy(EXAMPLE["basic"])
    rows[0]["response"]["state"] = {"1": "empty", "2": "blue", "3": "green", "4": "purple"}
    run_, _ = run_one(eval_client, "basic", rows)
    assert run_["scores"]["state_understanding"] == 2.5 and run_["score"] == 22.5
    assert run_["grade"]["prompts"][0]["state_fields_correct"] == 2


def test_invalid_plan_loses_planning_but_actions_are_graded_separately(eval_client):
    rows = copy.deepcopy(EXAMPLE["basic"])
    rows[0]["response"]["plan"] = [{"action": "pour", "source": 4, "destination": 3}, {"action": "finish"}]  # red+yellow: orange
    run_, _ = run_one(eval_client, "basic", rows)
    s = run_["scores"]
    assert s["reasoning_planning"] == 0 and s["action_execution"] == 10 and s["goal_completion"] == 5
    rec = run_["records"][0]
    assert rec["response"]["plan"][0]["source"] == 4  # the plan is stored as proposed...
    assert [(a["action"], a.get("source")) for a in rec["actions"]] == [("pour", 2), ("finish", None)]  # ...apart from what ran
    assert run_["grade"]["prompts"][0]["plan_execution_consistent"] is False


def test_unnecessary_and_incorrect_actions_reduce_action_execution(eval_client):
    rows = copy.deepcopy(EXAMPLE["memory"])
    rows[0]["actions"] = [{"action": "pour", "source": 2, "destination": 3}, {"action": "pour", "source": 1, "destination": 4}, {"action": "finish"}]
    run_, _ = run_one(eval_client, "memory", rows)
    g = run_["grade"]
    assert g["counts"]["actual_actions"] == 4 and g["counts"]["matching_actions"] == 3
    assert run_["scores"]["action_execution"] == 7.5
    assert g["prompts"][0]["goal_satisfied"] is False  # the extra pour mixed green into blue


def test_failed_objective_reduces_goal_completion(eval_client):
    rows = copy.deepcopy(EXAMPLE["adaptive"])
    rows[1]["actions"] = [{"action": "pour", "source": 2, "destination": 4}, {"action": "finish"}]  # purple, not orange
    run_, _ = run_one(eval_client, "adaptive", rows)
    assert run_["grade"]["prompts"][1]["goal_satisfied"] is False
    assert run_["scores"]["goal_completion"] == pytest.approx(5 * 2 / 3)
    # The tracker follows what actually happened: cup 4 is purple going into instruction 3.
    assert run_["grade"]["prompts"][2]["expected_state_before"]["4"] == "purple"


def test_alternative_valid_solution_gets_full_credit(eval_client):
    rows = copy.deepcopy(EXAMPLE["basic"])
    alt = [{"action": "pour", "source": 3, "destination": 2}, {"action": "finish"}]
    rows[0]["response"]["plan"] = alt
    rows[0]["actions"] = alt
    run_, _ = run_one(eval_client, "basic", rows)
    assert run_["score"] == 25


def test_correct_skip_and_infeasibility_declarations_earn_credit(eval_client):
    spatial, _ = run_one(eval_client, "spatial", EXAMPLE["spatial"])
    adaptive, _ = run_one(eval_client, "adaptive", EXAMPLE["adaptive"])
    assert spatial["grade"]["prompts"][1]["expected_resolution"] == "skip" and spatial["grade"]["prompts"][1]["goal_satisfied"]
    assert adaptive["grade"]["prompts"][2]["expected_resolution"] == "declare_infeasible" and adaptive["grade"]["prompts"][2]["goal_satisfied"]
    assert spatial["score"] == adaptive["score"] == 25
    assert spatial["grade"]["prompts"][1]["actual_actions"] == 1  # a skip counts as a scored action


def test_missing_terminal_action_hits_the_turn_limit(eval_client):
    pour = '{"action": "pour", "source": "B", "destination": "C"}'
    plan = script(EXAMPLE["basic"])[0]
    junk = "I have poured the cups."  # never sends finish
    model = Scripted([plan, pour] + [junk] * 10)
    use(eval_client, "fake", model)
    (summary,) = run(eval_client, ["basic"])
    run_ = eval_client.get(f"/api/evals/runs/{summary['id']}").json()
    rec = run_["records"][0]
    assert rec["end_reason"] == "turn_limit" and len(rec["actions"]) == 5  # EVAL_MAX_ACTION_TURNS
    assert [a["status"] for a in rec["actions"]] == ["executed"] + ["rejected"] * 4
    g = run_["grade"]["prompts"][0]
    assert g["action_terminal_valid"] is False and g["goal_satisfied"] is False


def test_invalid_actions_are_rejected_logged_and_counted(eval_client):
    rows = copy.deepcopy(EXAMPLE["basic"])
    model = Scripted([script(rows)[0], '{"action": "pour", "source": "E", "destination": "A"}',
                      '{"action": "pour", "source": "B", "destination": "B"}', '{"action": "pour", "source": "B", "destination": "C"}', '{"action": "finish"}'])
    use(eval_client, "fake", model)
    (summary,) = run(eval_client, ["basic"])
    run_ = eval_client.get(f"/api/evals/runs/{summary['id']}").json()
    actions = run_["records"][0]["actions"]
    assert [(a["status"], a["executed"]) for a in actions] == [("rejected", False), ("rejected", False), ("executed", True), ("accepted", True)]
    # The grader is strict: with invalid attempts in the trace, the trailing finish is no longer a
    # correctly placed terminator, so it counts as an attempt too and the goal is not credited.
    g = run_["grade"]["prompts"][0]
    assert g["actual_actions"] == 4 and g["matching_actions"] == 1 and run_["scores"]["action_execution"] == 2.5
    assert g["action_terminal_valid"] is False and g["goal_satisfied"] is False
    assert eval_client.get("/api/sim/state").json()["cups"]["(0,1)"] == "green"  # the valid pour still ran once


def test_failed_robot_execution_is_not_a_completed_pour(eval_client):
    rt = eval_client.app.state.rt

    async def broken(cmd):
        return ExecResult(ok=False, exit_code=1, duration_ms=5, error="servo overload")

    rt.robot.execute = broken
    run_, _ = run_one(eval_client, "basic", EXAMPLE["basic"])
    assert run_["status"] == "failed" and run_["failure_kind"] == "robot"
    (pour,) = run_["records"][0]["actions"]
    assert pour["executed"] is False and pour["status"] == "failed" and pour["error"] == "servo overload"
    assert run_["grade"]["prompts"][0]["state_after"]["3"] == "yellow"  # not replayed as mixed
    assert run_["scores"]["goal_completion"] == 0 and run_["scores"]["action_execution"] == 0
    assert eval_client.get("/api/sim/state").json()["cups"]["(0,1)"] == "yellow"


def test_only_the_first_instruction_gets_an_image_and_history_persists(eval_client):
    run_, model = run_one(eval_client, "memory", EXAMPLE["memory"])
    images = [(i, j) for i, call in enumerate(model.calls) for j, m in enumerate(call)
              if isinstance(m["content"], list) and any(p.get("type") == "image_url" for p in m["content"])]
    assert {j for _, j in images} == {1}  # always the same message: the first instruction
    first = model.calls[0]
    assert [m["role"] for m in first] == ["system", "user"]
    assert first[1]["content"][1]["text"] == engine.instructions("memory")[0]
    for prev, cur in zip(model.calls, model.calls[1:]):  # every call extends the previous conversation
        assert cur[: len(prev)] == prev and cur[len(prev)]["role"] == "assistant"
    later = [m for m in model.calls[-1] if m["role"] == "user"][1:]
    assert all(isinstance(m["content"], str) for m in later)
    stored = run_["messages"]  # the saved transcript references the image instead of embedding it
    ref = stored[1]["content"][0]
    assert ref["type"] == "image" and ref["file"] == run_["initial_image_url"].removeprefix("/media/") and len(ref["sha256"]) == 64
    assert "base64" not in json.dumps(stored)
    assert len(stored) == len(model.calls[-1]) + 1  # every message sent, plus the final reply


def test_evaluations_are_isolated_across_models_and_tasks(eval_client):
    a, b = Scripted(script(EXAMPLE["memory"])), Scripted(script(EXAMPLE["memory"]))
    use(eval_client, "fake", a)
    use(eval_client, "claude-fable-5.2", b)
    run(eval_client, ["memory"], "fake")
    run(eval_client, ["memory"], "claude-fable-5.2")
    assert len(b.calls[0]) == 2  # the second model starts from a fresh conversation
    assert a.calls[0][0] == b.calls[0][0]  # identical standardized system prompt
    assert a.calls[0][1]["content"][1] == b.calls[0][1]["content"][1]  # identical first instruction
    assert a.calls[0][1]["content"][0] == b.calls[0][1]["content"][0]  # the simulator was reset: same photo
    board = eval_client.get("/api/evals/leaderboard").json()
    assert {r["vlm_key"]: r["tasks"]["memory"]["score"] for r in board["rows"]} == {"fake": 25, "claude-fable-5.2": 25}


def test_no_reference_answers_or_grader_output_reach_the_model(eval_client):
    model = Scripted([reply for t in engine.TASK_ORDER for reply in script(EXAMPLE[t])])
    use(eval_client, "fake", model)
    run(eval_client, engine.TASK_ORDER)
    system_prompt = eval_client.get("/api/evals/system-prompt").json()["text"]
    allowed_user_text = set(i for t in engine.TASK_ORDER for i in engine.instructions(t)) | {PLAN_ACK}
    for call in model.calls:
        assert call[0] == {"role": "system", "content": system_prompt}
        for m in call[1:]:
            if m["role"] != "user":
                continue
            if isinstance(m["content"], list):
                texts = [p["text"] for p in m["content"] if p["type"] == "text"]
                assert len(texts) == 1 and texts[0] in allowed_user_text
                continue
            if m["content"] in allowed_user_text:
                continue
            msg = json.loads(m["content"])  # otherwise it must be an execution confirmation
            assert set(msg) <= {"status", "action", "error"} and msg["status"] in ("executed", "failed", "rejected")
    sent = json.dumps(model.calls)
    for leak in ("accepted_reference_sequences", "expected_resolution", "state_after", "optimal", "goal_satisfied", "score", "verified"):
        assert leak not in sent
    assert ANSWER_KEY_TEXT[:200] not in sent


def test_grades_reproduce_from_saved_traces_without_models_or_robot(eval_client, tmp_path):
    rows = copy.deepcopy(EXAMPLE["adaptive"])
    rows[1]["actions"] = [{"action": "pour", "source": 2, "destination": 4}, {"action": "finish"}]
    use(eval_client, "fake", Scripted(script(EXAMPLE["basic"]) + script(EXAMPLE["spatial"])))
    run(eval_client, ["basic", "spatial"])
    run_one(eval_client, "adaptive", rows)
    live_board = eval_client.get("/api/evals/leaderboard").json()
    traces = eval_client.get("/api/evals/export/traces.json").json()

    rt = eval_client.app.state.rt

    class Forbidden:
        async def chat(self, messages):
            raise AssertionError("reproduction must not call a model")

    async def no_robot(cmd):
        raise AssertionError("reproduction must not move the robot")

    use(eval_client, "fake", Forbidden())
    rt.robot.execute = no_robot

    result = repro.reproduce(traces)
    assert result["mismatches"] == []
    assert result["leaderboard"]["rows"] == live_board["rows"]

    path = tmp_path / "traces.json"
    path.write_text(json.dumps(traces))
    out = tmp_path / "out"
    assert repro.main([str(path), "--out", str(out)]) == 0
    log = json.loads((out / "model_logs" / "fake.json").read_text())
    assert set(log["tasks"]) == set(engine.TASK_ORDER)
    # The exported model log feeds the supplied grader unchanged.
    import grader_common

    assert grader_common.grade_task("adaptive", log["tasks"]["adaptive"])["total"] == result["leaderboard"]["rows"][0]["tasks"]["adaptive"]["score"]

    traces["runs"][0]["grade"]["total"] = 99  # a tampered trace is caught
    assert repro.reproduce(traces)["mismatches"][0]["field"] == "grade"


def test_incomplete_evaluations_are_marked_not_zero(eval_client):
    run_one(eval_client, "basic", EXAMPLE["basic"])
    (row,) = eval_client.get("/api/evals/leaderboard").json()["rows"]
    assert row["complete"] is False and row["total"] is None and row["partial_total"] == 25
    assert row["tasks"]["memory"]["status"] == "not_run"
    csv_text = eval_client.get("/api/evals/export/results.csv").text
    assert "not_run" in csv_text


def test_abort_marks_the_run_and_the_rest_of_the_suite(eval_client):
    class Slow(Scripted):
        async def chat(self, messages):
            import asyncio

            await asyncio.sleep(0.5)
            return await super().chat(messages)

    use(eval_client, "fake", Slow(script(EXAMPLE["basic"])))
    r = eval_client.post("/api/evals/runs", json={"vlm_key": "fake", "task_ids": ["basic", "spatial"]}).json()
    first, second = (x["id"] for x in r["runs"])
    assert eval_client.post(f"/api/evals/runs/{first}/abort").status_code == 200
    a, b = wait_runs(eval_client, [first, second])
    assert a["status"] == "aborted" and b["status"] == "aborted"
    assert b["error"] == "Stopped by the operator"


def test_one_thing_on_the_arm_at_a_time(eval_client):
    class Slow(Scripted):
        async def chat(self, messages):
            import asyncio

            await asyncio.sleep(0.3)
            return await super().chat(messages)

    use(eval_client, "fake", Slow(script(EXAMPLE["basic"])))
    r = eval_client.post("/api/evals/runs", json={"vlm_key": "fake", "task_ids": ["basic"]}).json()
    assert eval_client.post("/api/evals/runs", json={"vlm_key": "fake", "task_ids": ["spatial"]}).status_code == 409
    bench = eval_client.post("/api/benchmarks", json={"vlm_key": "fake"}).json()
    assert eval_client.post(f"/api/benchmarks/{bench['id']}/sessions", json={"prompt": "Make purple"}).status_code == 409
    wait_runs(eval_client, [r["runs"][0]["id"]])


def test_human_review_feeds_verification_and_agreement(eval_client):
    run_, _ = run_one(eval_client, "basic", EXAMPLE["basic"])
    url = f"/api/evals/runs/{run_['id']}/review"
    good = {"initial": {"1": "empty", "2": "blue", "3": "yellow", "4": "red"},
            "prompts": {"1": {"after": {"1": "empty", "2": "empty", "3": "green", "4": "red"}, "goal": True}}}
    r = eval_client.patch(url, json=good).json()
    assert r["agreement"]["percent"] == 100.0 and r["verified"]["source"] == "human" and r["verified_status"] == "verified"

    bad = {"prompts": {"1": {"after": {"1": "empty", "2": "empty", "3": "brown", "4": "red"}, "goal": False}}}
    r = eval_client.patch(url, json=bad).json()
    assert r["verified_status"] == "discrepancy" and r["verified_score"] is None
    assert r["agreement"]["matching"] == r["agreement"]["total"] - 2
    assert r["score"] == 25  # the symbolic grade is unchanged by labels

    assert eval_client.patch(url, json={"initial": {"1": "teal"}}).status_code == 422
    board = eval_client.get("/api/evals/leaderboard?mode=verified").json()
    assert board["rows"][0]["tasks"]["basic"]["status"] == "unverified"
    assert board["agreement"]["runs_reviewed"] == 1


def test_regrade_from_saved_trace_is_stable(eval_client):
    run_, _ = run_one(eval_client, "spatial", EXAMPLE["spatial"])
    again = eval_client.post(f"/api/evals/runs/{run_['id']}/regrade").json()
    assert again["grade"] == run_["grade"] and again["verified"] == run_["verified"]


def test_suite_pauses_after_each_evaluation_until_resume(eval_client):
    use(eval_client, "fake", Scripted(script(EXAMPLE["basic"]) + script(EXAMPLE["spatial"])))
    r = eval_client.post("/api/evals/runs", json={"vlm_key": "fake", "task_ids": ["basic", "spatial"]}).json()
    suite, (first, second) = r["suite_id"], (x["id"] for x in r["runs"])
    for _ in range(200):
        if eval_client.get(f"/api/evals/runs/{second}").json()["status"] == "awaiting_setup":
            break
        time.sleep(0.05)
    assert eval_client.get(f"/api/evals/runs/{first}").json()["status"] == "completed"
    paused = eval_client.get(f"/api/evals/suites/{suite}").json()
    assert paused["live"] and paused["evaluations_completed"] == 1 and paused["total"] is None
    time.sleep(0.3)  # it stays paused: nothing runs until Resume eval
    assert eval_client.get(f"/api/evals/runs/{second}").json()["status"] == "awaiting_setup"
    assert eval_client.post(f"/api/evals/suites/{suite}/resume").status_code == 200
    a, b = wait_runs(eval_client, [first, second], resume=False)
    assert a["score"] == b["score"] == 25


def test_a_failed_evaluation_does_not_stop_the_suite(eval_client):
    class Dies(Scripted):
        async def chat(self, messages):
            if len(self.calls) == 0:
                self.calls.append(messages)
                raise VLMError("gateway timeout", attempts=3)
            return await super().chat(messages)

    use(eval_client, "fake", Dies(script(EXAMPLE["spatial"])))
    a, b = run(eval_client, ["basic", "spatial"])
    assert a["status"] == "failed" and a["failure_kind"] == "vlm_api"
    assert b["status"] == "completed" and b["score"] == 25
    suite = eval_client.get(f"/api/evals/suites/{a['suite_id']}").json()
    assert suite["complete"] is False and suite["evaluations_completed"] == 1


def test_whole_benchmark_is_the_default_and_totals_100(eval_client):
    use(eval_client, "fake", Scripted([reply for t in engine.TASK_ORDER for reply in script(EXAMPLE[t])]))
    r = eval_client.post("/api/evals/runs", json={"vlm_key": "fake"}).json()
    assert [x["task_id"] for x in r["runs"]] == engine.TASK_ORDER
    wait_runs(eval_client, [x["id"] for x in r["runs"]])
    suite = eval_client.get("/api/evals/suites/latest?vlm_key=fake").json()
    assert suite["suite_id"] == r["suite_id"] and suite["complete"] and suite["total"] == 100


def test_model_names_cups_by_letter(eval_client):
    _, model = run_one(eval_client, "basic", EXAMPLE["basic"])
    system = model.calls[0][0]["content"]
    assert "A: top-left" in system and "D: bottom-right" in system
    confirmations = [m["content"] for m in model.calls[-1] if m["role"] == "user" and str(m["content"]).startswith('{"status"')]
    assert json.loads(confirmations[0])["action"] == {"action": "pour", "source": "B", "destination": "C"}


def test_hardware_runs_need_a_ready_robot(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app.settings import get_settings

    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("DEV_MODE", "1")
    monkeypatch.setenv("CAMERA_MODE", "sim")
    monkeypatch.setenv("ROBOT_MODE", "lerobot")  # no arm plugged in during tests
    monkeypatch.setenv("FRONTEND_DIST", str(tmp_path / "no-dist"))
    get_settings.cache_clear()
    from app.main import create_app

    try:
        with TestClient(create_app()) as c:
            assert c.get("/api/evals/tasks").json()["auto_environment"] is False
            r = c.post("/api/evals/runs", json={"vlm_key": "fake"})
            assert r.status_code == 409 and "Robot not ready" in r.json()["detail"]
    finally:
        get_settings.cache_clear()


def test_retry_replaces_one_evaluation_on_the_leaderboard(eval_client):
    (first,) = run(eval_client, ["basic"])
    assert first["status"] == "completed"
    r = eval_client.post(f"/api/evals/runs/{first['id']}/retry")
    assert r.status_code == 201, r.text
    new_suite = r.json()
    assert [x["task_id"] for x in new_suite["runs"]] == ["basic"] and new_suite["suite_id"] != first["suite_id"]
    (second,) = wait_runs(eval_client, [new_suite["runs"][0]["id"]])
    assert second["status"] == "completed"

    old = eval_client.get(f"/api/evals/runs/{first['id']}").json()
    assert old["status"] == "superseded" and "Replaced by a retry" in old["error"]
    assert eval_client.post(f"/api/evals/runs/{first['id']}/retry").status_code == 409  # only once
    row = next(r for r in eval_client.get("/api/evals/leaderboard").json()["rows"] if r["vlm_key"] == "fake")
    assert row["tasks"]["basic"]["run_ids"] == [second["id"]]  # the superseded run no longer counts


def test_model_results_include_earlier_tasks_after_a_single_task_retry(eval_client):
    use(eval_client, "fake", Scripted([reply for t in engine.TASK_ORDER for reply in script(EXAMPLE[t])]))
    original = run(eval_client, engine.TASK_ORDER)
    adaptive = next(r for r in original if r["task_id"] == "adaptive")
    use(eval_client, "fake", Scripted(script(EXAMPLE["adaptive"])))
    response = eval_client.post(f"/api/evals/runs/{adaptive['id']}/retry")
    assert response.status_code == 201
    retry = response.json()
    wait_runs(eval_client, [r["id"] for r in retry["runs"]])
    # The suite still contains just the retry; the model view includes all four tasks.
    assert len(eval_client.get("/api/evals/suites/latest?vlm_key=fake").json()["runs"]) == 1
    results = eval_client.get("/api/evals/suites/latest?vlm_key=fake&include_history=true").json()
    assert [r["task_id"] for r in results["runs"]] == engine.TASK_ORDER
    assert results["total"] == 100 and results["evaluations_completed"] == 4
    assert results["runs"][-1]["id"] == retry["runs"][0]["id"]
    assert {r["id"] for r in results["runs"][:3]} == {r["id"] for r in original[:3]}
    assert eval_client.get("/api/evals/suites/latest?vlm_key=missing&include_history=true").json() is None
