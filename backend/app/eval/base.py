from datetime import datetime, timezone
from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field


class EvalResult(BaseModel):
    evaluator: str
    status: Literal["scored", "not_connected", "error"]
    score: float | None = None  # headline number shown in History; None until a real eval exists
    metrics: dict[str, Any] = Field(default_factory=dict)
    per_session: list[dict[str, Any]] = Field(default_factory=list)
    details: dict[str, Any] = Field(default_factory=dict)
    evaluated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class Evaluator(Protocol):
    name: str

    async def evaluate(self, payload: dict[str, Any]) -> EvalResult:
        """payload is the benchmark export built by app.eval.payload.build_payload
        (schema_version 1): benchmark + model + system prompt, and for every session the
        prompt, image files, ground truth, raw VLM reply, parsed plan and execution log."""
        ...
