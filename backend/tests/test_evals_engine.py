"""The grading bridge: answer key, cup mapping, label normalization, verification, agreement, leaderboard."""

import copy
import json

import pytest

from app.evals import engine, leaderboard
from app.grid import GRID

EXAMPLE = json.loads((engine.GRADING_DIR / "example_model.json").read_text())["tasks"]


def test_answer_key_matches_grader_and_covers_the_benchmark():
    engine.check_answer_key()
    shape = {t["id"]: (t["prompts"], t["optimal_actions"], t["max_score"]) for t in engine.task_catalog()}
    assert shape == {"basic": (1, 1, 25), "spatial": (2, 2, 25), "memory": (3, 3, 25), "adaptive": (3, 3, 25)}
    assert sum(p for p, _, _ in shape.values()) == 9


def test_cup_numbering_matches_grader_diagonals():
    assert [engine.CUP_TO_POS[c] for c in engine.CUP_IDS] == GRID  # reading order
    for a, b in (("1", "4"), ("2", "3")):  # the grader's "diagonally opposite" pairs
        (x1, y1), (x2, y2) = engine.CUP_TO_POS[a], engine.CUP_TO_POS[b]
        assert x1 != x2 and y1 != y2


@pytest.mark.parametrize(
    ("text", "label"),
    [("clear water", "clear"), ("Water", "clear"), ("light purple", "purple"), ("red water", "red"), ("Black", "black"), ("magenta", None), (3, None)],
)
def test_to_grader_label(text, label):
    assert engine.to_grader_label(text) == label


def test_perfect_example_scores_full_marks_through_the_bridge():
    for task in engine.TASK_ORDER:
        assert engine.grade_symbolic(task, EXAMPLE[task])["total"] == 25


def test_missing_instructions_score_zero_not_a_shorter_denominator():
    g = engine.grade_symbolic("memory", EXAMPLE["memory"][:1])
    assert g["counts"]["prompts"] == 3 and g["scores"]["goal_completion"] == pytest.approx(5 / 3)


def _records_with_observations(task):
    recs = copy.deepcopy(EXAMPLE[task])
    for r in recs:
        r["observed_before"], r["observed_after"] = r.pop("verified_before"), r.pop("verified_after")
        r["observation_source"] = "simulator"
    return recs


def test_verified_mode_uses_observations_and_flags_discrepancies():
    recs = _records_with_observations("basic")
    sym = engine.grade_symbolic("basic", recs)
    v = engine.grade_verified("basic", recs, None, sym)
    assert v["status"] == "verified" and v["source"] == "simulator" and v["grade"]["total"] == 25

    recs[0]["observed_after"]["3"] = "blue"  # the cup did not actually turn green
    v = engine.grade_verified("basic", recs, None, sym)
    assert v["status"] == "discrepancy" and v["grade"] is None
    assert v["discrepancies"] == [{"prompt": 1, "when": "after", "cup": "3", "observed": "blue", "symbolic": "green"}]


def test_verified_mode_without_observations_is_unavailable():
    sym = engine.grade_symbolic("basic", EXAMPLE["basic"])
    recs = [{k: v for k, v in r.items() if not k.startswith("verified")} for r in EXAMPLE["basic"]]
    v = engine.grade_verified("basic", recs, None, sym)
    assert v["status"] == "unavailable" and v["grade"] is None


def test_human_labels_drive_verified_mode_and_agreement():
    recs = [{k: v for k, v in r.items() if not k.startswith("verified")} for r in EXAMPLE["spatial"]]
    sym = engine.grade_symbolic("spatial", recs)
    review = {
        "initial": {"1": "red", "2": "blue", "3": "clear", "4": "empty"},
        "prompts": {
            "1": {"after": {"1": "empty", "2": "blue", "3": "clear", "4": "red"}, "goal": True},
            "2": {"after": {"1": "empty", "2": "blue", "3": "clear", "4": "red"}, "goal": True},
        },
    }
    v = engine.grade_verified("spatial", recs, review, sym)
    assert v["status"] == "verified" and v["source"] == "human" and v["grade"]["total"] == 25
    a = engine.agreement(sym, review)
    assert a["total"] == 4 + 4 + 1 + 4 + 1 and a["percent"] == 100.0

    review["prompts"]["2"]["goal"] = False  # human disagrees on one label
    a = engine.agreement(sym, review)
    assert a["matching"] == a["total"] - 1 and a["percent"] == round(100 * 13 / 14, 2)


def _trace(model, task, status="completed", total=None, created="2026-01-01"):
    scores = {k: (m["max"] if total == 25 else 0) for k, m in zip(engine.METRIC_KEYS, engine.METRICS)}
    grade = {"total": total, "scores": scores} if total is not None else None
    return {"id": f"{model}-{task}-{created}", "model": {"key": model, "label": model}, "task": task, "status": status,
            "grade": grade, "verified": None, "agreement": None, "supplementary": {}, "created_at": created}


def test_leaderboard_averages_trials_and_never_shows_incomplete_as_zero():
    traces = [_trace("a", t, total=25) for t in engine.TASK_ORDER]
    traces.append(_trace("a", "basic", total=0, created="2026-01-02"))  # second trial
    traces += [_trace("b", "basic", total=25), _trace("b", "spatial", status="failed", total=0)]
    board = leaderboard.build(traces)
    a, b = board["rows"]
    assert a["complete"] and a["tasks"]["basic"]["score"] == 12.5 and a["tasks"]["basic"]["trials"] == 2
    assert a["total"] == 87.5
    assert not b["complete"] and b["total"] is None and b["partial_total"] == 25
    assert b["tasks"]["spatial"]["status"] == "incomplete" and b["tasks"]["spatial"]["score"] is None
    assert b["tasks"]["memory"]["status"] == "not_run"
    csv_text = leaderboard.to_csv(board)
    assert csv_text.splitlines()[2].split(",")[3] == "False"  # model b marked incomplete in the CSV


def test_verified_leaderboard_excludes_unverified_runs():
    board = leaderboard.build([_trace("a", t, total=25) for t in engine.TASK_ORDER], "verified")
    assert board["rows"][0]["tasks"]["basic"]["status"] == "unverified" and board["rows"][0]["total"] is None
