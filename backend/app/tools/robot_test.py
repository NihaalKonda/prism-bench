"""Play one recorded motion on the real arm, outside the UI.

  uv run python -m app.tools.robot_test pour_00_10
  uv run python -m app.tools.robot_test "POUR (0,0) -> (1,0)"
  uv run python -m app.tools.robot_test --list
  uv run python -m app.tools.robot_test pour_00_10 --dry-run   # print the lerobot-replay command only
"""

import argparse
import asyncio
import shlex
import sys

from ..robot.commands import ALL_MOTIONS, CommandError, RobotCommand, parse_command
from ..robot.lerobot_replay import LeRobotConfig, LeRobotReplayAdapter
from ..settings import get_settings


def _command_for(arg: str) -> RobotCommand:
    if arg in ALL_MOTIONS:  # pour_<x1><y1>_<x2><y2>
        a, b = arg.removeprefix("pour_").split("_")
        return parse_command(f"POUR ({a[0]},{a[1]}) -> ({b[0]},{b[1]})")
    return parse_command(arg)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("motion", nargs="?", help="motion key (pour_00_10) or command text")
    parser.add_argument("--list", action="store_true", help="show the motion -> episode map")
    parser.add_argument("--dry-run", action="store_true", help="print the command without running it")
    args = parser.parse_args()

    adapter = LeRobotReplayAdapter(LeRobotConfig.load(get_settings().config_dir / "robot.yaml"))
    if args.list or not args.motion:
        for key in ALL_MOTIONS:
            print(f"{key}: episode {adapter.cfg.motions.get(key)}")
        status = adapter.status()
        for issue in status["issues"]:
            print(f"! {issue}")
        return 0

    try:
        cmd = _command_for(args.motion)
    except CommandError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    episode = adapter.cfg.motions.get(cmd.motion_key)
    if episode is None:
        print(f"error: {cmd.motion_key} has no episode in config/robot.yaml", file=sys.stderr)
        return 2
    print(f"{cmd.describe()} -> {cmd.motion_key} (episode {episode})")
    print("$ " + shlex.join(adapter.build_argv(episode)))
    if args.dry_run:
        return 0
    result = asyncio.run(adapter.execute(cmd))
    print(result.log_tail)
    print(f"{'OK' if result.ok else 'FAILED'} in {result.duration_ms / 1000:.1f}s" + (f": {result.error}" if result.error else ""))
    return 0 if result.ok else 1


if __name__ == "__main__":
    sys.exit(main())
