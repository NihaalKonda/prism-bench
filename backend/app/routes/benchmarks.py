import io
import json
import logging
import shutil
import zipfile
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func
from sqlmodel import col, select

from ..db import db
from ..eval import EvalResult
from ..eval.payload import build_payload
from ..models import TERMINAL_STATUSES, Benchmark, BenchSession, EvalRun, utcnow
from ..pipeline import SessionRun
from ..prompts import render_system_prompt
from ..runtime import Runtime, get_runtime
from ..schemas import CreateBenchmark, CreateSession, benchmark_dict, leaderboard, session_dict

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/benchmarks", tags=["benchmarks"])


def _load(bench_id: str) -> tuple[Benchmark, list[BenchSession]]:
    with db() as s:
        b = s.get(Benchmark, bench_id)
        if b is None:
            raise HTTPException(404, "Benchmark not found")
        sessions = s.exec(select(BenchSession).where(BenchSession.benchmark_id == bench_id).order_by(col(BenchSession.seq))).all()
    return b, list(sessions)


def _aborts(rt: Runtime) -> set[str]:
    return {sid for sid, ev in rt.aborts.items() if ev.is_set()}


@router.post("", status_code=201)
def start_benchmark(body: CreateBenchmark, rt: Runtime = Depends(get_runtime)) -> dict:
    try:
        spec = rt.registry.get(body.vlm_key)
    except KeyError:
        raise HTTPException(404, f"Unknown model '{body.vlm_key}'") from None
    if not spec.ready:
        raise HTTPException(422, f"{spec.label} is not configured: {'; '.join(spec.issues)}")
    st = rt.settings
    with db() as s:
        active = s.exec(select(Benchmark).where(Benchmark.status == "active")).first()
        if active is not None:
            raise HTTPException(409, f"A benchmark for {active.vlm_label} is still running; end it first")
        text, version = render_system_prompt(st)
        b = Benchmark(
            name=(body.name or "").strip() or None,
            notes=(body.notes or "").strip() or None,
            vlm_key=spec.key,
            vlm_label=spec.label,
            vlm_vendor=spec.vendor,
            vlm_model_id=spec.model,
            vlm_route=spec.route,
            vlm_config=spec.public(),
            system_prompt=text,
            system_prompt_version=version,
            settings_snapshot={
                "max_commands": st.max_commands,
                "camera_mode": st.camera_mode,
                "robot_mode": st.robot_mode,
                "camera_index": st.camera_index,
                "camera_rotate": st.camera_rotate,
                "camera_crop": list(rt.crop) if rt.crop else None,
                "vlm_image_max_edge": st.vlm_image_max_edge,
                "vlm_image_quality": st.vlm_image_quality,
                "settle_seconds": st.settle_seconds,
                "evaluator": rt.evaluator.name,
            },
        )
        s.add(b)
        s.commit()
    return benchmark_dict(b, [], detail=True)


@router.get("")
def list_benchmarks() -> dict:
    with db() as s:
        benches = list(s.exec(select(Benchmark).order_by(col(Benchmark.started_at).desc())).all())
        sessions = s.exec(select(BenchSession)).all()
    by_bench: dict[str, list[BenchSession]] = defaultdict(list)
    for sess in sessions:
        by_bench[sess.benchmark_id].append(sess)
    return {
        "benchmarks": [benchmark_dict(b, by_bench[b.id]) for b in benches],
        "leaderboard": leaderboard(benches, by_bench),
    }


@router.get("/active")
def active_benchmark(rt: Runtime = Depends(get_runtime)) -> dict | None:
    with db() as s:
        b = s.exec(select(Benchmark).where(Benchmark.status == "active")).first()
    if b is None:
        return None
    b, sessions = _load(b.id)
    return benchmark_dict(b, sessions, detail=True, aborts=_aborts(rt))


@router.get("/{bench_id}")
def get_benchmark(bench_id: str, rt: Runtime = Depends(get_runtime)) -> dict:
    b, sessions = _load(bench_id)
    return benchmark_dict(b, sessions, detail=True, aborts=_aborts(rt))


@router.post("/{bench_id}/sessions", status_code=201)
async def create_session(bench_id: str, body: CreateSession, rt: Runtime = Depends(get_runtime)) -> dict:
    with db() as s:
        b = s.get(Benchmark, bench_id)
        if b is None:
            raise HTTPException(404, "Benchmark not found")
        if b.status != "active":
            raise HTTPException(409, "This benchmark has ended")
        running = s.exec(select(BenchSession).where(col(BenchSession.status).not_in(TERMINAL_STATUSES))).first()
        if running is not None or rt.robot_lock.locked():
            raise HTTPException(409, "A session is already running")
        if s.exec(select(EvalRun).where(col(EvalRun.status).not_in(TERMINAL_STATUSES))).first() is not None:
            raise HTTPException(409, "A graded evaluation is running")
        if body.repeat_of:
            original = s.get(BenchSession, body.repeat_of)
            if original is None or original.benchmark_id != bench_id:
                raise HTTPException(422, "repeat_of must be a session of this benchmark")
        last_seq = s.exec(select(func.max(BenchSession.seq)).where(BenchSession.benchmark_id == bench_id)).one()
        row = BenchSession(
            benchmark_id=bench_id,
            seq=(last_seq or 0) + 1,
            prompt=body.prompt,
            repeat_of=body.repeat_of,
            gt_initial_state=body.gt_initial_state,
        )
        s.add(row)
        s.commit()
    rt.abort_event(row.id)
    rt.spawn(SessionRun(rt, row.id).run())
    return session_dict(row)


async def _evaluate(rt: Runtime, b: Benchmark, sessions: list[BenchSession]) -> Benchmark:
    payload = build_payload(b, sessions, rt.settings.images_dir)
    try:
        result = await rt.evaluator.evaluate(payload)
    except Exception as e:  # noqa: BLE001
        log.exception("Evaluator %s failed on %s", rt.evaluator.name, b.id)
        result = EvalResult(evaluator=rt.evaluator.name, status="error", details={"error": f"{type(e).__name__}: {e}"})
    with db() as s:
        row = s.get(Benchmark, b.id)
        row.eval_result = result.model_dump(mode="json")
        row.score = result.score if result.status == "scored" else None
        row.status = "evaluated" if result.status == "scored" else "ended"
        s.add(row)
        s.commit()
    return row


@router.post("/{bench_id}/end")
async def end_benchmark(bench_id: str, rt: Runtime = Depends(get_runtime)) -> dict:
    b, sessions = _load(bench_id)
    if any(s.status not in TERMINAL_STATUSES for s in sessions):
        raise HTTPException(409, "Wait for the running session to finish")
    if b.status == "active":
        with db() as s:
            b = s.get(Benchmark, bench_id)
            b.status = "ended"
            b.ended_at = utcnow()
            s.add(b)
            s.commit()
    b = await _evaluate(rt, b, sessions)
    return benchmark_dict(b, sessions, detail=True)


@router.post("/{bench_id}/evaluate")
async def evaluate_benchmark(bench_id: str, rt: Runtime = Depends(get_runtime)) -> dict:
    b, sessions = _load(bench_id)
    if b.status == "active":
        raise HTTPException(409, "End the benchmark first")
    b = await _evaluate(rt, b, sessions)
    return benchmark_dict(b, sessions, detail=True)


@router.get("/{bench_id}/export.zip")
def export_benchmark(bench_id: str, rt: Runtime = Depends(get_runtime)) -> Response:
    b, sessions = _load(bench_id)
    images_dir = rt.settings.images_dir
    payload = build_payload(b, sessions, images_dir)
    for sess in payload["sessions"]:  # local absolute paths mean nothing outside this machine
        for key in ("initial_image", "initial_image_raw", "final_image", "final_image_raw"):
            if sess[key]:
                sess[key].pop("path", None)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("payload.json", json.dumps(payload, indent=2))
        for sess in sessions:
            for rel in (sess.initial_image, sess.initial_image_raw, sess.final_image, sess.final_image_raw):
                if rel and (images_dir / rel).exists():
                    z.write(images_dir / rel, f"images/{rel}", compress_type=zipfile.ZIP_STORED)
    filename = f"prism-{b.vlm_key}-{b.id}.zip"
    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.delete("/{bench_id}")
def delete_benchmark(bench_id: str, rt: Runtime = Depends(get_runtime)) -> dict:
    b, sessions = _load(bench_id)
    if any(s.status not in TERMINAL_STATUSES for s in sessions):
        raise HTTPException(409, "A session of this benchmark is still running")
    with db() as s:
        for sess in sessions:
            s.delete(s.get(BenchSession, sess.id))
        s.delete(s.get(Benchmark, bench_id))
        s.commit()
    shutil.rmtree(rt.settings.images_dir / bench_id, ignore_errors=True)
    return {"ok": True}
