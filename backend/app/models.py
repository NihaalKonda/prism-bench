"""SQLite tables. Nested data lives in JSON columns; always assign new objects to them
(SQLAlchemy does not track in-place mutation of JSON values)."""

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import JSON, Column, Text
from sqlmodel import Field, SQLModel

TERMINAL_STATUSES = {"completed", "failed", "aborted"}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return uuid.uuid4().hex[:12]


class Benchmark(SQLModel, table=True):
    id: str = Field(default_factory=new_id, primary_key=True)
    name: Optional[str] = None
    notes: Optional[str] = None

    vlm_key: str = Field(index=True)
    vlm_label: str
    vlm_vendor: Optional[str] = None
    vlm_model_id: str
    vlm_route: str
    vlm_config: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))

    system_prompt: str = Field(sa_column=Column(Text, nullable=False))
    system_prompt_version: str
    settings_snapshot: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))

    status: str = Field(default="active", index=True)  # active | ended | evaluated
    started_at: datetime = Field(default_factory=utcnow)
    ended_at: Optional[datetime] = None

    eval_result: Optional[dict[str, Any]] = Field(default=None, sa_column=Column(JSON))
    score: Optional[float] = None


class BenchSession(SQLModel, table=True):
    __tablename__ = "bench_session"

    id: str = Field(default_factory=new_id, primary_key=True)
    benchmark_id: str = Field(foreign_key="benchmark.id", index=True)
    seq: int
    prompt: str = Field(sa_column=Column(Text, nullable=False))
    repeat_of: Optional[str] = None

    # queued | capturing_initial | querying_vlm | executing | capturing_final | completed | failed | aborted
    status: str = Field(default="queued", index=True)
    failure_kind: Optional[str] = None  # camera | vlm_api | robot | internal
    skip_reason: Optional[str] = None  # parse_error | invalid_command | infeasible | no_commands | aborted
    error: Optional[str] = Field(default=None, sa_column=Column(Text))
    created_at: datetime = Field(default_factory=utcnow)
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    timings: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))

    # Paths relative to data/images. "initial_image" is exactly what the VLM saw.
    initial_image: Optional[str] = None
    initial_image_raw: Optional[str] = None
    initial_image_sha256: Optional[str] = None
    final_image: Optional[str] = None
    final_image_raw: Optional[str] = None
    final_image_sha256: Optional[str] = None

    vlm_raw_text: Optional[str] = Field(default=None, sa_column=Column(Text))
    vlm_reasoning_trace: Optional[str] = Field(default=None, sa_column=Column(Text))
    vlm_returned_model: Optional[str] = None
    vlm_model_match: Optional[bool] = None
    vlm_usage: Optional[dict[str, Any]] = Field(default=None, sa_column=Column(JSON))
    vlm_latency_ms: Optional[int] = None
    vlm_params: Optional[dict[str, Any]] = Field(default=None, sa_column=Column(JSON))
    vlm_attempts: Optional[int] = None
    vlm_finish_reason: Optional[str] = None

    parse_ok: Optional[bool] = None
    parse_error: Optional[str] = Field(default=None, sa_column=Column(Text))
    plan_observations: Optional[dict[str, Any]] = Field(default=None, sa_column=Column(JSON))
    plan_reasoning: Optional[str] = Field(default=None, sa_column=Column(Text))
    plan_feasible: Optional[bool] = None
    plan_commands: list[dict[str, Any]] = Field(default_factory=list, sa_column=Column(JSON))
    plan_valid: Optional[bool] = None

    execution: list[dict[str, Any]] = Field(default_factory=list, sa_column=Column(JSON))

    # Operator ground truth: stored for the eval, never sent to the VLM.
    gt_initial_state: Optional[dict[str, Any]] = Field(default=None, sa_column=Column(JSON))
    gt_success: Optional[bool] = None
    gt_notes: Optional[str] = Field(default=None, sa_column=Column(Text))
