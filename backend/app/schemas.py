"""Request bodies and JSON serializers for the API."""

from statistics import mean
from typing import Any

from pydantic import BaseModel, Field, field_validator

from .grid import normalize_cup_key
from .models import Benchmark, BenchSession
from .util import iso


def _clean_cup_state(value: dict[str, str] | None) -> dict[str, str] | None:
    if value is None:
        return None
    out: dict[str, str] = {}
    for k, v in value.items():
        key = normalize_cup_key(k)
        if key is None:
            raise ValueError(f"Unknown cup {k!r}; use (0,0), (1,0), (0,1) or (1,1)")
        text = str(v).strip()
        if len(text) > 64:
            raise ValueError("Cup labels must be at most 64 characters")
        if text:
            out[key] = text
    return out or None


class CreateBenchmark(BaseModel):
    vlm_key: str
    name: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=2000)


class CreateSession(BaseModel):
    prompt: str = Field(min_length=1, max_length=2000)
    repeat_of: str | None = None
    gt_initial_state: dict[str, str] | None = None

    @field_validator("prompt")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Prompt is empty")
        return v

    @field_validator("gt_initial_state")
    @classmethod
    def _cups(cls, v):  # noqa: ANN001
        return _clean_cup_state(v)


class GroundTruthPatch(BaseModel):
    """Only the fields present in the request body are changed; send null to clear one."""

    initial_state: dict[str, str] | None = None
    success: bool | None = None
    notes: str | None = Field(default=None, max_length=4000)

    @field_validator("initial_state")
    @classmethod
    def _cups(cls, v):  # noqa: ANN001
        return _clean_cup_state(v)


class SimStateIn(BaseModel):
    cups: dict[str, str]


def media_url(rel: str | None) -> str | None:
    return f"/media/{rel}" if rel else None


def session_dict(s: BenchSession, abort_requested: bool = False) -> dict[str, Any]:
    d = s.model_dump()
    for k in ("created_at", "started_at", "finished_at"):
        d[k] = iso(getattr(s, k))
    for k in ("initial_image", "initial_image_raw", "final_image", "final_image_raw"):
        d[f"{k}_url"] = media_url(getattr(s, k))
    d["abort_requested"] = abort_requested
    return d


def _rate(values: list[bool]) -> float | None:
    return round(sum(values) / len(values), 4) if values else None


def session_stats(sessions: list[BenchSession]) -> dict[str, Any]:
    labeled = [s for s in sessions if s.gt_success is not None]
    responded = [s for s in sessions if s.parse_ok is not None]
    latencies = [s.vlm_latency_ms for s in sessions if s.vlm_latency_ms is not None]
    return {
        "sessions": len(sessions),
        "completed": sum(s.status == "completed" for s in sessions),
        "failed": sum(s.status == "failed" for s in sessions),
        "aborted": sum(s.status == "aborted" for s in sessions),
        "labeled": len(labeled),
        "passed": sum(bool(s.gt_success) for s in labeled),
        "pass_rate": _rate([bool(s.gt_success) for s in labeled]),
        "parse_ok_rate": _rate([bool(s.parse_ok) for s in responded]),
        "avg_latency_ms": round(mean(latencies)) if latencies else None,
    }


def benchmark_dict(b: Benchmark, sessions: list[BenchSession], *, detail: bool = False, aborts: set[str] | None = None) -> dict[str, Any]:
    d: dict[str, Any] = {
        "id": b.id,
        "name": b.name,
        "notes": b.notes,
        "vlm_key": b.vlm_key,
        "vlm_label": b.vlm_label,
        "vlm_vendor": b.vlm_vendor,
        "vlm_model_id": b.vlm_model_id,
        "vlm_route": b.vlm_route,
        "system_prompt_version": b.system_prompt_version,
        "status": b.status,
        "started_at": iso(b.started_at),
        "ended_at": iso(b.ended_at),
        "eval_result": b.eval_result,
        "score": b.score,
        "stats": session_stats(sessions),
    }
    if detail:
        aborts = aborts or set()
        d["system_prompt"] = b.system_prompt
        d["vlm_config"] = b.vlm_config
        d["settings_snapshot"] = b.settings_snapshot
        d["sessions"] = [session_dict(s, s.id in aborts) for s in sorted(sessions, key=lambda s: s.seq)]
    return d


def leaderboard(benchmarks: list[Benchmark], sessions_by_bench: dict[str, list[BenchSession]]) -> list[dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    for b in sorted(benchmarks, key=lambda b: b.started_at):
        sessions = sessions_by_bench.get(b.id, [])
        row = rows.setdefault(
            b.vlm_key,
            {"vlm_key": b.vlm_key, "vlm_label": b.vlm_label, "vlm_vendor": b.vlm_vendor, "benchmarks": 0, "_sessions": [], "_scores": []},
        )
        row["benchmarks"] += 1
        row["_sessions"].extend(sessions)
        if b.score is not None:
            row["_scores"].append(b.score)
    out = []
    for row in rows.values():
        stats = session_stats(row.pop("_sessions"))
        scores = row.pop("_scores")
        out.append(
            {
                **row,
                "sessions": stats["sessions"],
                "labeled": stats["labeled"],
                "pass_rate": stats["pass_rate"],
                "parse_ok_rate": stats["parse_ok_rate"],
                "avg_latency_ms": stats["avg_latency_ms"],
                "best_score": max(scores) if scores else None,
                "latest_score": scores[-1] if scores else None,
            }
        )
    out.sort(key=lambda r: (r["best_score"] is None, -(r["best_score"] or 0), r["pass_rate"] is None, -(r["pass_rate"] or 0)))
    return out
