"""JSON views of evaluation runs for the evaluator UI and exports. Never sent to a model."""

from __future__ import annotations

from typing import Any

from ..models import EvalRun
from ..util import iso
from . import engine


def _media(rel: str | None) -> str | None:
    return f"/media/{rel}" if rel else None


def supplementary(run: EvalRun) -> dict[str, Any]:
    """Latency and execution time: reported alongside scores, never weighted into them."""
    latencies = []
    for rec in run.records or []:
        if rec.get("plan_vlm"):
            latencies.append(rec["plan_vlm"]["latency_ms"])
        latencies += [a["vlm"]["latency_ms"] for a in rec.get("actions", []) if a.get("vlm")]
    t = run.timings or {}
    return {
        "timing_source": t.get("source", "measured"),
        "model_calls": len(latencies) if latencies else t.get("estimated_model_calls", 0),
        "avg_vlm_latency_ms": round(sum(latencies) / len(latencies)) if latencies else t.get("estimated_avg_vlm_latency_ms"),
        "vlm_ms": t.get("vlm_ms"),
        "robot_ms": t.get("robot_ms"),
        "total_ms": t.get("total_ms"),
    }


def run_dict(run: EvalRun, abort_requested: bool = False, *, detail: bool = False) -> dict[str, Any]:
    grade = run.grade or {}
    d: dict[str, Any] = {
        "id": run.id,
        "suite_id": run.suite_id,
        "suite_index": run.suite_index,
        "vlm_key": run.vlm_key,
        "vlm_label": run.vlm_label,
        "vlm_vendor": run.vlm_vendor,
        "vlm_model_id": run.vlm_model_id,
        "vlm_route": run.vlm_route,
        "task_id": run.task_id,
        "task_name": engine.TASK_NAMES.get(run.task_id, run.task_id),
        "prompts_total": len(engine.instructions(run.task_id)),
        "prompts_done": sum(1 for r in run.records or [] if r.get("finished_at")),
        "status": run.status,
        "phase": run.phase,
        "current_prompt": run.current_prompt,
        "failure_kind": run.failure_kind,
        "error": run.error,
        "created_at": iso(run.created_at),
        "started_at": iso(run.started_at),
        "finished_at": iso(run.finished_at),
        "system_prompt_version": run.system_prompt_version,
        "answer_key_version": run.answer_key_version,
        "environment": run.environment,
        "notes": run.notes,
        "score": run.score,
        "scores": grade.get("scores"),
        "verified_status": (run.verified or {}).get("status"),
        "verified_score": ((run.verified or {}).get("grade") or {}).get("total"),
        "agreement": {k: v for k, v in (run.agreement or {}).items() if k != "items"} or None,
        "supplementary": supplementary(run),
        "initial_image_url": _media(run.initial_image),
        "final_image_url": _media(run.final_image),
        "abort_requested": abort_requested,
    }
    if detail:
        d.update(
            {
                "system_prompt": run.system_prompt,
                "vlm_config": run.vlm_config,
                "initial_image_raw_url": _media(run.initial_image_raw),
                "final_image_raw_url": _media(run.final_image_raw),
                "timings": run.timings,
                "records": run.records,
                "messages": run.messages,
                "grade": run.grade,
                "verified": run.verified,
                "review": run.review,
                "agreement": run.agreement,
                # Evaluator-side reference for this task, for the results view.
                "answer_key": engine.answer_key_for(run.task_id),
            }
        )
    return d


def trace_dict(run: EvalRun) -> dict[str, Any]:
    """Raw, self-contained trace of one run: everything needed to regrade it offline."""
    return {
        "id": run.id,
        "suite_id": run.suite_id,
        "model": {
            "key": run.vlm_key,
            "label": run.vlm_label,
            "vendor": run.vlm_vendor,
            "model_id": run.vlm_model_id,
            "route": run.vlm_route,
            "config": run.vlm_config,
        },
        "task": run.task_id,
        "task_name": engine.TASK_NAMES.get(run.task_id, run.task_id),
        "status": run.status,
        "failure_kind": run.failure_kind,
        "error": run.error,
        "created_at": iso(run.created_at),
        "started_at": iso(run.started_at),
        "finished_at": iso(run.finished_at),
        "environment": run.environment,
        "system_prompt": {"version": run.system_prompt_version, "text": run.system_prompt},
        "answer_key_version": run.answer_key_version,
        "initial_image": {"file": run.initial_image, "sha256": run.initial_image_sha256} if run.initial_image else None,
        "final_image": {"file": run.final_image, "sha256": run.final_image_sha256} if run.final_image else None,
        "messages": run.messages,
        "records": run.records,
        "review": run.review,
        "timings": run.timings,
        "supplementary": supplementary(run),
        "grade": run.grade,
        "verified": run.verified,
        "agreement": run.agreement,
    }
