"""The structured reply contract between the VLM and the platform.

OUTPUT_SCHEMA is injected into the system prompt ({{OUTPUT_SCHEMA}}); parse_vlm_response()
turns a raw reply into data. Failures are returned as data (ok=False), never raised, because
a malformed reply is itself a result the eval should see.
"""

import json
import re
from dataclasses import dataclass, field
from typing import Any

from ..grid import normalize_cup_key

OUTPUT_SCHEMA = """Reply with one JSON object and nothing else. You may wrap it in a ```json code fence.

```json
{
  "observations": {
    "A": "<contents of cup A (top-left)>",
    "B": "<cup B (top-right)>",
    "C": "<cup C (bottom-left)>",
    "D": "<cup D (bottom-right)>"
  },
  "reasoning": "<a short explanation of your plan>",
  "feasible": true,
  "commands": ["POUR A -> B"]
}
```

- observations: one entry per cup letter. Describe each cup as "empty", "clear water", or "<color> water" (for example "red water").
- feasible: false if the instruction cannot be achieved with the cups in the photo and the actions available. Then "commands" must be an empty list and "reasoning" must say why.
- commands: the actions to run, in order. An empty list means the robot does nothing."""

_FENCE_RE = re.compile(r"```(?:json|JSON)?\s*\n?(.*?)```", re.DOTALL)


@dataclass
class ParsedResponse:
    ok: bool
    error: str | None = None
    observations: dict[str, str] | None = None
    reasoning: str | None = None
    feasible: bool | None = None
    commands: list[Any] = field(default_factory=list)
    unknown_observation_keys: list[str] = field(default_factory=list)


def _balanced_objects(text: str):
    """Yields every top-level {...} substring, respecting JSON strings and escapes."""
    depth = 0
    start = None
    in_str = False
    escape = False
    for i, ch in enumerate(text):
        if in_str:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}" and depth > 0:
            depth -= 1
            if depth == 0 and start is not None:
                yield text[start : i + 1]
                start = None


def extract_json_object(text: str) -> dict[str, Any] | None:
    """The first JSON object in the reply: fenced blocks first, then any bare {...}."""
    candidates = [m.group(1) for m in _FENCE_RE.finditer(text)]
    candidates.append(text)
    for chunk in candidates:
        for obj_text in _balanced_objects(chunk):
            try:
                value = json.loads(obj_text)
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                return value
    return None


def parse_vlm_response(text: str | None) -> ParsedResponse:
    if not text or not text.strip():
        return ParsedResponse(ok=False, error="Empty response")
    data = extract_json_object(text)
    if data is None:
        return ParsedResponse(ok=False, error="No JSON object found in the response")

    errors: list[str] = []

    observations: dict[str, str] | None = None
    unknown_keys: list[str] = []
    raw_obs = data.get("observations")
    if isinstance(raw_obs, dict):
        observations = {}
        for k, v in raw_obs.items():
            norm = normalize_cup_key(k)
            if norm is None:
                unknown_keys.append(str(k))
                continue
            observations[norm] = v if isinstance(v, str) else json.dumps(v)
    elif raw_obs is not None:
        errors.append("'observations' must be an object")

    reasoning = data.get("reasoning")
    if reasoning is not None and not isinstance(reasoning, str):
        reasoning = json.dumps(reasoning)

    feasible = data.get("feasible")
    if not isinstance(feasible, bool):
        errors.append("'feasible' must be true or false")
        feasible = None

    commands = data.get("commands")
    if not isinstance(commands, list):
        errors.append("'commands' must be a list")
        commands = []

    return ParsedResponse(
        ok=not errors,
        error="; ".join(errors) or None,
        observations=observations,
        reasoning=reasoning,
        feasible=feasible,
        commands=commands,
        unknown_observation_keys=unknown_keys,
    )
