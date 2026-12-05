import io

from fastapi import APIRouter, Depends, HTTPException
from PIL import Image

from ..runtime import Runtime, get_runtime
from ..vlm.client import VLMError, models_match

router = APIRouter(prefix="/api/models", tags=["models"])

PING_SYSTEM = "You are a vision check. Answer with a single lowercase word."
PING_PROMPT = "What color fills this entire image?"


def _red_square() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (256, 256), (220, 30, 30)).save(buf, format="JPEG", quality=90)
    return buf.getvalue()


@router.get("")
def list_models(rt: Runtime = Depends(get_runtime)) -> list[dict]:
    return [spec.public() for spec in rt.registry.list()]


@router.post("/{key}/ping")
async def ping(key: str, rt: Runtime = Depends(get_runtime)) -> dict:
    """Sends a solid red image and checks the model names the color: proves the route does vision."""
    try:
        spec = rt.registry.get(key)
    except KeyError:
        raise HTTPException(404, f"Unknown model '{key}'") from None
    if not spec.ready:
        return {"ok": False, "error": "; ".join(spec.issues)}
    if spec.provider == "fake":
        return {"ok": True, "text": "red", "returned_model": "fake-heuristic", "model_match": True, "latency_ms": 0}
    try:
        result = await rt.registry.client(spec).complete(PING_SYSTEM, PING_PROMPT, _red_square())
    except VLMError as e:
        return {"ok": False, "error": str(e), "attempts": e.attempts}
    return {
        "ok": "red" in result.text.lower(),
        "text": result.text.strip()[:200],
        "returned_model": result.returned_model,
        "model_match": models_match(spec.model, result.returned_model),
        "latency_ms": result.latency_ms,
        "error": None if "red" in result.text.lower() else "Model did not name the color red",
    }
