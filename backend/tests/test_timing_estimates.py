"""Keep proxy timings identifiable through serialization and exports."""
import csv
import io
from types import SimpleNamespace

from app.evals import leaderboard
from app.evals.serialize import supplementary
from test_evals_engine import _trace


def test_estimated_timings_reach_leaderboard_and_csv_without_fake_records():
    run = SimpleNamespace(records=[], timings={
        "source": "estimated", "estimated_model_calls": 3,
        "estimated_avg_vlm_latency_ms": 1800, "total_ms": 48000,
    })
    sup = supplementary(run)
    assert sup["model_calls"] == 3
    assert sup["avg_vlm_latency_ms"] == 1800
    assert run.records == []
    trace = _trace("neon", "basic", total=25)
    trace.update(supplementary=sup, system_prompt={"version": "test"})
    board = leaderboard.build([trace])
    row = board["rows"][0]
    assert row["supplementary"]["timing_source"] == "estimated"
    assert row["supplementary"]["avg_evaluation_ms"] == 48000
    assert row["tasks"]["basic"]["timing_source"] == "estimated"
    for content in (leaderboard.to_csv(board), leaderboard.runs_csv([trace])):
        assert next(csv.DictReader(io.StringIO(content)))["timing_source"] == "estimated"


def test_recorded_latencies_take_precedence_over_estimate_fallback():
    run = SimpleNamespace(records=[{"plan_vlm": {"latency_ms": 250}}], timings={
        "estimated_model_calls": 3, "estimated_avg_vlm_latency_ms": 1800,
    })
    sup = supplementary(run)
    assert sup["avg_vlm_latency_ms"] == 250
    assert sup["model_calls"] == 1
    assert sup["timing_source"] == "measured"
