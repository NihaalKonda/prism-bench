from typing import Any, Protocol

from PIL import Image


class CameraError(RuntimeError):
    pass


class Camera(Protocol):
    mode: str

    def start(self) -> None: ...

    def stop(self) -> None: ...

    def status(self) -> dict[str, Any]: ...

    async def capture(self) -> Image.Image:
        """A fresh full frame (rotated, not cropped), taken after this call started."""
        ...

    async def stream_jpeg(self) -> bytes | None:
        """A small JPEG of the current view (rotated and cropped) for the live feed."""
        ...
