"""One client for every VLM: OpenAI-compatible Chat Completions (Vercel AI Gateway, Modal, ...).

The request is built ONLY from (system prompt, operator prompt, image). Ground truth and any
other session data never reach this module.
"""

import asyncio
import base64
import re
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Protocol

import openai
from openai import AsyncOpenAI

if TYPE_CHECKING:
    from .registry import ModelSpec


@dataclass
class VLMResult:
    text: str
    reasoning_trace: str | None
    returned_model: str | None
    usage: dict[str, Any] | None
    latency_ms: int
    attempts: int
    finish_reason: str | None
    request_params: dict[str, Any] = field(default_factory=dict)


class VLMError(Exception):
    def __init__(self, message: str, attempts: int, request_params: dict[str, Any] | None = None):
        super().__init__(message)
        self.attempts = attempts
        self.request_params = request_params or {}


class VLMClient(Protocol):
    async def complete(self, system_prompt: str, user_prompt: str, image_jpeg: bytes) -> VLMResult: ...

    async def chat(self, messages: list[dict[str, Any]]) -> VLMResult:
        """Multi-turn call (graded evaluations): OpenAI-format messages, sent as given."""
        ...


def image_part(image_jpeg: bytes, image_detail: str | None) -> dict[str, Any]:
    image_url: dict[str, Any] = {"url": "data:image/jpeg;base64," + base64.b64encode(image_jpeg).decode("ascii")}
    if image_detail:
        image_url["detail"] = image_detail
    return {"type": "image_url", "image_url": image_url}


def build_messages(system_prompt: str, user_prompt: str, image_jpeg: bytes, image_detail: str | None) -> list[dict[str, Any]]:
    return [
        {"role": "system", "content": system_prompt},
        {
            "role": "user",
            "content": [
                image_part(image_jpeg, image_detail),
                {"type": "text", "text": user_prompt},
            ],
        },
    ]


def _norm_model(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower().split("/")[-1])


def models_match(requested: str, returned: str | None) -> bool | None:
    """Loose check that the provider answered with the model we asked for (catches silent fallbacks)."""
    if not returned:
        return None
    a, b = _norm_model(requested), _norm_model(returned)
    return a == b or a in b or b in a


_RETRYABLE = (openai.RateLimitError, openai.APIConnectionError, openai.InternalServerError)


class OpenAICompatClient:
    def __init__(self, spec: "ModelSpec"):
        self.spec = spec
        self._client = AsyncOpenAI(
            base_url=spec.base_url,
            api_key=spec.api_key,
            default_headers=spec.extra_headers or None,
            timeout=spec.timeout_s,
            max_retries=0,  # retries are handled (and counted) here
        )

    def request_params(self) -> dict[str, Any]:
        """What we send besides the messages. Recorded with every session for reproducibility."""
        s = self.spec
        params: dict[str, Any] = {"model": s.model}
        if s.max_tokens:
            params[s.max_tokens_param] = s.max_tokens
        if s.temperature is not None:
            params["temperature"] = s.temperature
        return params

    async def complete(self, system_prompt: str, user_prompt: str, image_jpeg: bytes) -> VLMResult:
        return await self.chat(build_messages(system_prompt, user_prompt, image_jpeg, self.spec.image_detail))

    async def chat(self, messages: list[dict[str, Any]]) -> VLMResult:
        """Retries happen here, before anything is executed, so a retried call never repeats an action."""
        s = self.spec
        params = self.request_params()
        recorded = {**params, "base_url": s.base_url, "image_detail": s.image_detail, "extra_body": s.extra_body or None}

        attempts = 0
        started = time.monotonic()
        while True:
            attempts += 1
            started = time.monotonic()
            try:
                resp = await self._client.chat.completions.create(
                    messages=messages, extra_body=s.extra_body or None, **params
                )
                break
            except _RETRYABLE as e:
                if attempts > s.retries:
                    raise VLMError(f"{type(e).__name__}: {e}", attempts, recorded) from e
                await asyncio.sleep(2 * 2 ** (attempts - 1))
            except openai.APIStatusError as e:
                raise VLMError(f"HTTP {e.status_code}: {e.message}", attempts, recorded) from e
            except openai.OpenAIError as e:
                raise VLMError(f"{type(e).__name__}: {e}", attempts, recorded) from e

        latency_ms = int((time.monotonic() - started) * 1000)
        if not resp.choices:
            raise VLMError("Response had no choices", attempts, recorded)
        choice = resp.choices[0]
        msg = choice.message
        extra = msg.model_extra or {}
        reasoning = extra.get("reasoning_content") or extra.get("reasoning")
        if reasoning is not None and not isinstance(reasoning, str):
            reasoning = str(reasoning)
        return VLMResult(
            text=msg.content or "",
            reasoning_trace=reasoning,
            returned_model=resp.model,
            usage=resp.usage.model_dump() if resp.usage else None,
            latency_ms=latency_ms,
            attempts=attempts,
            finish_reason=choice.finish_reason,
            request_params=recorded,
        )
