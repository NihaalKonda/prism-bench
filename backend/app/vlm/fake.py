"""A stand-in VLM for development (DEV_MODE=1). It cheats: it reads the simulator's state
instead of looking at the image, then plans pours with a small recipe table. Its job is to
exercise the pipeline and UI without API keys, not to be smart."""

import asyncio
import json
import re
import time

from ..grid import CUP_KEYS, CUP_NAMES, GRID, LETTER_POS, Pos, cup_key, cup_letter
from ..sim.world import SimWorld
from .client import VLMResult

RECIPES: dict[str, list[list[str]]] = {
    "purple": [["red", "blue"]],
    "violet": [["red", "blue"]],
    "orange": [["red", "yellow"]],
    "green": [["green"], ["blue", "yellow"]],
    "brown": [["red", "green"]],
    "red": [["red"]],
    "blue": [["blue"]],
    "yellow": [["yellow"]],
}
POSITION_WORDS: dict[str, Pos] = {
    "top left": (0, 0),
    "top-left": (0, 0),
    "upper left": (0, 0),
    "top right": (1, 0),
    "top-right": (1, 0),
    "upper right": (1, 0),
    "bottom left": (0, 1),
    "bottom-left": (0, 1),
    "lower left": (0, 1),
    "bottom right": (1, 1),
    "bottom-right": (1, 1),
    "lower right": (1, 1),
}
_COORD_RE = re.compile(r"\(\s*([01])\s*,\s*([01])\s*\)")
# "cup a" in any case, or a bare capital A-D ("pour A into B").
_LETTER_RE = re.compile(r"\b[Cc]up\s+([A-Da-d])\b|\b([A-D])\b")


def cup_mentions(prompt: str) -> list[Pos]:
    """Cups the prompt names, in the order it names them: by letter, position words or (x,y)."""
    found: list[tuple[int, Pos]] = []
    for m in _LETTER_RE.finditer(prompt):
        found.append((m.start(), LETTER_POS[(m.group(1) or m.group(2)).upper()]))
    lower = prompt.lower()
    for word, pos in POSITION_WORDS.items():
        for m in re.finditer(re.escape(word), lower):
            found.append((m.start(), pos))
    for m in _COORD_RE.finditer(prompt):
        found.append((m.start(), (int(m.group(1)), int(m.group(2)))))
    out: list[Pos] = []
    for _, pos in sorted(found):
        if pos not in out:
            out.append(pos)
    return out


class FakeVLMClient:
    def __init__(self, world: SimWorld | None, latency_s: float):
        self.world = world
        self.latency_s = latency_s

    async def complete(self, system_prompt: str, user_prompt: str, image_jpeg: bytes) -> VLMResult:
        started = time.monotonic()
        await asyncio.sleep(self.latency_s)
        reply = self._plan(user_prompt)
        text = "Here is my plan.\n```json\n" + json.dumps(reply, indent=2) + "\n```"
        return VLMResult(
            text=text,
            reasoning_trace=None,
            returned_model="fake-heuristic",
            usage={"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            latency_ms=int((time.monotonic() - started) * 1000),
            attempts=1,
            finish_reason="stop",
            request_params={"model": "fake-heuristic"},
        )

    async def chat(self, messages: list[dict]) -> VLMResult:
        """Graded evaluations (multi-turn). See app/evals/fake_agent.py."""
        from ..evals import engine, fake_agent

        started = time.monotonic()
        await asyncio.sleep(self.latency_s)
        if self.world is None:
            text = '{"state": {}, "feasible": false, "plan": [{"action": "declare_infeasible"}]}'
        else:
            text = fake_agent.reply(engine.normalize_cups(self.world.labels()), messages)
        return VLMResult(
            text=text,
            reasoning_trace=None,
            returned_model="fake-heuristic",
            usage={"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            latency_ms=int((time.monotonic() - started) * 1000),
            attempts=1,
            finish_reason="stop",
            request_params={"model": "fake-heuristic"},
        )

    def _plan(self, prompt: str) -> dict:
        if self.world is None:
            return {
                "observations": {k: "unknown" for k in CUP_KEYS},
                "reasoning": "The fake VLM only works with the simulated camera (CAMERA_MODE=sim).",
                "feasible": False,
                "commands": [],
            }
        labels = self.world.labels()
        observations = {k: (v if v in ("empty", "clear water") else f"{v} water") for k, v in labels.items()}
        text = prompt.lower()
        mentioned = cup_mentions(prompt)

        if re.search(r"\bpour\b", text) and len(mentioned) >= 2:
            src, dst = mentioned[0], mentioned[1]
            if labels[cup_key(src)] == "empty":
                return self._infeasible(observations, f"Cup {cup_letter(src)} is empty, so there is nothing to pour.")
            return {
                "observations": observations,
                "reasoning": f"Pour cup {cup_letter(src)} ({CUP_NAMES[cup_key(src)]}) into cup {cup_letter(dst)} ({CUP_NAMES[cup_key(dst)]}).",
                "feasible": True,
                "commands": [f"POUR {cup_letter(src)} -> {cup_letter(dst)}"],
            }

        color = next((c for c in RECIPES if re.search(rf"\b{c}\b", text)), None)
        target = mentioned[0] if mentioned else None
        if color is None:
            return self._infeasible(observations, "I could not tell which color to make.")
        if target is None:
            empties = [pos for pos in GRID if labels[cup_key(pos)] == "empty"]
            target = empties[0] if empties else (1, 0)

        target_label = labels[cup_key(target)]
        for recipe in RECIPES[color]:
            needed = [c for c in recipe if c != target_label]
            if target_label not in ("empty", "clear water") and target_label not in recipe:
                continue  # the target already holds a color that would spoil the mix
            sources: list[Pos] = []
            for c in needed:
                src = next((p for p in GRID if p != target and p not in sources and labels[cup_key(p)] == c), None)
                if src is None:
                    break
                sources.append(src)
            else:
                commands = [f"POUR {cup_letter(s)} -> {cup_letter(target)}" for s in sources]
                used = ", ".join(f"{labels[cup_key(s)]} from the {CUP_NAMES[cup_key(s)]} cup" for s in sources)
                return {
                    "observations": observations,
                    "reasoning": f"{color.capitalize()} = {' + '.join(recipe)}. Pour {used or 'nothing'} into the {CUP_NAMES[cup_key(target)]} cup.",
                    "feasible": True,
                    "commands": commands,
                }
        return self._infeasible(observations, f"The cups don't hold the colors needed to make {color} in the {CUP_NAMES[cup_key(target)]} cup.")

    @staticmethod
    def _infeasible(observations: dict, reason: str) -> dict:
        return {"observations": observations, "reasoning": reason, "feasible": False, "commands": []}
