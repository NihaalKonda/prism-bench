"""Play one recorded motion on the real arm, outside the UI.

  uv run python -m app.tools.robot_test A_to_B
  uv run python -m app.tools.robot_test "POUR A -> B"
  uv run python -m app.tools.robot_test --list
  uv run python -m app.tools.robot_test A_to_B --dry-run   # print the lerobot-replay command only
"""

import argparse
import asyncio
import shlex
import sys

from ..robot.commands import ALL_MOTIONS, CommandError, RobotCommand, parse_command
from ..robot.lerobot_replay import LeRobotConfig, LeRobotReplayAdapter
from ..settings import get_settings


def _command_for(arg: str) -> RobotCommand:
    if arg.upper().replace("_TO_", "_to_") in ALL_MOTIONS:  # A_to_B
        a, b = arg.upper().split("_TO_")
        return parse_command(f"POUR {a} -> {b}")
    return parse_command(arg)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("motion", nargs="?", help="motion key (A_to_B) or command text")
    parser.add_argument("--list", action="store_true", help="show the motion -> episode map")
    parser.add_argument("--dry-run", action="store_true", help="print the command without running it")
    args = parser.parse_args()

    adapter = LeRobotReplayAdapter(LeRobotConfig.load(get_settings().config_dir / "robot.yaml"))
    if args.list or not args.motion:
        for key in ALL_MOTIONS:
            root = adapter.cfg.root_for(key)
            print(f"{key}: episode {adapter.cfg.motions.get(key)}" + (f"  ({root})" if root else ""))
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
    print("$ " + shlex.join(adapter.build_argv(cmd.motion_key, episode)))
    if args.dry_run:
        return 0
    result = asyncio.run(adapter.execute(cmd))
    print(result.log_tail)
    print(f"{'OK' if result.ok else 'FAILED'} in {result.duration_ms / 1000:.1f}s" + (f": {result.error}" if result.error else ""))
    return 0 if result.ok else 1


if __name__ == "__main__":
    sys.exit(main())
