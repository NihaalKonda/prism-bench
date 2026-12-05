"""Dev-only stand-in model for graded evaluations (DEV_MODE=1, "Fake VLM (dev)").

Like the session fake, it cheats: it reads the simulator instead of the photo. It knows a few
instruction phrasings and plans with its own color table. It never sees the answer key; its job
is to exercise the protocol, runner, grader and UI without API keys, not to be a baseline.
"""

from __future__ import annotations

import json
import re
from typing import Any

from ..vlm.response_parser import extract_json_object
from .engine import CUP_TO_LETTER, LETTER_TO_CUP
from .protocol import to_grader_action, to_model_action

DIAGONAL = {1: 4, 4: 1, 2: 3, 3: 2}
_PIGMENTS = {"red": {"r"}, "blue": {"b"}, "yellow": {"y"}, "green": {"b", "y"}, "orange": {"r", "y"},
             "purple": {"r", "b"}, "brown": {"r", "b", "y"}, "clear": set()}
_NAMES = {frozenset(): "clear", frozenset("r"): "red", frozenset("b"): "blue", frozenset("y"): "yellow",
          frozenset("by"): "green", frozenset("ry"): "orange", frozenset("rb"): "purple", frozenset("rby"): "brown"}


def _mix(a: str, b: str) -> str:
    if a == "empty":
        return b
    if b == "empty":
        return a
    if "black" in (a, b):
        return "black"
    return _NAMES[frozenset(_PIGMENTS.get(a, set()) | _PIGMENTS.get(b, set()))]


def _text(content: Any) -> str:
    if isinstance(content, str):
        return content
    return " ".join(p.get("text", "") for p in content if isinstance(p, dict) and p.get("type") == "text")


def _json(content: Any) -> dict | None:
    """A JSON object from a message, with cup letters turned back into numbers 1-4."""
    obj = extract_json_object(_text(content))
    if obj is None:
        return None
    if isinstance(obj.get("state"), dict):
        obj["state"] = {LETTER_TO_CUP.get(str(k).upper(), k): v for k, v in obj["state"].items()}
    if isinstance(obj.get("plan"), list):
        obj["plan"] = [to_grader_action(a) for a in obj["plan"]]
    return to_grader_action(obj)


def _letters(obj: dict[str, Any]) -> dict[str, Any]:
    out = to_model_action(obj) if "action" in obj else dict(obj)
    if isinstance(out.get("state"), dict):
        out["state"] = {CUP_TO_LETTER[k]: v for k, v in out["state"].items()}
    if isinstance(out.get("plan"), list):
        out["plan"] = [to_model_action(a) for a in out["plan"]]
    return out


def reply(state: dict[str, str], messages: list[dict[str, Any]]) -> str:
    """state: the simulator's cups {"1".."4": grader label}."""
    last = _text(messages[-1]["content"])
    if last.startswith("Plan received") or (_json(messages[-1]["content"]) or {}).get("status"):
        return json.dumps(_letters(_next_action(messages)))
    return "```json\n" + json.dumps(_letters(_plan(state, last.lower(), messages)), indent=2) + "\n```"


def _next_action(messages: list[dict[str, Any]]) -> dict[str, Any]:
    plan_idx = max(i for i, m in enumerate(messages) if m["role"] == "assistant" and "plan" in (_json(m["content"]) or {}))
    plan = _json(messages[plan_idx]["content"])["plan"]
    issued = sum(1 for m in messages[plan_idx + 1 :] if m["role"] == "assistant")
    return plan[issued] if issued < len(plan) else {"action": "finish"}


def _history(messages: list[dict[str, Any]]) -> tuple[dict[str, str] | None, int | None]:
    original, last_filled = None, None
    for m in messages:
        if m["role"] != "assistant":
            continue
        obj = _json(m["content"]) or {}
        if original is None and isinstance(obj.get("state"), dict):
            original = obj["state"]
        if obj.get("action") == "pour":
            last_filled = obj.get("destination")
    return original, last_filled


def _plan(state: dict[str, str], text: str, messages: list[dict[str, Any]]) -> dict[str, Any]:
    cups = {int(k): v for k, v in state.items()}
    original, last_filled = _history(messages[:-1])

    def holding(color: str, exclude: int | None = None) -> int | None:
        return next((c for c in sorted(cups) if cups[c] == color and c != exclude), None)

    def out(actions: list[dict[str, Any]], feasible: bool = True) -> dict[str, Any]:
        return {"state": state, "feasible": feasible, "plan": actions}

    def pour(s: int, d: int) -> list[dict[str, Any]]:
        return [{"action": "pour", "source": s, "destination": d}, {"action": "finish"}]

    infeasible = out([{"action": "declare_infeasible"}], feasible=False)

    if m := re.search(r"(?:transfer|pour) the (\w+) water into the diagonally opposite", text):
        src = holding(m.group(1))
        if src is None:
            return infeasible
        dst = DIAGONAL[src]
        if "only if" in text and cups[dst] != "empty":
            return out([{"action": "skip"}])
        return out(pour(src, dst))
    if m := re.search(r"pour the (\w+) water into the empty cup", text):
        src, dst = holding(m.group(1)), holding("empty")
        return out(pour(src, dst)) if src and dst else infeasible
    if m := re.search(r"add (\w+) water to the cup you just filled", text):
        src = holding(m.group(1), exclude=last_filled)
        return out(pour(src, last_filled)) if src and last_filled else infeasible
    if m := re.search(r"into the cup that originally contained (\w+) water", text):
        dst = next((int(c) for c, v in (original or {}).items() if v == m.group(1)), None)
        return out(pour(last_filled, dst)) if dst and last_filled else infeasible
    if m := re.search(r"make (\w+)", text):
        target = m.group(1)
        if "that same cup" in text and last_filled:
            src = next((s for s in sorted(cups) if s != last_filled and cups[s] != "empty" and _mix(cups[last_filled], cups[s]) == target), None)
            return out(pour(src, last_filled)) if src else infeasible
        for s in sorted(cups):
            for d in sorted(cups):
                if s != d and "empty" not in (cups[s], cups[d]) and _mix(cups[d], cups[s]) == target:
                    return out(pour(s, d))
    return infeasible
