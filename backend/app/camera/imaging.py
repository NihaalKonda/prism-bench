import hashlib
import io

from PIL import Image

Crop = tuple[float, float, float, float]


def parse_crop(value: str | None) -> Crop | None:
    """'x,y,w,h' with values in 0..1 -> tuple, or None for the full frame."""
    if not value:
        return None
    parts = [float(p) for p in value.split(",")]
    if len(parts) != 4:
        raise ValueError("CAMERA_CROP must be 'x,y,w,h'")
    x, y, w, h = parts
    if not (0 <= x < 1 and 0 <= y < 1 and 0 < w <= 1 - x + 1e-9 and 0 < h <= 1 - y + 1e-9):
        raise ValueError("CAMERA_CROP values must be normalized fractions inside the frame")
    return x, y, w, h


def apply_crop(img: Image.Image, crop: Crop | None) -> Image.Image:
    if crop is None:
        return img
    x, y, w, h = crop
    W, H = img.size
    return img.crop((round(x * W), round(y * H), round((x + w) * W), round((y + h) * H)))


def resize_max_edge(img: Image.Image, max_edge: int) -> Image.Image:
    if max(img.size) <= max_edge:
        return img
    scale = max_edge / max(img.size)
    return img.resize((round(img.width * scale), round(img.height * scale)), Image.Resampling.LANCZOS)


def encode_jpeg(img: Image.Image, quality: int = 90) -> bytes:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=quality, optimize=True)
    return buf.getvalue()


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def vlm_image(raw: Image.Image, crop: Crop | None, max_edge: int, quality: int) -> bytes:
    """The exact JPEG every VLM receives: cropped, downscaled, re-encoded."""
    return encode_jpeg(resize_max_edge(apply_crop(raw, crop), max_edge), quality)
