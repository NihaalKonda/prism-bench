"""The 2x2 cup grid. (x, y) = (column, row) as seen in the overhead image:
(0,0) top-left, (1,0) top-right, (0,1) bottom-left, (1,1) bottom-right. Robot base at the bottom."""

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

_KEY_RE = re.compile(r"^\s*\(?\s*(\d+)\s*,\s*(\d+)\s*\)?\s*$")


def cup_key(pos: Pos) -> str:
    return f"({pos[0]},{pos[1]})"


def normalize_cup_key(key: str) -> str | None:
    """'(0, 1)', '0,1' and '(0,1)' all become '(0,1)'. Returns None for anything off the grid."""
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
