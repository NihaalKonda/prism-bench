"""PLACEHOLDER command language: replace this module when the real one is defined.

Everything about how the VLM addresses the robot lives here:
  - command_spec(): the text injected into the system prompt ({{COMMAND_SPEC}})
  - parse_command(): one command string -> RobotCommand (raises CommandError)
  - validate_plan(): checks a whole plan before anything moves
  - RobotCommand.motion_key: which recorded motion (config/robot.yaml) plays the command

Current syntax:  POUR (x1,y1) -> (x2,y2)
"""

import json
import re
from dataclasses import dataclass, field
from typing import Any

from ..grid import GRID, Pos, cup_key


class CommandError(ValueError):
    pass


@dataclass(frozen=True)
class RobotCommand:
    raw: str
    action: str
    src: Pos
    dst: Pos

    @property
    def motion_key(self) -> str:
        return f"pour_{self.src[0]}{self.src[1]}_{self.dst[0]}{self.dst[1]}"

    def describe(self) -> str:
        return f"POUR {cup_key(self.src)} -> {cup_key(self.dst)}"


# Every recorded motion the robot could need: the 12 directed pours.
ALL_MOTIONS: list[str] = [
    f"pour_{a[0]}{a[1]}_{b[0]}{b[1]}" for a in GRID for b in GRID if a != b
]

_POUR_RE = re.compile(
    r"^\s*POUR\s*\(\s*(-?\d+)\s*,\s*(-?\d+)\s*\)\s*(?:->|→|TO)\s*\(\s*(-?\d+)\s*,\s*(-?\d+)\s*\)\s*$",
    re.IGNORECASE,
)


def command_spec(max_commands: int) -> str:
    return f"""The robot can only pour. Each pour is a fixed, pre-recorded motion, written as:

`POUR (x1,y1) -> (x2,y2)`

- It picks up the cup at (x1,y1), pours all of its contents into the cup at (x2,y2), and puts the now-empty cup back where it was.
- The two cups must be different, and every coordinate must be 0 or 1.
- Pours run one at a time, in the order you list them. Each pour starts from the result of the previous ones.
- You may use at most {max_commands} pours. Pours cannot be undone, so use only the ones the task needs.
- The robot cannot move cups to new places, add water, or remove liquid except by pouring it into another cup."""


def parse_command(raw: Any) -> RobotCommand:
    if not isinstance(raw, str):
        raise CommandError(f"Command must be a string, got {json.dumps(raw)[:80]}")
    m = _POUR_RE.match(raw)
    if not m:
        raise CommandError("Not a valid command; expected `POUR (x1,y1) -> (x2,y2)`")
    x1, y1, x2, y2 = (int(g) for g in m.groups())
    src, dst = (x1, y1), (x2, y2)
    for pos in (src, dst):
        if pos not in GRID:
            raise CommandError(f"{cup_key(pos)} is not a cup on the 2x2 grid")
    if src == dst:
        raise CommandError("Source and destination are the same cup")
    return RobotCommand(raw=raw, action="pour", src=src, dst=dst)


@dataclass
class CommandCheck:
    raw: str
    valid: bool
    error: str | None = None
    motion: str | None = None
    command: RobotCommand | None = field(default=None, repr=False)

    def to_dict(self) -> dict[str, Any]:
        return {"raw": self.raw, "valid": self.valid, "error": self.error, "motion": self.motion}


@dataclass
class PlanValidation:
    valid: bool
    checks: list[CommandCheck]
    errors: list[str]

    @property
    def commands(self) -> list[RobotCommand]:
        return [c.command for c in self.checks if c.command is not None]


def validate_plan(raw_commands: list[Any], available_motions: set[str], max_commands: int) -> PlanValidation:
    """Checks every command. Any invalid command makes the whole plan invalid (nothing runs)."""
    checks: list[CommandCheck] = []
    errors: list[str] = []
    for i, raw in enumerate(raw_commands):
        raw_text = raw if isinstance(raw, str) else json.dumps(raw)
        try:
            cmd = parse_command(raw)
        except CommandError as e:
            checks.append(CommandCheck(raw=raw_text, valid=False, error=str(e)))
            errors.append(f"Command {i + 1}: {e}")
            continue
        if cmd.motion_key not in available_motions:
            msg = f"No recorded motion for {cmd.describe()} ({cmd.motion_key}); map it in config/robot.yaml"
            checks.append(CommandCheck(raw=raw_text, valid=False, error=msg, motion=cmd.motion_key))
            errors.append(f"Command {i + 1}: {msg}")
            continue
        checks.append(CommandCheck(raw=raw_text, valid=True, motion=cmd.motion_key, command=cmd))
    if len(raw_commands) > max_commands:
        errors.append(f"{len(raw_commands)} commands exceeds the limit of {max_commands}")
    return PlanValidation(valid=not errors, checks=checks, errors=errors)
