"""Plays hand-recorded pours on the SO101 by running `lerobot-replay` once per command.

LeRobot runs from its own environment (replay_bin), so this backend never imports torch.
No cameras are passed to replay: this backend keeps sole use of the overhead webcam.

dataset_repo_id and dataset_root may contain {motion} (e.g. ../../trajectories/{motion}), so each
pour can be its own single-episode dataset. A relative dataset_root is resolved from the
directory that holds robot.yaml.
"""

import asyncio
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .base import ExecResult
from .commands import ALL_MOTIONS, RobotCommand

LOG_TAIL_LINES = 40


@dataclass
class LeRobotConfig:
    replay_bin: str
    robot_type: str
    port: str
    robot_id: str
    dataset_repo_id: str
    dataset_root: str | None = None
    timeout_s: float = 120
    extra_args: list[str] = field(default_factory=list)
    motions: dict[str, int | None] = field(default_factory=dict)
    base_dir: Path | None = None

    @classmethod
    def load(cls, path: Path) -> "LeRobotConfig":
        data = yaml.safe_load(path.read_text()) or {}
        lr = data.get("lerobot") or {}
        motions = {k: (int(v) if v is not None else None) for k, v in (data.get("motions") or {}).items()}
        return cls(
            replay_bin=str(lr.get("replay_bin", "lerobot-replay")),
            robot_type=str(lr.get("robot_type", "so101_follower")),
            port=str(lr.get("port", "")),
            robot_id=str(lr.get("robot_id", "")),
            dataset_repo_id=str(lr.get("dataset_repo_id", "")),
            dataset_root=lr.get("dataset_root") or None,
            timeout_s=float(lr.get("timeout_s", 120)),
            extra_args=[str(a) for a in (lr.get("extra_args") or [])],
            motions=motions,
            base_dir=path.parent,
        )

    def repo_id_for(self, motion: str) -> str:
        return self.dataset_repo_id.replace("{motion}", motion)

    def root_for(self, motion: str) -> Path | None:
        if not self.dataset_root:
            return None
        root = Path(os.path.expanduser(str(self.dataset_root).replace("{motion}", motion)))
        if not root.is_absolute() and self.base_dir is not None:
            root = (self.base_dir / root).resolve()
        return root


class LeRobotReplayAdapter:
    mode = "lerobot"

    def __init__(self, cfg: LeRobotConfig):
        self.cfg = cfg

    def available_motions(self) -> set[str]:
        return {k for k, ep in self.cfg.motions.items() if ep is not None and k in ALL_MOTIONS}

    def build_argv(self, motion: str, episode: int) -> list[str]:
        c = self.cfg
        root = c.root_for(motion)
        argv = [
            os.path.expanduser(c.replay_bin),
            f"--robot.type={c.robot_type}",
            f"--robot.port={c.port}",
            f"--robot.id={c.robot_id}",
            f"--dataset.repo_id={c.repo_id_for(motion)}",
            f"--dataset.episode={episode}",
        ]
        if root is not None:
            argv.append(f"--dataset.root={root}")
        argv.extend(c.extra_args)
        return argv

    def status(self) -> dict[str, Any]:
        issues: list[str] = []
        replay_bin = os.path.expanduser(self.cfg.replay_bin)
        if os.sep in replay_bin and not os.path.exists(replay_bin):
            issues.append(f"replay_bin not found: {replay_bin}")
        if not self.cfg.port or "XXXX" in self.cfg.port:
            issues.append("Set lerobot.port in config/robot.yaml (lerobot-find-port)")
        elif not os.path.exists(self.cfg.port):
            issues.append(f"Serial port not found: {self.cfg.port}")
        missing = [k for k in sorted(self.available_motions()) if (r := self.cfg.root_for(k)) and not r.exists()]
        if missing:
            issues.append(f"Dataset folder not found for {', '.join(missing)}")
        mapped = len(self.available_motions())
        if mapped < len(ALL_MOTIONS):
            issues.append(f"{len(ALL_MOTIONS) - mapped} of {len(ALL_MOTIONS)} motions have no episode yet")
        return {
            "mode": self.mode,
            "ok": not issues,
            "motions_mapped": mapped,
            "motions_total": len(ALL_MOTIONS),
            "port": self.cfg.port,
            "issues": issues,
        }

    async def execute(self, cmd: RobotCommand) -> ExecResult:
        episode = self.cfg.motions.get(cmd.motion_key)
        if episode is None:
            return ExecResult(ok=False, exit_code=None, duration_ms=0, error=f"No episode mapped for {cmd.motion_key}")
        argv = self.build_argv(cmd.motion_key, episode)
        started = time.monotonic()
        try:
            proc = await asyncio.create_subprocess_exec(
                *argv,
                stdin=asyncio.subprocess.DEVNULL,  # fail fast instead of hanging on a prompt
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
        except OSError as e:
            return ExecResult(ok=False, exit_code=None, duration_ms=0, error=f"Could not start {argv[0]}: {e}", episode=episode)
        try:
            out, _ = await asyncio.wait_for(proc.communicate(), timeout=self.cfg.timeout_s)
        except TimeoutError:
            proc.kill()
            out, _ = await proc.communicate()
            return ExecResult(
                ok=False,
                exit_code=proc.returncode,
                duration_ms=int((time.monotonic() - started) * 1000),
                log_tail=_tail(out),
                error=f"Timed out after {self.cfg.timeout_s:.0f}s",
                episode=episode,
            )
        ok = proc.returncode == 0
        return ExecResult(
            ok=ok,
            exit_code=proc.returncode,
            duration_ms=int((time.monotonic() - started) * 1000),
            log_tail=_tail(out),
            error=None if ok else f"lerobot-replay exited with code {proc.returncode}",
            episode=episode,
        )


def _tail(out: bytes | None) -> str:
    if not out:
        return ""
    lines = out.decode("utf-8", errors="replace").splitlines()
    return "\n".join(lines[-LOG_TAIL_LINES:])
