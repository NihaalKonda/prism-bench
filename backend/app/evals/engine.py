"""Bridge between the app and the supplied deterministic grader.

The grader lives in backend/grading/ exactly as supplied (grader_common.py, the four grade_*.py
CLIs, answer_key.json, example_model.json, test_grader.py). Nothing here re-implements scoring:
every number comes from grader_common.grade_task. This module only
  - loads the private answer key and checks it matches the grader's built-in tasks,
  - maps the app's (x,y) cups to the grader's cups 1-4,
  - turns saved run records into grader input (symbolic and verified),
  - compares independent observations / human labels against the grader.

Nothing in this module may reach a model. The eval runner only takes instruction texts from it.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

GRADING_DIR = Path(__file__).resolve().parents[2] / "grading"
if str(GRADING_DIR) not in sys.path:
    sys.path.insert(0, str(GRADING_DIR))

import grader_common as gc  # noqa: E402

TASK_ORDER: list[str] = ["basic", "spatial", "memory", "adaptive"]
TASK_NAMES: dict[str, str] = {
    "basic": "Basic Causal Reasoning",
    "spatial": "Spatial Reasoning",
    "memory": "Memory",
    "adaptive": "Adaptive Reasoning",
}
METRICS: list[dict[str, Any]] = [
    {"key": "state_understanding", "label": "State Understanding", "max": 5},
    {"key": "reasoning_planning", "label": "Reasoning & Planning", "max": 5},
    {"key": "action_execution", "label": "Action Execution", "max": 10},
    {"key": "goal_completion", "label": "Goal Completion", "max": 5},
]
METRIC_KEYS = [m["key"] for m in METRICS]
MAX_TASK_SCORE = 25
TERMINAL_ACTIONS = ("finish", "skip", "declare_infeasible")

# Grader cup ids <-> app grid keys, in reading order as seen by the overhead camera.
# 1 top-left, 2 top-right, 3 bottom-left, 4 bottom-right (so 1<->4 and 2<->3 are diagonal).
CUP_IDS = ["1", "2", "3", "4"]
CUP_TO_GRID = {"1": "(0,0)", "2": "(1,0)", "3": "(0,1)", "4": "(1,1)"}
GRID_TO_CUP = {v: k for k, v in CUP_TO_GRID.items()}
CUP_TO_POS = {"1": (0, 0), "2": (1, 0), "3": (0, 1), "4": (1, 1)}
# What the model sees: the app's cup letters (A top-left ... D bottom-right, as in trajectories/).
CUP_TO_LETTER = {"1": "A", "2": "B", "3": "C", "4": "D"}
LETTER_TO_CUP = {v: k for k, v in CUP_TO_LETTER.items()}

COLOR_LABELS: list[str] = ["empty", "clear", "red", "yellow", "blue", "green", "orange", "purple", "brown", "black"]
assert set(COLOR_LABELS) == set(gc.ALLOWED_COLORS)

ANSWER_KEY_PATH = GRADING_DIR / "answer_key.json"
_ANSWER_KEY_BYTES = ANSWER_KEY_PATH.read_bytes()
ANSWER_KEY: dict[str, Any] = json.loads(_ANSWER_KEY_BYTES)
ANSWER_KEY_VERSION = hashlib.sha256(_ANSWER_KEY_BYTES).hexdigest()[:10]
GRADER_VERSION = hashlib.sha256((GRADING_DIR / "grader_common.py").read_bytes()).hexdigest()[:10]


def check_answer_key() -> None:
    """answer_key.json is the evaluator's source of truth for instructions and setups; the grader
    scores against its built-in TASKS. Refuse to run if the two ever drift apart."""
    built = json.loads(json.dumps(gc.answer_key()))
    if built != ANSWER_KEY:
        raise RuntimeError(f"{ANSWER_KEY_PATH} does not match grader_common.TASKS; regenerate it with grader_common.answer_key()")
    if list(ANSWER_KEY) != TASK_ORDER:
        raise RuntimeError(f"answer_key.json tasks {list(ANSWER_KEY)} != {TASK_ORDER}")


def instructions(task_id: str) -> list[str]:
    return [p["instruction"] for p in ANSWER_KEY[task_id]["prompts"]]


def initial_state(task_id: str) -> dict[str, str]:
    return dict(ANSWER_KEY[task_id]["initial_state"])


def task_catalog() -> list[dict[str, Any]]:
    """Evaluator-facing: what the operator needs to set up and run each evaluation."""
    out = []
    for tid in TASK_ORDER:
        prompts = ANSWER_KEY[tid]["prompts"]
        out.append(
            {
                "id": tid,
                "name": TASK_NAMES[tid],
                "prompts": len(prompts),
                "optimal_actions": sum(p["optimal_actions"] for p in prompts),
                "max_score": MAX_TASK_SCORE,
                "initial_state": initial_state(tid),
                "instructions": [p["instruction"] for p in prompts],
            }
        )
    return out


def answer_key_for(task_id: str) -> dict[str, Any]:
    """The full reference for one task. Evaluator UI only."""
    return ANSWER_KEY[task_id]


# --- labels -------------------------------------------------------------------------------
def to_grader_label(text: Any) -> str | None:
    """Free text or simulator labels ('clear water', 'light purple', 'Red') -> grader vocabulary."""
    if not isinstance(text, str):
        return None
    t = text.strip().lower()
    if t in ("water", "clear water"):
        return "clear"
    t = t.removeprefix("light ").removesuffix(" water").strip()
    return t if t in gc.ALLOWED_COLORS else None


def normalize_cups(state: dict[str, Any] | None) -> dict[str, str]:
    """Any cup map (grader ids or (x,y) keys) -> {"1".."4": grader label}, dropping unknowns."""
    out: dict[str, str] = {}
    for k, v in (state or {}).items():
        key = str(k).strip()
        cup = key if key in CUP_TO_GRID else LETTER_TO_CUP.get(key.upper()) or GRID_TO_CUP.get(key.replace(" ", ""))
        label = to_grader_label(v)
        if cup and label:
            out[cup] = label
    return out


def complete_cups(state: dict[str, str] | None) -> bool:
    return bool(state) and all(state.get(c) in gc.ALLOWED_COLORS for c in CUP_IDS)


def cups_to_sim(state: dict[str, str]) -> dict[str, str]:
    """Grader state -> simulator labels keyed by (x,y)."""
    return {CUP_TO_GRID[c]: ("clear water" if v == "clear" else v) for c, v in state.items()}


# --- grading ------------------------------------------------------------------------------
def grader_record(rec: dict[str, Any]) -> dict[str, Any]:
    """The subset of a saved record that the grader reads (same shape as example_model.json)."""
    out: dict[str, Any] = {
        "response": rec.get("response") if isinstance(rec.get("response"), dict) else {},
        "actions": [
            {k: a[k] for k in ("action", "source", "destination", "executed") if k in a}
            for a in rec.get("actions", [])
        ],
    }
    for k in ("verified_before", "verified_after"):
        if rec.get(k) is not None:
            out[k] = rec[k]
    return out


def grade_symbolic(task_id: str, records: list[dict[str, Any]]) -> dict[str, Any]:
    return gc.grade_task(task_id, [grader_record(r) for r in records], "symbolic")


def observations_for(records: list[dict[str, Any]], review: dict[str, Any] | None) -> tuple[str | None, list[dict[str, Any] | None]]:
    """Independent cup states per instruction, for verified mode.

    Human review labels win when present: `initial` is the observed setup before instruction 1 and
    `prompts[i].after` the state after instruction i; the state before instruction i+1 is the state
    after instruction i (nothing moves between instructions). Without human labels, a simulated run
    uses the simulator's own readout, which is tracked independently of the grader (volumes, not
    symbolic portions). A physical run without labels has no independent observations.
    """
    review = review or {}
    prompts = review.get("prompts") or {}
    has_human = bool(review.get("initial")) or any((p or {}).get("after") for p in prompts.values())
    obs: list[dict[str, Any] | None] = []
    if has_human:
        before = normalize_cups(review.get("initial"))
        for i in range(len(records)):
            after = normalize_cups((prompts.get(str(i + 1)) or {}).get("after"))
            obs.append({"before": before, "after": after} if complete_cups(before) and complete_cups(after) else None)
            before = after
        return "human", obs
    if records and all(r.get("observed_before") is not None for r in records):
        for r in records:
            b, a = normalize_cups(r.get("observed_before")), normalize_cups(r.get("observed_after"))
            obs.append({"before": b, "after": a} if complete_cups(b) and complete_cups(a) else None)
        return r.get("observation_source") or "simulator", obs
    return None, [None] * len(records)


def grade_verified(task_id: str, records: list[dict[str, Any]], review: dict[str, Any] | None, symbolic: dict[str, Any]) -> dict[str, Any]:
    """Verified-mode grade, or why there is none. Never reports success on disagreement."""
    n = len(gc.TASKS[task_id]["prompts"])
    source, obs = observations_for(records, review)
    base = {"mode": "verified", "source": source, "grade": None, "discrepancies": [], "missing": []}
    if len(records) < n:
        return {**base, "status": "unavailable", "reason": "The evaluation did not reach every instruction."}
    missing = [i + 1 for i, o in enumerate(obs) if o is None]
    if missing:
        reason = "No independent cup observations." if source is None else f"Incomplete observations for instruction(s) {', '.join(map(str, missing))}."
        return {**base, "status": "unavailable", "missing": missing, "reason": reason}
    missing_exec = [i + 1 for i, r in enumerate(records) if any(type(a.get("executed")) is not bool for a in r.get("actions", []))]
    if missing_exec:
        return {**base, "status": "unavailable", "missing": missing_exec, "reason": "Actions without an execution confirmation."}

    discrepancies = []
    for i, (o, p) in enumerate(zip(obs, symbolic["prompts"])):
        for when, observed, expected in (("before", o["before"], p["expected_state_before"]), ("after", o["after"], p["state_after"])):
            for cup in CUP_IDS:
                if observed.get(cup) != expected.get(cup):
                    discrepancies.append({"prompt": i + 1, "when": when, "cup": cup, "observed": observed.get(cup), "symbolic": expected.get(cup)})
    if discrepancies:
        return {**base, "status": "discrepancy", "discrepancies": discrepancies, "reason": "Observed cups disagree with the symbolic replay; review before reporting."}

    rows = []
    for rec, o in zip(records, obs):
        rows.append({**grader_record(rec), "verified_before": o["before"], "verified_after": o["after"]})
    try:
        grade = gc.grade_task(task_id, rows, "verified")
    except ValueError as e:  # the grader's own consistency check
        return {**base, "status": "discrepancy", "reason": str(e)}
    return {**base, "status": "verified", "grade": grade, "reason": None}


def agreement(symbolic: dict[str, Any] | None, review: dict[str, Any] | None) -> dict[str, Any] | None:
    """Grader-human agreement = matching labels / total reviewed labels x 100.

    Labels compared: the observed initial cups vs the grader's state before instruction 1, the
    observed cups after each instruction vs the grader's replayed state after it, and the human
    goal verdict vs the grader's goal_satisfied.
    """
    if not symbolic or not review:
        return None
    items: list[dict[str, Any]] = []
    prompts = symbolic["prompts"]
    initial = normalize_cups(review.get("initial"))
    if prompts:
        for cup, label in initial.items():
            g = prompts[0]["expected_state_before"].get(cup)
            items.append({"prompt": 1, "field": f"before cup {cup}", "human": label, "grader": g, "match": label == g})
    for key, lab in sorted((review.get("prompts") or {}).items(), key=lambda kv: int(kv[0])):
        i = int(key) - 1
        if not 0 <= i < len(prompts) or not lab:
            continue
        for cup, label in normalize_cups(lab.get("after")).items():
            g = prompts[i]["state_after"].get(cup)
            items.append({"prompt": i + 1, "field": f"after cup {cup}", "human": label, "grader": g, "match": label == g})
        if isinstance(lab.get("goal"), bool):
            g = prompts[i]["goal_satisfied"]
            items.append({"prompt": i + 1, "field": "goal", "human": lab["goal"], "grader": g, "match": lab["goal"] == g})
    if not items:
        return None
    matching = sum(it["match"] for it in items)
    return {"matching": matching, "total": len(items), "percent": round(100 * matching / len(items), 2), "items": items}


def grader_log(model: str, runs_by_task: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """A model log in the supplied example_model.json format (input to grading/grade_all.py)."""
    return {"model": model, "tasks": {t: [grader_record(r) for r in runs_by_task.get(t, [])] for t in TASK_ORDER}}
