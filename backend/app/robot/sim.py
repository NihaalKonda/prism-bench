import asyncio
import time
from typing import Any

from ..sim.world import SimWorld
from .base import ExecResult
from .commands import ALL_MOTIONS, RobotCommand


class SimRobot:
    """Pretends to pour: waits, then moves liquid between cups in the simulated world."""

    mode = "sim"

    def __init__(self, world: SimWorld, motion_seconds: float):
        self.world = world
        self.motion_seconds = motion_seconds

    def available_motions(self) -> set[str]:
        return set(ALL_MOTIONS)

    def status(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "ok": True,
            "motions_mapped": len(ALL_MOTIONS),
            "motions_total": len(ALL_MOTIONS),
            "issues": [],
        }

    async def execute(self, cmd: RobotCommand) -> ExecResult:
        started = time.monotonic()
        await asyncio.sleep(self.motion_seconds)
        before = self.world.labels()
        moved, spilled = self.world.pour(cmd.src, cmd.dst)
        after = self.world.labels()
        log = (
            f"[sim] {cmd.describe()}: moved {moved:.2f} units"
            + (f", spilled {spilled:.2f}" if spilled > 0 else "")
            + f"\n[sim] before: {before}\n[sim] after:  {after}"
        )
        return ExecResult(ok=True, exit_code=0, duration_ms=int((time.monotonic() - started) * 1000), log_tail=log)
