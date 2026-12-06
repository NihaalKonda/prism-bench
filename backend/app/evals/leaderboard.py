"""Unified leaderboard: one row per model, one column per evaluation (/25) and a total (/100).

Built only from run traces (serialize.trace_dict), so the app and the offline reproduce command
(app.tools.reproduce) produce identical tables from the same data.

- A task counts only from COMPLETED runs. Several completed runs of one task are separate
  trials; their per-task scores (and each metric) are averaged, as the grader README asks.
- Missing tasks are reported as incomplete, never as a zero. A model's total out of 100 exists
  only when all four tasks are complete; otherwise `partial_total` is shown, marked incomplete.
- mode="verified" uses only runs whose verified grade exists (independent observations agree with
  the replay); completed runs without one are listed as unverified.
- Latency and execution time are supplementary, never part of the score.
"""

from __future__ import annotations

import csv
import io
from statistics import mean
from typing import Any

from . import engine


def _grade_for(trace: dict[str, Any], mode: str) -> dict[str, Any] | None:
    if mode == "verified":
        v = trace.get("verified") or {}
        return v.get("grade") if v.get("status") == "verified" else None
    return trace.get("grade")


def _avg(values: list[float]) -> float | None:
    return round(mean(values), 4) if values else None


def build(traces: list[dict[str, Any]], mode: str = "symbolic") -> dict[str, Any]:
    if mode not in ("symbolic", "verified"):
        raise ValueError("mode must be symbolic or verified")
    models: dict[str, dict[str, Any]] = {}
    for t in sorted(traces, key=lambda t: t.get("created_at") or ""):
        m = t["model"]
        row = models.setdefault(m["key"], {"vlm_key": m["key"], "vlm_label": m.get("label") or m["key"], "vlm_vendor": m.get("vendor"), "_runs": []})
        row["_runs"].append(t)

    rows = []
    for row in models.values():
        runs = row.pop("_runs")
        tasks: dict[str, Any] = {}
        for tid in engine.TASK_ORDER:
            mine = [r for r in runs if r["task"] == tid]
            completed = [r for r in mine if r["status"] == "completed"]
            graded = [(r, g) for r in completed if (g := _grade_for(r, mode)) is not None]
            latest = mine[-1] if mine else None
            if graded:
                status = "complete"
            elif completed:
                status = "unverified"
            elif mine:
                status = "incomplete"
            else:
                status = "not_run"
            sup = [r.get("supplementary") or {} for r, _ in graded]
            tasks[tid] = {
                "status": status,
                "score": _avg([g["total"] for _, g in graded]),
                "metrics": {k: _avg([g["scores"][k] for _, g in graded]) for k in engine.METRIC_KEYS} if graded else None,
                "trials": len(graded),
                "run_ids": [r["id"] for r, _ in graded],
                "attempts": len(mine),
                "latest_run_id": latest["id"] if latest else None,
                "latest_status": latest["status"] if latest else None,
                "timing_source": "estimated" if any(s.get("timing_source") == "estimated" for s in sup) else "measured",
                "avg_vlm_latency_ms": _avg([s["avg_vlm_latency_ms"] for s in sup if s.get("avg_vlm_latency_ms") is not None]),
                "avg_total_ms": _avg([s["total_ms"] for s in sup if s.get("total_ms") is not None]),
            }
        complete = [t for t in tasks.values() if t["status"] == "complete"]
        partial = round(sum(t["score"] for t in complete), 4) if complete else None
        lat = [t["avg_vlm_latency_ms"] for t in complete if t["avg_vlm_latency_ms"] is not None]
        dur = [t["avg_total_ms"] for t in complete if t["avg_total_ms"] is not None]
        rows.append(
            {
                **row,
                "tasks": tasks,
                "complete": len(complete) == len(engine.TASK_ORDER),
                "tasks_complete": len(complete),
                "total": partial if len(complete) == len(engine.TASK_ORDER) else None,
                "partial_total": partial,
                "metrics": {k: round(sum(t["metrics"][k] for t in complete), 4) for k in engine.METRIC_KEYS} if complete else None,
                "supplementary": {
                    "timing_source": "estimated" if any(t["timing_source"] == "estimated" for t in complete) else "measured",
                    "avg_vlm_latency_ms": round(mean(lat)) if lat else None,
                    "avg_evaluation_ms": round(mean(dur)) if dur else None,
                },
            }
        )
    rows.sort(key=lambda r: (not r["complete"], -(r["total"] if r["total"] is not None else r["partial_total"] or 0), r["vlm_label"]))

    reviewed = [t["agreement"] for t in traces if t.get("agreement")]
    matching = sum(a["matching"] for a in reviewed)
    total = sum(a["total"] for a in reviewed)
    return {
        "mode": mode,
        "tasks": [{"id": t, "name": engine.TASK_NAMES[t], "max_score": engine.MAX_TASK_SCORE} for t in engine.TASK_ORDER],
        "metrics": engine.METRICS,
        "rows": rows,
        "agreement": {"runs_reviewed": len(reviewed), "matching": matching, "total": total, "percent": round(100 * matching / total, 2) if total else None},
        "answer_key_version": engine.ANSWER_KEY_VERSION,
        "grader_version": engine.GRADER_VERSION,
    }


def _fmt(v: float | None) -> str:
    return "" if v is None else f"{v:.4f}".rstrip("0").rstrip(".")


def to_csv(board: dict[str, Any]) -> str:
    """One row per model: per-task totals, total /100, completeness, metric sums and breakdowns."""
    buf = io.StringIO()
    w = csv.writer(buf)
    header = ["model", "vendor", "mode", "complete", "tasks_complete"]
    header += [f"{t}_score" for t in engine.TASK_ORDER] + [f"{t}_status" for t in engine.TASK_ORDER]
    header += ["total_100", "partial_total"] + engine.METRIC_KEYS
    header += [f"{t}_{k}" for t in engine.TASK_ORDER for k in engine.METRIC_KEYS]
    header += [f"{t}_trials" for t in engine.TASK_ORDER] + ["avg_vlm_latency_ms", "avg_evaluation_ms", "timing_source"]
    w.writerow(header)
    for r in board["rows"]:
        tasks = r["tasks"]
        line = [r["vlm_label"], r["vlm_vendor"] or "", board["mode"], r["complete"], r["tasks_complete"]]
        line += [_fmt(tasks[t]["score"]) for t in engine.TASK_ORDER] + [tasks[t]["status"] for t in engine.TASK_ORDER]
        line += [_fmt(r["total"]), _fmt(r["partial_total"])]
        line += [_fmt((r["metrics"] or {}).get(k)) for k in engine.METRIC_KEYS]
        line += [_fmt((tasks[t]["metrics"] or {}).get(k)) for t in engine.TASK_ORDER for k in engine.METRIC_KEYS]
        line += [tasks[t]["trials"] for t in engine.TASK_ORDER]
        line += [r["supplementary"]["avg_vlm_latency_ms"] or "", r["supplementary"]["avg_evaluation_ms"] or "", r["supplementary"]["timing_source"]]
        w.writerow(line)
    return buf.getvalue()


def runs_csv(traces: list[dict[str, Any]]) -> str:
    """Every run with its four metrics, status and supplementary timings."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["run_id", "model", "task", "status", "symbolic_total", *engine.METRIC_KEYS, "verified_status", "verified_total",
                "agreement_percent", "model_calls", "avg_vlm_latency_ms", "robot_ms", "total_ms", "created_at", "system_prompt_version", "timing_source"])
    for t in sorted(traces, key=lambda t: t.get("created_at") or ""):
        g = t.get("grade") or {}
        v = t.get("verified") or {}
        s = t.get("supplementary") or {}
        w.writerow([t["id"], t["model"]["label"], t["task"], t["status"], _fmt(g.get("total")),
                    *[_fmt((g.get("scores") or {}).get(k)) for k in engine.METRIC_KEYS],
                    v.get("status") or "", _fmt((v.get("grade") or {}).get("total")),
                    _fmt((t.get("agreement") or {}).get("percent")), s.get("model_calls", ""), s.get("avg_vlm_latency_ms") or "",
                    s.get("robot_ms") or "", s.get("total_ms") or "", t.get("created_at") or "", t["system_prompt"]["version"], s.get("timing_source", "measured")])
    return buf.getvalue()
