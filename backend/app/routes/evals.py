"""Graded PRISMBench evaluations: run, watch, review, regrade, leaderboard and exports."""

from __future__ import annotations

import asyncio
import json
import shutil
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlmodel import col, select
from sse_starlette.sse import EventSourceResponse

from ..db import db
from ..evals import engine, leaderboard
from ..evals.protocol import render_eval_system_prompt
from ..evals.runner import EVAL_TERMINAL, auto_environment, bus_key, run_suite
from ..evals.serialize import run_dict, trace_dict
from ..models import TERMINAL_STATUSES, BenchSession, EvalRun, new_id, utcnow
from ..runtime import Runtime, get_runtime
from ..util import iso

router = APIRouter(prefix="/api/evals", tags=["evals"])


class StartRuns(BaseModel):
    vlm_key: str
    # Default: the whole benchmark, all four evaluations in order.
    task_ids: list[str] = Field(default_factory=lambda: list(engine.TASK_ORDER), min_length=1, max_length=4)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("task_ids")
    @classmethod
    def _tasks(cls, v: list[str]) -> list[str]:
        unknown = [t for t in v if t not in engine.TASK_ORDER]
        if unknown:
            raise ValueError(f"Unknown evaluation(s): {', '.join(unknown)}")
        if len(set(v)) != len(v):
            raise ValueError("Each evaluation may appear once")
        return [t for t in engine.TASK_ORDER if t in v]


class PromptReview(BaseModel):
    after: dict[str, str] | None = None
    goal: bool | None = None


class ReviewIn(BaseModel):
    """Independent evaluator labels. Stored for verification and agreement only."""

    initial: dict[str, str] | None = None
    prompts: dict[str, PromptReview] | None = None
    notes: str | None = Field(default=None, max_length=4000)
    reviewer: str | None = Field(default=None, max_length=120)

    @field_validator("initial")
    @classmethod
    def _cups(cls, v: dict[str, str] | None) -> dict[str, str] | None:
        return _clean_cups(v)


def _clean_cups(v: dict[str, str] | None) -> dict[str, str] | None:
    if v is None:
        return None
    out = {}
    for k, label in v.items():
        cup = str(k) if str(k) in engine.CUP_TO_GRID else engine.GRID_TO_CUP.get(str(k).replace(" ", ""))
        if cup is None:
            raise ValueError(f"Unknown cup {k!r}; use 1-4")
        if label is None or not str(label).strip():
            continue
        norm = engine.to_grader_label(label)
        if norm is None:
            raise ValueError(f"Cup {cup}: {label!r} is not one of {', '.join(engine.COLOR_LABELS)}")
        out[cup] = norm
    return out or None


def _get(run_id: str) -> EvalRun:
    with db() as s:
        row = s.get(EvalRun, run_id)
    if row is None:
        raise HTTPException(404, "Evaluation run not found")
    return row


def _all_runs() -> list[EvalRun]:
    with db() as s:
        return list(s.exec(select(EvalRun).order_by(col(EvalRun.created_at))).all())


def _busy(rt: Runtime) -> str | None:
    with db() as s:
        if s.exec(select(EvalRun).where(col(EvalRun.status).not_in(EVAL_TERMINAL))).first() is not None:
            return "An evaluation is already running"
        if s.exec(select(BenchSession).where(col(BenchSession.status).not_in(TERMINAL_STATUSES))).first() is not None:
            return "A free-form session is running"
    return "The robot is busy" if rt.robot_lock.locked() else None


@router.get("/tasks")
def tasks(rt: Runtime = Depends(get_runtime)) -> dict:
    _, version = render_eval_system_prompt(rt.settings)
    return {
        "tasks": engine.task_catalog(),
        "metrics": engine.METRICS,
        "auto_environment": auto_environment(rt),
        "system_prompt_version": version,
        "answer_key_version": engine.ANSWER_KEY_VERSION,
        "grader_version": engine.GRADER_VERSION,
        "max_action_turns": rt.settings.eval_max_action_turns,
    }


@router.get("/system-prompt")
def system_prompt(rt: Runtime = Depends(get_runtime)) -> dict:
    text, version = render_eval_system_prompt(rt.settings)
    return {"text": text, "version": version}


@router.post("/runs", status_code=201)
async def start_runs(body: StartRuns, rt: Runtime = Depends(get_runtime)) -> dict:
    try:
        spec = rt.registry.get(body.vlm_key)
    except KeyError:
        raise HTTPException(404, f"Unknown model '{body.vlm_key}'") from None
    if not spec.ready:
        raise HTTPException(422, f"{spec.label} is not configured: {'; '.join(spec.issues)}")
    auto = auto_environment(rt)
    if not auto:
        robot = rt.robot.status()
        if not robot.get("ok"):
            raise HTTPException(409, f"Robot not ready: {'; '.join(robot.get('issues') or [])}")
        camera = rt.camera.status()
        if not camera.get("ok"):
            raise HTTPException(409, f"Camera not ready: {camera.get('error')}")
    if busy := _busy(rt):
        raise HTTPException(409, busy)

    st = rt.settings
    text, version = render_eval_system_prompt(st)
    suite_id = new_id()
    env = {
        "camera_mode": st.camera_mode,
        "robot_mode": st.robot_mode,
        "prepared_by": "simulator" if auto else "operator",
        "environment_confirmed": False,
        "confirmed_at": None,
        "max_action_turns": st.eval_max_action_turns,
        "settle_seconds": st.settle_seconds,
        "vlm_image_max_edge": st.vlm_image_max_edge,
        "vlm_image_quality": st.vlm_image_quality,
        "camera_crop": list(rt.crop) if rt.crop else None,
        "grader_version": engine.GRADER_VERSION,
    }
    rows = []
    with db() as s:
        for i, tid in enumerate(body.task_ids):
            row = EvalRun(
                suite_id=suite_id,
                suite_index=i,
                vlm_key=spec.key,
                vlm_label=spec.label,
                vlm_vendor=spec.vendor,
                vlm_model_id=spec.model,
                vlm_route=spec.route,
                vlm_config=spec.public(),
                task_id=tid,
                system_prompt=text,
                system_prompt_version=version,
                answer_key_version=engine.ANSWER_KEY_VERSION,
                environment=env,
                notes=(body.notes or "").strip() or None,
            )
            s.add(row)
            rows.append(row)
        s.commit()
    # Pressing Run eval confirms the cups are set up for the first evaluation.
    with db() as s:
        first = s.get(EvalRun, rows[0].id)
        first.environment = {**env, "environment_confirmed": True, "confirmed_at": iso(utcnow())}
        s.add(first)
        s.commit()
    for row in rows:
        rt.abort_event(row.id)
    rt.spawn(run_suite(rt, [r.id for r in rows]))
    return suite_dict(suite_id, rt)


def suite_dict(suite_id: str, rt: Runtime) -> dict[str, Any]:
    """Every evaluation started together for one model, with the total out of 100."""
    with db() as s:
        rows = list(s.exec(select(EvalRun).where(EvalRun.suite_id == suite_id).order_by(col(EvalRun.suite_index))).all())
    if not rows:
        raise HTTPException(404, "Suite not found")
    return _results_dict(rows, suite_id, rt)


def _results_dict(rows: list[EvalRun], suite_id: str, rt: Runtime) -> dict[str, Any]:
    done = [r for r in rows if r.status == "completed"]
    all_four = {r.task_id for r in done} == set(engine.TASK_ORDER)
    return {
        "suite_id": suite_id,
        "vlm_key": rows[0].vlm_key,
        "vlm_label": rows[0].vlm_label,
        "vlm_vendor": rows[0].vlm_vendor,
        "vlm_model_id": rows[0].vlm_model_id,
        "vlm_route": rows[0].vlm_route,
        "created_at": iso(rows[0].created_at),
        "live": any(r.status not in EVAL_TERMINAL for r in rows),
        "complete": all_four,
        "total": round(sum(r.score or 0 for r in done), 4) if all_four else None,
        "partial_total": round(sum(r.score or 0 for r in done), 4) if done else None,
        "evaluations_completed": len(done),
        "runs": [run_dict(r, rt.abort_requested(r.id), detail=True) for r in rows],
    }


@router.get("/suites/latest")
def latest_suite(vlm_key: str | None = None, include_history: bool = False, rt: Runtime = Depends(get_runtime)) -> dict | None:
    with db() as s:
        q = select(EvalRun).where(col(EvalRun.suite_id).is_not(None))
        if vlm_key:
            q = q.where(EvalRun.vlm_key == vlm_key)
        rows = list(s.exec(q.order_by(col(EvalRun.created_at).desc(), col(EvalRun.id).desc())).all())
    if not rows:
        return None
    latest = rows[0]
    if not include_history:
        return suite_dict(latest.suite_id, rt)
    mine = [r for r in rows if r.vlm_key == latest.vlm_key]
    active = next((r for r in mine if r.status not in EVAL_TERMINAL), None)
    if active:
        return suite_dict(active.suite_id, rt)
    # A retry is a separate suite. Reunite the latest result for each task for browsing.
    by_task: dict[str, EvalRun] = {}
    for row in mine:
        if row.status != "superseded":
            by_task.setdefault(row.task_id, row)
    chosen = [by_task[t] for t in engine.TASK_ORDER if t in by_task]
    return _results_dict(chosen, latest.suite_id, rt) if chosen else None


@router.get("/suites/{suite_id}")
def get_suite(suite_id: str, rt: Runtime = Depends(get_runtime)) -> dict:
    return suite_dict(suite_id, rt)


@router.post("/suites/{suite_id}/abort")
def abort_suite(suite_id: str, rt: Runtime = Depends(get_runtime)) -> dict:
    """Soft stop for the whole suite: the running evaluation stops between model turns (a pour that
    has started always finishes) and the ones not started yet are not run."""
    with db() as s:
        rows = s.exec(select(EvalRun).where(EvalRun.suite_id == suite_id)).all()
    if not rows:
        raise HTTPException(404, "Suite not found")
    for r in rows:
        if r.status not in EVAL_TERMINAL:
            rt.abort_event(r.id).set()
    return suite_dict(suite_id, rt)


@router.post("/suites/{suite_id}/resume")
def resume_suite(suite_id: str, rt: Runtime = Depends(get_runtime)) -> dict:
    """Resume eval: the cups are reset; start the suite's next evaluation."""
    with db() as s:
        row = s.exec(select(EvalRun).where(EvalRun.suite_id == suite_id, EvalRun.status == "awaiting_setup")).first()
    if row is None or row.id not in rt.setups:
        raise HTTPException(409, "Nothing is waiting to resume")
    rt.setups[row.id].set()
    return suite_dict(suite_id, rt)


@router.post("/runs/{run_id}/setup-confirmed")
def confirm_setup(run_id: str, rt: Runtime = Depends(get_runtime)) -> dict:
    """Resume eval: the operator has reset the cups to this evaluation's starting layout."""
    row = _get(run_id)
    if row.status != "awaiting_setup" or run_id not in rt.setups:
        raise HTTPException(409, "This evaluation is not waiting for setup")
    rt.setups[run_id].set()
    return run_dict(row, detail=True)


@router.get("/runs")
def list_runs(vlm_key: str | None = None, task_id: str | None = None, rt: Runtime = Depends(get_runtime)) -> list[dict]:
    runs = [r for r in reversed(_all_runs()) if (vlm_key is None or r.vlm_key == vlm_key) and (task_id is None or r.task_id == task_id)]
    return [run_dict(r, rt.abort_requested(r.id)) for r in runs]


@router.get("/runs/{run_id}")
def get_run(run_id: str, rt: Runtime = Depends(get_runtime)) -> dict:
    return run_dict(_get(run_id), rt.abort_requested(run_id), detail=True)


@router.get("/runs/{run_id}/events")
async def run_events(run_id: str, request: Request, rt: Runtime = Depends(get_runtime)) -> EventSourceResponse:
    """SSE: a full run snapshot now, then one on every change; closes after a terminal status."""
    _get(run_id)

    async def events():
        q = rt.bus.subscribe(bus_key(run_id))
        try:
            row = _get(run_id)
            yield {"event": "update", "data": json.dumps(run_dict(row, rt.abort_requested(run_id), detail=True))}
            if row.status in EVAL_TERMINAL:
                return
            while True:
                try:
                    data = await asyncio.wait_for(q.get(), timeout=20)
                except TimeoutError:
                    if await request.is_disconnected():
                        return
                    continue
                yield {"event": "update", "data": json.dumps(data)}
                if data["status"] in EVAL_TERMINAL:
                    return
        finally:
            rt.bus.unsubscribe(bus_key(run_id), q)

    return EventSourceResponse(events(), ping=15)


@router.post("/runs/{run_id}/retry", status_code=201)
async def retry_run(run_id: str, rt: Runtime = Depends(get_runtime)) -> dict:
    """Runs one evaluation again for the same model, as its own one-evaluation suite. The old run
    is marked superseded: it stays viewable but no longer counts on the leaderboard. Starting the
    retry confirms the cups are set to that evaluation's starting setup."""
    with db() as s:
        old = s.get(EvalRun, run_id)
        if old is None:
            raise HTTPException(404, "Evaluation not found")
        if old.status not in EVAL_TERMINAL or old.status == "superseded":
            raise HTTPException(409, "Only a finished evaluation that has not already been retried can be retried")
        vlm_key, task_id = old.vlm_key, old.task_id
    suite = await start_runs(StartRuns(vlm_key=vlm_key, task_ids=[task_id], notes=f"Retry of evaluation {run_id}"), rt)
    with db() as s:
        old = s.get(EvalRun, run_id)
        old.status = "superseded"
        old.error = f"Replaced by a retry (evaluation {suite['runs'][0]['id']}); not counted on the leaderboard"
        s.add(old)
        s.commit()
    return suite


@router.post("/runs/{run_id}/abort")
def abort_run(run_id: str, rt: Runtime = Depends(get_runtime)) -> dict:
    """Soft abort: honoured between model turns. A pour already started always finishes."""
    row = _get(run_id)
    if row.status in EVAL_TERMINAL:
        raise HTTPException(409, "Evaluation already finished")
    rt.abort_event(run_id).set()
    data = run_dict(row, True, detail=True)
    rt.bus.publish(bus_key(run_id), data)
    return data


def _regrade(row: EvalRun) -> dict[str, Any]:
    grade = engine.grade_symbolic(row.task_id, row.records or [])
    return {
        "grade": grade,
        "score": grade["total"],
        "verified": engine.grade_verified(row.task_id, row.records or [], row.review, grade),
        "agreement": engine.agreement(grade, row.review),
    }


@router.patch("/runs/{run_id}/review")
def review_run(run_id: str, body: ReviewIn, rt: Runtime = Depends(get_runtime)) -> dict:
    """Evaluator-side human labels: observed cups before/after each instruction and the goal verdict.
    Feeds verified mode and grader-human agreement. Never reaches a model."""
    provided = body.model_fields_set
    with db() as s:
        row = s.get(EvalRun, run_id)
        if row is None:
            raise HTTPException(404, "Evaluation run not found")
        if row.status not in EVAL_TERMINAL:
            raise HTTPException(409, "Review after the evaluation has finished")
        review = dict(row.review or {})
        if "initial" in provided:
            review["initial"] = body.initial
        if "prompts" in provided:
            prompts = dict(review.get("prompts") or {})
            n = len(engine.instructions(row.task_id))
            for key, lab in (body.prompts or {}).items():
                if not key.isdigit() or not 1 <= int(key) <= n:
                    raise HTTPException(422, f"Instruction {key!r} does not exist (1-{n})")
                try:
                    after = _clean_cups(lab.after)
                except ValueError as e:
                    raise HTTPException(422, str(e)) from e
                prompts[key] = {"after": after, "goal": lab.goal}
            review["prompts"] = prompts
        if "notes" in provided:
            review["notes"] = (body.notes or "").strip() or None
        if "reviewer" in provided:
            review["reviewer"] = (body.reviewer or "").strip() or None
        review["updated_at"] = iso(utcnow())
        row.review = review
        for k, v in _regrade(row).items():
            setattr(row, k, v)
        s.add(row)
        s.commit()
    return run_dict(row, detail=True)


@router.post("/runs/{run_id}/regrade")
def regrade_run(run_id: str) -> dict:
    """Recomputes every grade from the saved trace only: no model call, no robot."""
    with db() as s:
        row = s.get(EvalRun, run_id)
        if row is None:
            raise HTTPException(404, "Evaluation run not found")
        if row.status not in EVAL_TERMINAL:
            raise HTTPException(409, "The evaluation is still running")
        for k, v in _regrade(row).items():
            setattr(row, k, v)
        s.add(row)
        s.commit()
    return run_dict(row, detail=True)


@router.delete("/runs/{run_id}")
def delete_run(run_id: str, rt: Runtime = Depends(get_runtime)) -> dict:
    row = _get(run_id)
    if row.status not in EVAL_TERMINAL:
        raise HTTPException(409, "The evaluation is still running")
    with db() as s:
        s.delete(s.get(EvalRun, run_id))
        s.commit()
    shutil.rmtree(rt.settings.images_dir / "evals" / run_id, ignore_errors=True)
    return {"ok": True}


@router.get("/runs/{run_id}/trace.json")
def run_trace(run_id: str) -> Response:
    row = _get(run_id)
    return _download(json.dumps(trace_dict(row), indent=2), f"prismbench-{row.vlm_key}-{row.task_id}-{row.id}.json", "application/json")


@router.get("/leaderboard")
def get_leaderboard(mode: Literal["symbolic", "verified"] = "symbolic") -> dict:
    return leaderboard.build([trace_dict(r) for r in _all_runs()], mode)


def _download(content: str, filename: str, media_type: str) -> Response:
    return Response(content=content, media_type=media_type, headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def export_traces() -> dict[str, Any]:
    return {
        "schema": "prismbench-traces/1",
        "exported_at": iso(utcnow()),
        "answer_key_version": engine.ANSWER_KEY_VERSION,
        "grader_version": engine.GRADER_VERSION,
        "runs": [trace_dict(r) for r in _all_runs()],
    }


@router.get("/export/traces.json")
def export_traces_json() -> Response:
    return _download(json.dumps(export_traces(), indent=2), "prismbench-traces.json", "application/json")


@router.get("/export/results.json")
def export_results_json(mode: Literal["symbolic", "verified"] = "symbolic") -> Response:
    traces = [trace_dict(r) for r in _all_runs()]
    board = leaderboard.build(traces, mode)
    runs = [{k: t[k] for k in ("id", "model", "task", "status", "grade", "verified", "agreement", "supplementary", "created_at")} for t in traces]
    return _download(json.dumps({"leaderboard": board, "runs": runs}, indent=2), f"prismbench-results-{mode}.json", "application/json")


@router.get("/export/results.csv")
def export_results_csv(mode: Literal["symbolic", "verified"] = "symbolic") -> Response:
    board = leaderboard.build([trace_dict(r) for r in _all_runs()], mode)
    return _download(leaderboard.to_csv(board), f"prismbench-leaderboard-{mode}.csv", "text/csv")


@router.get("/export/runs.csv")
def export_runs_csv() -> Response:
    return _download(leaderboard.runs_csv([trace_dict(r) for r in _all_runs()]), "prismbench-runs.csv", "text/csv")
