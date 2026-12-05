"""The benchmark payload handed to the evaluator; export.zip contains the same JSON."""

from pathlib import Path
from typing import Any

from ..models import Benchmark, BenchSession
from ..util import iso

SCHEMA_VERSION = 1


def _image(rel: str | None, sha256: str | None, images_dir: Path) -> dict[str, Any] | None:
    if not rel:
        return None
    # file: path inside export.zip under images/ (and under data/images on disk); path: absolute local path
    return {"file": rel, "path": str(images_dir / rel), "sha256": sha256}


def session_payload(s: BenchSession, images_dir: Path) -> dict[str, Any]:
    return {
        "id": s.id,
        "seq": s.seq,
        "prompt": s.prompt,
        "repeat_of": s.repeat_of,
        "status": s.status,
        "failure_kind": s.failure_kind,
        "skip_reason": s.skip_reason,
        "error": s.error,
        "created_at": iso(s.created_at),
        "started_at": iso(s.started_at),
        "finished_at": iso(s.finished_at),
        "timings": s.timings,
        "initial_image": _image(s.initial_image, s.initial_image_sha256, images_dir),  # exactly what the VLM saw
        "initial_image_raw": _image(s.initial_image_raw, None, images_dir),
        "final_image": _image(s.final_image, s.final_image_sha256, images_dir),
        "final_image_raw": _image(s.final_image_raw, None, images_dir),
        "ground_truth": {
            "initial_state": s.gt_initial_state,
            "success": s.gt_success,
            "notes": s.gt_notes,
        },
        "vlm": {
            "raw_text": s.vlm_raw_text,
            "reasoning_trace": s.vlm_reasoning_trace,
            "returned_model": s.vlm_returned_model,
            "model_match": s.vlm_model_match,
            "usage": s.vlm_usage,
            "latency_ms": s.vlm_latency_ms,
            "attempts": s.vlm_attempts,
            "finish_reason": s.vlm_finish_reason,
            "params": s.vlm_params,
        },
        "plan": {
            "parse_ok": s.parse_ok,
            "parse_error": s.parse_error,
            "observations": s.plan_observations,
            "reasoning": s.plan_reasoning,
            "feasible": s.plan_feasible,
            "commands": s.plan_commands,
            "valid": s.plan_valid,
        },
        "execution": s.execution,
    }


def build_payload(bench: Benchmark, sessions: list[BenchSession], images_dir: Path) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "benchmark": {
            "id": bench.id,
            "name": bench.name,
            "notes": bench.notes,
            "status": bench.status,
            "started_at": iso(bench.started_at),
            "ended_at": iso(bench.ended_at),
            "settings": bench.settings_snapshot,
        },
        "model": {
            "key": bench.vlm_key,
            "label": bench.vlm_label,
            "vendor": bench.vlm_vendor,
            "route": bench.vlm_route,
            "model_id": bench.vlm_model_id,
            "config": bench.vlm_config,
        },
        "system_prompt": {"version": bench.system_prompt_version, "text": bench.system_prompt},
        "sessions": [session_payload(s, images_dir) for s in sorted(sessions, key=lambda s: s.seq)],
    }
