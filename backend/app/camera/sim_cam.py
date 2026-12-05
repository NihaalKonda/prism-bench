import asyncio
from typing import Any

from PIL import Image

from ..sim.world import SimWorld
from .imaging import encode_jpeg


class SimCamera:
    """Renders the simulated cup grid from above."""

    mode = "sim"

    def __init__(self, world: SimWorld):
        self.world = world
        self._stream_cache: tuple[int, bytes] | None = None

    def start(self) -> None:
        pass

    def stop(self) -> None:
        pass

    def status(self) -> dict[str, Any]:
        return {"mode": self.mode, "ok": True, "resolution": "1280x960", "error": None}

    async def capture(self) -> Image.Image:
        return await asyncio.to_thread(self.world.render)

    async def stream_jpeg(self) -> bytes | None:
        version = self.world.version
        if self._stream_cache is None or self._stream_cache[0] != version:
            img = await asyncio.to_thread(self.world.render, 640, 480)
            self._stream_cache = (version, encode_jpeg(img, 80))
        return self._stream_cache[1]
