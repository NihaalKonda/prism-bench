"""The standardized conversation every model gets in a graded evaluation.

Per evaluation (one conversation, history kept throughout):
  system:  eval system prompt (same text for every model; version hash stored with each run)
  user:    [photo] + instruction 1        <- the only image in the whole conversation
  model:   {"state", "feasible", "plan"}  <- saved before anything moves
  user:    PLAN_ACK (fixed text)
  model:   {"action": ...}                <- validated, executed, confirmed; repeated until a terminal action
  user:    {"status": "executed" | "failed" | "rejected", ...}
  ...
  user:    instruction 2 (text only)      ...and so on.

The model never receives cup states, reference answers, grades or grader feedback: the only
platform messages are the instruction texts, PLAN_ACK and execution confirmations, which say
whether the robot carried out the action and nothing about the resulting cup contents.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from ..settings import Settings
from ..vlm.response_parser import extract_json_object
from .engine import COLOR_LABELS, CUP_TO_LETTER, LETTER_TO_CUP, gc

PROMPT_FILE = "eval_system_prompt.md"

PLAN_ACK = (
    "Plan received. Nothing has been executed yet. Now execute: send exactly one action per reply as a "
    "single JSON object, and end this instruction with exactly one terminal action (finish, skip or declare_infeasible)."
)


def render_eval_system_prompt(settings: Settings) -> tuple[str, str]:
    template = (settings.prompts_dir / PROMPT_FILE).read_text(encoding="utf-8")
    max_pours = max(1, settings.eval_max_action_turns - 1)
    text = (
        template.replace("{{COLOR_LABELS}}", ", ".join(COLOR_LABELS))
        .replace("{{MAX_POURS}}", str(max_pours))
        .strip()
    )
    return text, hashlib.sha256(text.encode("utf-8")).hexdigest()[:10]


def _to_cup(value: Any) -> Any:
    """A cup letter the model wrote ("B", "b", "cup B") -> the grader's cup number (2).
    Anything else is passed through unchanged, so the grader rejects it as invalid."""
    if isinstance(value, str):
        letter = value.strip().upper().removeprefix("CUP").strip()
        if letter in LETTER_TO_CUP:
            return int(LETTER_TO_CUP[letter])
    return value


def to_grader_action(action: Any) -> Any:
    if not isinstance(action, dict):
        return action
    out = dict(action)
    for k in ("source", "destination"):
        if k in out:
            out[k] = _to_cup(out[k])
    return out


def to_model_action(action: dict[str, Any]) -> dict[str, Any]:
    """Grader action (cups 1-4) -> what the model wrote (cups A-D), for confirmations."""
    out = dict(action)
    for k in ("source", "destination"):
        if isinstance(out.get(k), int) and str(out[k]) in CUP_TO_LETTER:
            out[k] = CUP_TO_LETTER[str(out[k])]
    return out


def parse_plan_reply(text: str | None) -> tuple[dict[str, Any], bool, str | None]:
    """The state/plan reply -> (grader `response`, ok, error). Cup letters become the grader's
    numbers. A malformed reply is kept as data: whatever parsed is stored, and the grader scores
    missing parts as wrong."""
    if not text or not text.strip():
        return {}, False, "Empty reply"
    obj = extract_json_object(text)
    if obj is None:
        return {}, False, "No JSON object in the reply"
    response: dict[str, Any] = {}
    errors = []
    if isinstance(obj.get("state"), dict):
        response["state"] = {LETTER_TO_CUP[k.strip().upper()]: v for k, v in obj["state"].items() if isinstance(k, str) and k.strip().upper() in LETTER_TO_CUP}
    elif "state" in obj:
        response["state"] = obj["state"]
    if not isinstance(obj.get("state"), dict):
        errors.append("'state' must be an object with cups A-D")
    if "feasible" in obj:
        response["feasible"] = obj["feasible"]
    if not isinstance(obj.get("feasible"), bool):
        errors.append("'feasible' must be true or false")
    if isinstance(obj.get("plan"), list):
        response["plan"] = [to_grader_action(a) for a in obj["plan"]]
    elif "plan" in obj:
        response["plan"] = obj["plan"]
    if not isinstance(obj.get("plan"), list):
        errors.append("'plan' must be a list of actions")
    return response, not errors, "; ".join(errors) or None


def parse_action_reply(text: str | None) -> tuple[dict[str, Any], str | None]:
    """One action reply -> (logged action in grader form, error). error is None only for an action
    the robot interface accepts; validation is the grader's own parse_action, so both agree."""
    obj = extract_json_object(text or "")
    if obj is None:
        return {"action": "invalid"}, "Reply with exactly one JSON action object."
    if "action" not in obj:
        return {"action": "invalid"}, "Reply with exactly one JSON action object that has an \"action\" field."
    action: dict[str, Any] = {"action": obj["action"]}
    for k in ("source", "destination"):
        if k in obj:
            action[k] = obj[k]
    action = to_grader_action(action)
    parsed = gc.parse_action(action)
    if parsed == ("invalid",):
        if action["action"] == "pour":
            return action, "pour needs two different cups, each one of A, B, C or D."
        return action, "Unknown action. Use pour, finish, skip or declare_infeasible."
    return gc.action_json(parsed) if parsed[0] != "finish" else {"action": "finish"}, None


def confirmation(status: str, action: dict[str, Any] | None = None, error: str | None = None) -> str:
    """Execution confirmation sent back to the model. Never includes cup contents."""
    msg: dict[str, Any] = {"status": status}
    if action is not None:
        msg["action"] = to_model_action(action)
    if error:
        msg["error"] = error
    return json.dumps(msg)
