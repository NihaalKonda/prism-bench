"""Reproduce every PRISMBench score and the leaderboard from saved traces. Offline: no model API
calls, no robot, no camera. Uses only the supplied grader (backend/grading/grader_common.py).

    make reproduce                                   # traces from the local database
    make reproduce TRACES=path/to/prismbench-traces.json
    uv run python -m app.tools.reproduce [TRACES] [--mode symbolic|verified] [--out DIR]

Writes to --out (default data/reproduced/):
  results-<mode>.json   leaderboard + every run's regraded result
  leaderboard-<mode>.csv
  runs.csv
  model_logs/<model>.json  latest completed run per task in the supplied example_model.json format,
                           so `python grading/grade_all.py <out>/model_logs/*.json` cross-checks it.
Exits non-zero if any regraded score differs from the score stored in the trace.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from ..evals import engine, leaderboard


def load_traces(path: Path | None) -> dict[str, Any]:
    if path is not None:
        return json.loads(path.read_text())
    from ..db import init_db
    from ..routes.evals import export_traces
    from ..settings import get_settings

    init_db(get_settings())
    return export_traces()


def regrade(trace: dict[str, Any]) -> dict[str, Any]:
    """Recomputes a run's grades from its records alone."""
    grade = engine.grade_symbolic(trace["task"], trace["records"])
    return {
        **trace,
        "grade": grade,
        "verified": engine.grade_verified(trace["task"], trace["records"], trace.get("review"), grade),
        "agreement": engine.agreement(grade, trace.get("review")),
    }


def _same(a: dict[str, Any] | None, b: dict[str, Any] | None) -> bool:
    return json.loads(json.dumps(a)) == json.loads(json.dumps(b))


def reproduce(data: dict[str, Any], mode: str = "symbolic") -> dict[str, Any]:
    traces = data["runs"]
    regraded = [regrade(t) for t in traces]
    mismatches = []
    for old, new in zip(traces, regraded):
        for key in ("grade", "verified"):
            if old.get(key) is not None and not _same(old.get(key), new.get(key)):
                mismatches.append({"run": old["id"], "field": key,
                                   "stored": (old.get(key) or {}).get("total") if key == "grade" else (old.get(key) or {}).get("status"),
                                   "reproduced": (new.get(key) or {}).get("total") if key == "grade" else (new.get(key) or {}).get("status")})
    if data.get("answer_key_version") not in (None, engine.ANSWER_KEY_VERSION):
        mismatches.append({"field": "answer_key_version", "stored": data["answer_key_version"], "reproduced": engine.ANSWER_KEY_VERSION})
    return {"traces": regraded, "leaderboard": leaderboard.build(regraded, mode), "mismatches": mismatches}


def model_logs(traces: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Latest completed run per (model, task) as grader-native model logs."""
    by_model: dict[str, dict[str, Any]] = {}
    for t in sorted(traces, key=lambda t: t.get("created_at") or ""):
        if t["status"] != "completed":
            continue
        entry = by_model.setdefault(t["model"]["key"], {"label": t["model"].get("label") or t["model"]["key"], "tasks": {}})
        entry["tasks"][t["task"]] = t["records"]
    return {key: engine.grader_log(v["label"], v["tasks"]) for key, v in by_model.items()}


def print_table(board: dict[str, Any]) -> None:
    head = f"{'Model':<28}" + "".join(f"{t['name'].split()[0] + ' /25':>14}" for t in board["tasks"]) + f"{'Total /100':>14}"
    print(f"PRISMBench leaderboard ({board['mode']})")
    print(head)
    print("-" * len(head))
    for r in board["rows"]:
        cells = []
        for t in board["tasks"]:
            cell = r["tasks"][t["id"]]
            cells.append(f"{cell['score']:.2f}" if cell["score"] is not None else cell["status"].replace("_", " "))
        total = f"{r['total']:.2f}" if r["total"] is not None else f"incomplete ({r['tasks_complete']}/4)"
        print(f"{r['vlm_label'][:27]:<28}" + "".join(f"{c:>14}" for c in cells) + f"{total:>14}")
    a = board["agreement"]
    if a["total"]:
        print(f"\nGrader-human agreement: {a['percent']}% ({a['matching']}/{a['total']} labels, {a['runs_reviewed']} run(s) reviewed)")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("traces", nargs="?", type=Path, help="prismbench-traces.json (default: read the local database)")
    p.add_argument("--mode", choices=["symbolic", "verified"], default="symbolic")
    p.add_argument("--out", type=Path, default=None)
    args = p.parse_args(argv)

    data = load_traces(args.traces)
    result = reproduce(data, args.mode)
    if args.out is None:
        from ..settings import get_settings

        args.out = get_settings().data_dir / "reproduced"
    out: Path = args.out
    (out / "model_logs").mkdir(parents=True, exist_ok=True)
    board = result["leaderboard"]
    runs = [{k: t.get(k) for k in ("id", "model", "task", "status", "grade", "verified", "agreement", "supplementary")} for t in result["traces"]]
    (out / f"results-{args.mode}.json").write_text(json.dumps({"leaderboard": board, "runs": runs, "mismatches": result["mismatches"]}, indent=2) + "\n")
    (out / f"leaderboard-{args.mode}.csv").write_text(leaderboard.to_csv(board))
    (out / "runs.csv").write_text(leaderboard.runs_csv(result["traces"]))
    for key, log in model_logs(result["traces"]).items():
        (out / "model_logs" / f"{re.sub(r'[^A-Za-z0-9_.-]', '_', key)}.json").write_text(json.dumps(log, indent=2) + "\n")

    print_table(board)
    print(f"\n{len(result['traces'])} run(s) regraded from saved traces. Wrote {out}/")
    if result["mismatches"]:
        print(f"\n{len(result['mismatches'])} stored result(s) differ from the reproduction:", file=sys.stderr)
        for m in result["mismatches"]:
            print(f"  {m}", file=sys.stderr)
        return 1
    print("All stored grades reproduced exactly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
