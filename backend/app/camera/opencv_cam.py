"""Overhead USB webcam via OpenCV.

A background thread keeps reading frames so a capture is never a stale buffered frame,
and the live MJPEG feed always has something to show.
"""

import asyncio
import logging
import threading
import time
from typing import Any

import cv2
from PIL import Image

from .base import CameraError
from .imaging import Crop, apply_crop, encode_jpeg, resize_max_edge

log = logging.getLogger(__name__)

_ROTATIONS = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}
STREAM_MAX_EDGE = 960


class OpenCVCamera:
    mode = "opencv"

    def __init__(self, index: int, width: int | None, height: int | None, rotate: int, crop: Crop | None):
        self.index = index
        self.width = width
        self.height = height
        self.rotate = rotate
        self.crop = crop
        self._lock = threading.Lock()
        self._frame = None  # latest BGR ndarray
        self._frame_ts = 0.0
        self._error: str | None = "starting"
        self._running = False
        self._thread: threading.Thread | None = None

    # --- lifecycle -----------------------------------------------------------
    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, name="camera", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._thread:
            self._thread.join(timeout=3)

    def _open(self) -> "cv2.VideoCapture":
        cap = cv2.VideoCapture(self.index)
        if self.width:
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        if self.height:
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        if not cap.isOpened():
            cap.release()
            raise CameraError(
                f"Could not open camera index {self.index}. Check the cable, the index "
                "(app.tools.camera_check) and the terminal's camera permission."
            )
        return cap

    def _loop(self) -> None:
        cap = None
        while self._running:
            if cap is None:
                try:
                    cap = self._open()
                except CameraError as e:
                    self._set_error(str(e))
                    time.sleep(2)
                    continue
            ok, frame = cap.read()
            if not ok or frame is None:
                self._set_error("Camera stopped delivering frames; reopening")
                cap.release()
                cap = None
                time.sleep(1)
                continue
            with self._lock:
                self._frame = frame
                self._frame_ts = time.monotonic()
                self._error = None
        if cap is not None:
            cap.release()

    def _set_error(self, msg: str) -> None:
        if msg != self._error:
            log.warning(msg)
        with self._lock:
            self._error = msg

    # --- frames --------------------------------------------------------------
    def _to_image(self, frame) -> Image.Image:  # noqa: ANN001
        if self.rotate in _ROTATIONS:
            frame = cv2.rotate(frame, _ROTATIONS[self.rotate])
        return Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))

    async def capture(self, timeout: float = 4.0) -> Image.Image:
        requested = time.monotonic()
        while time.monotonic() - requested < timeout:
            with self._lock:
                frame, ts, err = self._frame, self._frame_ts, self._error
            if frame is not None and ts > requested and err is None:
                return await asyncio.to_thread(self._to_image, frame.copy())
            await asyncio.sleep(0.03)
        raise CameraError(self._error or f"No fresh frame from camera {self.index} within {timeout:.0f}s")

    async def stream_jpeg(self) -> bytes | None:
        with self._lock:
            frame = self._frame
        if frame is None:
            return None

        def encode() -> bytes:
            img = resize_max_edge(apply_crop(self._to_image(frame), self.crop), STREAM_MAX_EDGE)
            return encode_jpeg(img, 75)

        return await asyncio.to_thread(encode)

    def status(self) -> dict[str, Any]:
        with self._lock:
            frame, ts, err = self._frame, self._frame_ts, self._error
        fresh = frame is not None and time.monotonic() - ts < 2.5
        resolution = None
        if frame is not None:
            h, w = frame.shape[:2]
            resolution = f"{h}x{w}" if self.rotate in (90, 270) else f"{w}x{h}"
        return {
            "mode": self.mode,
            "ok": fresh and err is None,
            "index": self.index,
            "resolution": resolution,
            "rotate": self.rotate,
            "crop": self.crop,
            "error": err if not fresh else None,
        }
