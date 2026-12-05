from statistics import mean
from typing import Any

from .base import EvalResult


def _rate(values: list[bool]) -> float | None:
    return round(sum(values) / len(values), 4) if values else None


class PlaceholderEvaluator:
    """Stands in until the real eval is connected. Reports plain counts and rates only; no score."""

    name = "placeholder"

    async def evaluate(self, payload: dict[str, Any]) -> EvalResult:
        sessions = payload.get("sessions", [])
        responded = [s for s in sessions if s["plan"]["parse_ok"] is not None]
        labeled = [s for s in sessions if s["ground_truth"]["success"] is not None]
        latencies = [s["vlm"]["latency_ms"] for s in sessions if s["vlm"]["latency_ms"] is not None]
        command_counts = [len(s["plan"]["commands"]) for s in responded]
        metrics = {
            "sessions": len(sessions),
            "completed": sum(s["status"] == "completed" for s in sessions),
            "failed": sum(s["status"] == "failed" for s in sessions),
            "aborted": sum(s["status"] == "aborted" for s in sessions),
            "parse_ok_rate": _rate([bool(s["plan"]["parse_ok"]) for s in responded]),
            "plan_valid_rate": _rate([bool(s["plan"]["valid"]) for s in responded]),
            "claimed_infeasible": sum(s["plan"]["feasible"] is False for s in responded),
            "operator_labeled": len(labeled),
            "operator_pass_rate": _rate([bool(s["ground_truth"]["success"]) for s in labeled]),
            "avg_vlm_latency_ms": round(mean(latencies)) if latencies else None,
            "avg_commands": round(mean(command_counts), 2) if command_counts else None,
            "model_mismatches": sum(s["vlm"]["model_match"] is False for s in sessions),
        }
        return EvalResult(
            evaluator=self.name,
            status="not_connected",
            score=None,
            metrics=metrics,
            details={"note": "Real evaluator not connected yet. These are plain stats, not a score."},
        )
