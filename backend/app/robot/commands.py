"""The command language: everything about how the VLM addresses the robot lives here.

  - command_spec(): the text injected into the system prompt ({{COMMAND_SPEC}})
  - parse_command(): one command string -> RobotCommand (raises CommandError)
  - validate_plan(): checks a whole plan before anything moves
  - RobotCommand.motion_key: which recorded motion (config/robot.yaml) plays the command

Syntax:  POUR A -> B   (cups A top-left, B top-right, C bottom-left, D bottom-right)
The older coordinate form `POUR (x1,y1) -> (x2,y2)` is still accepted.
Motion keys match the recorded datasets in trajectories/: A_to_B, A_to_C, ...
"""

import json
import re
from dataclasses import dataclass, field
from typing import Any

from ..grid import GRID, LETTER_POS, Pos, cup_letter


class CommandError(ValueError):
    pass


def motion_key_for(src: Pos, dst: Pos) -> str:
    return f"{cup_letter(src)}_to_{cup_letter(dst)}"


@dataclass(frozen=True)
class RobotCommand:
    raw: str
    action: str
    src: Pos
    dst: Pos

    @property
    def motion_key(self) -> str:
        return motion_key_for(self.src, self.dst)

    def describe(self) -> str:
        return f"POUR {cup_letter(self.src)} -> {cup_letter(self.dst)}"


# Every recorded motion the robot could need: the 12 directed pours.
ALL_MOTIONS: list[str] = [motion_key_for(a, b) for a in GRID for b in GRID if a != b]

_ARROW = r"(?:->|→|=>|\bTO\b|\bINTO\b)"
_CUP = r"(?:CUP\s+)?([A-Za-z])\b"
_POUR_LETTER_RE = re.compile(rf"^\s*POUR\s+{_CUP}\s*{_ARROW}\s*{_CUP}\s*$", re.IGNORECASE)
_POUR_COORD_RE = re.compile(
    rf"^\s*POUR\s*\(\s*(-?\d+)\s*,\s*(-?\d+)\s*\)\s*{_ARROW}\s*\(\s*(-?\d+)\s*,\s*(-?\d+)\s*\)\s*$",
    re.IGNORECASE,
)


def command_spec(max_commands: int) -> str:
    return f"""The robot can only pour. Each pour is a fixed, pre-recorded motion, written as:

`POUR <from> -> <to>`, for example `POUR A -> B`

- It picks up the cup <from>, pours all of its contents into the cup <to>, and puts the now-empty cup back where it was.
- <from> and <to> are cup letters (A, B, C or D) and must be different cups.
- Pours run one at a time, in the order you list them. Each pour starts from the result of the previous ones.
- You may use at most {max_commands} pours. Pours cannot be undone, so use only the ones the task needs.
- The robot cannot move cups to new places, add water, or remove liquid except by pouring it into another cup."""


def _letter_pos(letter: str) -> Pos:
    pos = LETTER_POS.get(letter.upper())
    if pos is None:
        raise CommandError(f"Cup {letter} does not exist; the cups are A, B, C and D")
    return pos


def parse_command(raw: Any) -> RobotCommand:
    if not isinstance(raw, str):
        raise CommandError(f"Command must be a string, got {json.dumps(raw)[:80]}")
    if m := _POUR_LETTER_RE.match(raw):
        src, dst = _letter_pos(m.group(1)), _letter_pos(m.group(2))
    elif m := _POUR_COORD_RE.match(raw):
        x1, y1, x2, y2 = (int(g) for g in m.groups())
        src, dst = (x1, y1), (x2, y2)
        for pos in (src, dst):
            if pos not in GRID:
                raise CommandError(f"({pos[0]},{pos[1]}) is not a cup on the 2x2 grid")
    else:
        raise CommandError("Not a valid command; expected `POUR A -> B`")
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
