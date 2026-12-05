"""A tiny simulated workspace for developing without hardware.

Each cup holds volumes of components: dyes (red/blue/green/yellow/black) and water. Colors mix like
paint (green counts as blue + yellow); black dominates any mixture, as in the PrismBench grader. The world renders a top-down image for the sim camera.
"""

import random
import threading

from PIL import Image, ImageDraw, ImageFilter

from ..grid import CUP_KEYS, GRID, Pos, cup_key, parse_cup_key

DYES = ("red", "blue", "green", "yellow", "black")
CAPACITY = 3.0  # in units of one starting cup
START_VOLUME = 1.0

PALETTE: dict[str, tuple[int, int, int]] = {
    "red": (214, 40, 40),
    "blue": (37, 92, 235),
    "yellow": (240, 196, 25),
    "green": (34, 160, 72),
    "purple": (122, 38, 190),
    "orange": (238, 112, 22),
    "brown": (112, 70, 38),
    "black": (24, 24, 27),
    "clear water": (205, 228, 240),
}
WATER_RGB = PALETTE["clear water"]

# Named colors the simulator accepts as a starting state, as component recipes (fractions).
RECIPES: dict[str, dict[str, float]] = {
    "empty": {},
    "clear water": {"water": 1.0},
    "red": {"red": 1.0},
    "blue": {"blue": 1.0},
    "green": {"green": 1.0},
    "yellow": {"yellow": 1.0},
    "black": {"black": 1.0},
    "purple": {"red": 0.5, "blue": 0.5},
    "orange": {"red": 0.5, "yellow": 0.5},
    "brown": {"red": 0.34, "blue": 0.33, "yellow": 0.33},
}

_PRIMARY_NAMES: dict[frozenset[str], str] = {
    frozenset({"R"}): "red",
    frozenset({"B"}): "blue",
    frozenset({"Y"}): "yellow",
    frozenset({"B", "Y"}): "green",
    frozenset({"R", "B"}): "purple",
    frozenset({"R", "Y"}): "orange",
    frozenset({"R", "B", "Y"}): "brown",
}

DEFAULT_STATE = {"(0,0)": "red", "(1,0)": "empty", "(0,1)": "blue", "(1,1)": "clear water"}


def _mix_name(dyes: dict[str, float]) -> str:
    if dyes.get("black", 0.0) > 0:
        return "black"
    primaries: dict[str, float] = {}
    for dye, vol in dyes.items():
        parts = {"red": {"R": 1.0}, "blue": {"B": 1.0}, "yellow": {"Y": 1.0}, "green": {"B": 0.5, "Y": 0.5}}[dye]
        for p, frac in parts.items():
            primaries[p] = primaries.get(p, 0.0) + vol * frac
    total = sum(primaries.values())
    present = frozenset(p for p, v in primaries.items() if v / total >= 0.12)
    return _PRIMARY_NAMES.get(present, "brown")


class SimWorld:
    def __init__(self, state: dict[str, str] | None = None):
        self._lock = threading.Lock()
        self.cups: dict[Pos, dict[str, float]] = {pos: {} for pos in GRID}
        self.version = 0
        self.set_state(state or DEFAULT_STATE)

    # --- state ---------------------------------------------------------------
    def set_state(self, labels: dict[str, str]) -> None:
        updates: dict[Pos, dict[str, float]] = {}
        for key, label in labels.items():  # validate everything before changing anything
            pos = parse_cup_key(key)
            if pos is None:
                raise ValueError(f"Unknown cup {key!r}")
            updates[pos] = _components_for(label)
        with self._lock:
            self.cups.update(updates)
            self.version += 1

    def pour(self, src: Pos, dst: Pos) -> tuple[float, float]:
        """Moves everything from src into dst. Returns (moved, spilled) volumes."""
        with self._lock:
            source = self.cups[src]
            moved = sum(source.values())
            if moved <= 0:
                return 0.0, 0.0
            target = dict(self.cups[dst])
            space = max(0.0, CAPACITY - sum(target.values()))
            ratio = min(1.0, space / moved)
            for comp, vol in source.items():
                target[comp] = target.get(comp, 0.0) + vol * ratio
            self.cups[dst] = target
            self.cups[src] = {}
            self.version += 1
            return moved, moved * (1 - ratio)

    def label(self, pos: Pos) -> str:
        comps = self.cups[pos]
        total = sum(comps.values())
        if total <= 1e-6:
            return "empty"
        dyes = {k: v for k, v in comps.items() if k in DYES and v > 0}
        if not dyes or sum(dyes.values()) / total < 0.05:
            return "clear water"
        name = _mix_name(dyes)
        water_frac = comps.get("water", 0.0) / total
        return f"light {name}" if water_frac >= 0.5 else name

    def labels(self) -> dict[str, str]:
        with self._lock:
            return {cup_key(pos): self.label(pos) for pos in GRID}

    def rgb(self, pos: Pos) -> tuple[int, int, int] | None:
        label = self.label(pos)
        if label == "empty":
            return None
        if label.startswith("light "):
            base = PALETTE[label.removeprefix("light ")]
            return tuple(int(b * 0.55 + w * 0.45) for b, w in zip(base, WATER_RGB))  # type: ignore[return-value]
        return PALETTE[label]

    def fill(self, pos: Pos) -> float:
        return min(1.0, sum(self.cups[pos].values()) / CAPACITY)

    # --- rendering -----------------------------------------------------------
    def render(self, width: int = 1280, height: int = 960) -> Image.Image:
        with self._lock:
            cups = {pos: (self.label(pos), self.rgb(pos), self.fill(pos)) for pos in GRID}
        w, h = width, height
        img = Image.new("RGBA", (w, h), (233, 233, 231, 255))
        d = ImageDraw.Draw(img)
        board = (int(0.07 * w), int(0.10 * h), int(0.93 * w), int(0.99 * h))
        d.rectangle(board, fill=(224, 197, 160, 255))
        rng = random.Random(7)
        for _ in range(70):
            y = rng.randint(board[1], board[3])
            d.line([(board[0], y), (board[2], y + rng.randint(-5, 5))], fill=(207, 177, 137, 255), width=rng.choice([1, 1, 2]))

        # Robot arm base at the bottom edge, like the real setup.
        d.rounded_rectangle((int(0.41 * w), int(0.87 * h), int(0.59 * w), int(1.08 * h)), radius=26, fill=(246, 246, 246, 255), outline=(200, 200, 200, 255), width=3)
        d.rounded_rectangle((int(0.465 * w), int(0.81 * h), int(0.535 * w), int(0.91 * h)), radius=10, fill=(32, 32, 32, 255))

        radius = 0.10 * w
        centers = {(0, 0): (0.37, 0.31), (1, 0): (0.63, 0.31), (0, 1): (0.37, 0.61), (1, 1): (0.63, 0.61)}

        shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        sd = ImageDraw.Draw(shadow)
        for pos in GRID:
            cx, cy = centers[pos][0] * w, centers[pos][1] * h
            sd.ellipse((cx - radius + 10, cy - radius + 16, cx + radius + 10, cy + radius + 16), fill=(60, 40, 20, 70))
        shadow = shadow.filter(ImageFilter.GaussianBlur(10))
        sd = ImageDraw.Draw(shadow)
        for pos in GRID:  # the shadow falls outside the cup only; inside, the board shows through
            cx, cy = centers[pos][0] * w, centers[pos][1] * h
            sd.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=(0, 0, 0, 0))
        img = Image.alpha_composite(img, shadow)

        liquid = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ld = ImageDraw.Draw(liquid)
        glass = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glass)
        for pos in GRID:
            label, rgb, fill = cups[pos]
            cx, cy = centers[pos][0] * w, centers[pos][1] * h
            if rgb is not None:
                r = radius * (0.62 + 0.26 * fill)
                alpha = 95 if label == "clear water" else 215
                ld.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(*rgb, alpha))
            base_r = radius * 0.58
            gd.ellipse((cx - base_r, cy - base_r, cx + base_r, cy + base_r), outline=(255, 255, 255, 120), width=3)
            gd.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), outline=(252, 252, 252, 235), width=7)
            inner = radius - 9
            gd.ellipse((cx - inner, cy - inner, cx + inner, cy + inner), outline=(170, 170, 185, 110), width=2)
            hr = radius * 0.8
            gd.arc((cx - hr, cy - hr, cx + hr, cy + hr), start=200, end=250, fill=(255, 255, 255, 170), width=6)
        img = Image.alpha_composite(img, liquid)
        img = Image.alpha_composite(img, glass)
        return img.convert("RGB")


def _components_for(label: str) -> dict[str, float]:
    text = label.strip().lower()
    if text in ("water", "clear", "clear water"):  # "clear" is the PrismBench grader's word
        text = "clear water"
    else:
        text = text.removesuffix(" water")
    diluted = text.startswith("light ")
    text = text.removeprefix("light ")
    if text not in RECIPES:
        raise ValueError(f"Simulator can't make {label!r}; use one of: {', '.join(RECIPES)}")
    recipe = RECIPES[text]
    if diluted and recipe:
        comps = {k: v * START_VOLUME * 0.5 for k, v in recipe.items()}
        comps["water"] = comps.get("water", 0.0) + START_VOLUME * 0.5
        return comps
    return {k: v * START_VOLUME for k, v in recipe.items()}


SIM_STATE_OPTIONS = list(RECIPES)
__all__ = ["SimWorld", "SIM_STATE_OPTIONS", "DEFAULT_STATE", "CUP_KEYS"]
