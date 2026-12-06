"""Claude models through the official Anthropic SDK (Messages API).

The eval runner speaks OpenAI-format messages (system message, image_url data URLs, text turns).
This client converts them to the Messages API shape, so Claude receives exactly the same system
prompt, instructions and photo as every other model.

Claude Fable 5.2 notes: thinking is always on (we ask for a readable summary so the trace is kept
like other models' reasoning), sampling parameters are not accepted (temperature is never sent),
and no server-side refusal fallback is enabled, so every scored reply really comes from the model
under test. A refusal comes back as finish_reason "refusal" with empty text.
"""

import asyncio
import base64
import re
import time
from typing import TYPE_CHECKING, Any

import anthropic

from .client import VLMError, VLMResult, build_messages

if TYPE_CHECKING:
    from .registry import ModelSpec

_RETRYABLE = (anthropic.RateLimitError, anthropic.APIConnectionError, anthropic.InternalServerError)
_DATA_URL = re.compile(r"^data:(image/[a-z+]+);base64,(.*)$", re.DOTALL)


def _content_blocks(content: Any) -> list[dict[str, Any]]:
    """OpenAI message content (string or parts) -> Messages API content blocks."""
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    blocks: list[dict[str, Any]] = []
    for part in content or []:
        kind = part.get("type")
        if kind == "text":
            blocks.append({"type": "text", "text": part.get("text", "")})
        elif kind == "image_url":
            url = (part.get("image_url") or {}).get("url", "")
            m = _DATA_URL.match(url)
            if m:
                blocks.append({"type": "image", "source": {"type": "base64", "media_type": m.group(1), "data": m.group(2)}})
            else:
                blocks.append({"type": "image", "source": {"type": "url", "url": url}})
        else:
            raise VLMError(f"Unsupported message part type {kind!r} for Claude", attempts=0)
    return blocks


def to_messages_api(messages: list[dict[str, Any]]) -> tuple[str | None, list[dict[str, Any]]]:
    """Splits OpenAI-format messages into (system text, Messages API messages)."""
    system_parts: list[str] = []
    out: list[dict[str, Any]] = []
    for msg in messages:
        role = msg.get("role")
        if role == "system":
            content = msg.get("content")
            system_parts.append(content if isinstance(content, str) else " ".join(b["text"] for b in _content_blocks(content) if b["type"] == "text"))
        elif role in ("user", "assistant"):
            out.append({"role": role, "content": _content_blocks(msg.get("content"))})
        else:
            raise VLMError(f"Unsupported message role {role!r} for Claude", attempts=0)
    return ("\n\n".join(system_parts) or None), out


class AnthropicClient:
    def __init__(self, spec: "ModelSpec"):
        self.spec = spec
        self._client = anthropic.AsyncAnthropic(
            api_key=spec.api_key, timeout=spec.timeout_s, max_retries=0  # retries are counted here
        )

    def request_params(self) -> dict[str, Any]:
        """What we send besides the messages. Recorded with every call for reproducibility."""
        s = self.spec
        params: dict[str, Any] = {
            "model": s.model,
            "max_tokens": s.max_tokens or 16000,
            "thinking": {"type": "adaptive", "display": "summarized"},
        }
        params.update(s.extra_body or {})  # e.g. output_config: {effort: high}
        return params

    async def complete(self, system_prompt: str, user_prompt: str, image_jpeg: bytes) -> VLMResult:
        return await self.chat(build_messages(system_prompt, user_prompt, image_jpeg, None))

    async def chat(self, messages: list[dict[str, Any]]) -> VLMResult:
        """Retries happen here, before anything is executed, so a retried call never repeats an action."""
        s = self.spec
        params = self.request_params()
        recorded = {**params, "provider": "anthropic"}
        system, api_messages = to_messages_api(messages)
        if system:
            params["system"] = system

        attempts = 0
        while True:
            attempts += 1
            started = time.monotonic()
            try:
                resp = await self._client.messages.create(messages=api_messages, **params)
                break
            except _RETRYABLE as e:
                if attempts > s.retries:
                    raise VLMError(f"{type(e).__name__}: {e}", attempts, recorded) from e
                await asyncio.sleep(2 * 2 ** (attempts - 1))
            except anthropic.APIStatusError as e:
                raise VLMError(f"HTTP {e.status_code}: {e.message}", attempts, recorded) from e
            except anthropic.AnthropicError as e:
                raise VLMError(f"{type(e).__name__}: {e}", attempts, recorded) from e

        latency_ms = int((time.monotonic() - started) * 1000)
        text = "".join(b.text for b in resp.content if b.type == "text")
        thinking = "\n".join(b.thinking for b in resp.content if b.type == "thinking" and b.thinking) or None
        return VLMResult(
            text=text,
            reasoning_trace=thinking,
            returned_model=resp.model,
            usage=resp.usage.model_dump() if resp.usage else None,
            latency_ms=latency_ms,
            attempts=attempts,
            finish_reason=resp.stop_reason,
            request_params=recorded,
        )
