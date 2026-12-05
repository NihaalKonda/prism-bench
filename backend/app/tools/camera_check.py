"""Find the overhead webcam: tries camera indices and saves one frame from each.

  uv run python -m app.tools.camera_check            # indices 0-5
  uv run python -m app.tools.camera_check --max 8

Open the saved images, pick the overhead view, and set CAMERA_INDEX (and CAMERA_ROTATE so
the robot is at the bottom of the image) in backend/.env.
"""

import argparse
import sys
import time

import cv2

from ..settings import get_settings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--max", type=int, default=5, help="highest index to try")
    args = parser.parse_args()

    out_dir = get_settings().data_dir / "camera_check"
    out_dir.mkdir(parents=True, exist_ok=True)
    found = 0
    for index in range(args.max + 1):
        cap = cv2.VideoCapture(index)
        if not cap.isOpened():
            print(f"[{index}] not available")
            continue
        frame = None
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:  # let auto-exposure settle
            ok, f = cap.read()
            if ok:
                frame = f
        cap.release()
        if frame is None:
            print(f"[{index}] opened but returned no frames")
            continue
        path = out_dir / f"index_{index}.jpg"
        cv2.imwrite(str(path), frame)
        h, w = frame.shape[:2]
        print(f"[{index}] {w}x{h} -> {path}")
        found += 1
    if not found:
        print("No cameras found. On macOS, allow camera access for your terminal in System Settings > Privacy & Security > Camera.")
    return 0 if found else 1


if __name__ == "__main__":
    sys.exit(main())
