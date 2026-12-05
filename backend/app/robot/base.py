from dataclasses import dataclass
from typing import Any, Protocol

from .commands import RobotCommand


@dataclass
class ExecResult:
    ok: bool
    exit_code: int | None
    duration_ms: int
    log_tail: str = ""
    error: str | None = None
    episode: int | None = None


class RobotAdapter(Protocol):
    mode: str

    def available_motions(self) -> set[str]:
        """Motion keys that can actually be played right now."""
        ...

    def status(self) -> dict[str, Any]: ...

    async def execute(self, cmd: RobotCommand) -> ExecResult:
        """Plays one command and returns once the arm has finished (back at rest)."""
        ...
