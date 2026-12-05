"""A stand-in VLM for development (DEV_MODE=1). It cheats: it reads the simulator's state
instead of looking at the image, then plans pours with a small recipe table. Its job is to
exercise the pipeline and UI without API keys, not to be smart."""

import asyncio
import json
import re
import time

from ..grid import CUP_KEYS, CUP_NAMES, GRID, Pos, cup_key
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

        color = next((c for c in RECIPES if re.search(rf"\b{c}\b", text)), None)
        target = next((pos for word, pos in POSITION_WORDS.items() if word in text), None)
        if target is None and (m := _COORD_RE.search(text)):
            target = (int(m.group(1)), int(m.group(2)))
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
                commands = [f"POUR {cup_key(s)} -> {cup_key(target)}" for s in sources]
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
