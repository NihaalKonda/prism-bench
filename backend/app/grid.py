"""The 2x2 cup grid. (x, y) = (column, row) as seen in the overhead image:
(0,0) top-left, (1,0) top-right, (0,1) bottom-left, (1,1) bottom-right. Robot base at the bottom.

The VLM and the operator name cups by letter: A top-left, B top-right, C bottom-left,
D bottom-right (the recorded motions in trajectories/ use the same letters). Internally,
cup state is still keyed by "(x,y)"."""

import re

Pos = tuple[int, int]

GRID: list[Pos] = [(0, 0), (1, 0), (0, 1), (1, 1)]  # reading order
CUP_KEYS: list[str] = ["(0,0)", "(1,0)", "(0,1)", "(1,1)"]
CUP_NAMES: dict[str, str] = {
    "(0,0)": "top-left",
    "(1,0)": "top-right",
    "(0,1)": "bottom-left",
    "(1,1)": "bottom-right",
}

CUP_LETTERS: dict[Pos, str] = {(0, 0): "A", (1, 0): "B", (0, 1): "C", (1, 1): "D"}
LETTER_POS: dict[str, Pos] = {v: k for k, v in CUP_LETTERS.items()}

_LETTER_RE = re.compile(r"^\s*(?:cup\s+)?([A-Da-d])\s*$", re.IGNORECASE)
_KEY_RE = re.compile(r"^\s*\(?\s*(\d+)\s*,\s*(\d+)\s*\)?\s*$")


def cup_key(pos: Pos) -> str:
    return f"({pos[0]},{pos[1]})"


def cup_letter(pos: Pos) -> str:
    return CUP_LETTERS[pos]


def normalize_cup_key(key: str) -> str | None:
    """'(0, 1)', '0,1', '(0,1)', 'C' and 'cup C' all become '(0,1)'. Returns None for anything off the grid."""
    if lm := _LETTER_RE.match(str(key)):
        return cup_key(LETTER_POS[lm.group(1).upper()])
    m = _KEY_RE.match(str(key))
    if not m:
        return None
    pos = (int(m.group(1)), int(m.group(2)))
    return cup_key(pos) if pos in GRID else None


def parse_cup_key(key: str) -> Pos | None:
    norm = normalize_cup_key(key)
    if norm is None:
        return None
    return (int(norm[1]), int(norm[3]))
