import asyncio

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import StreamingResponse
from sqlmodel import col, select

from ..camera.imaging import encode_jpeg
from ..db import db
from ..models import TERMINAL_STATUSES, Benchmark, BenchSession
from ..prompts import render_system_prompt
from ..runtime import Runtime, get_runtime
from ..schemas import SimStateIn
from ..sim.world import SIM_STATE_OPTIONS

router = APIRouter(prefix="/api", tags=["hardware"])


@router.get("/health")
def health(rt: Runtime = Depends(get_runtime)) -> dict:
    with db() as s:
        active = s.exec(select(Benchmark).where(Benchmark.status == "active")).first()
        running = s.exec(select(BenchSession).where(col(BenchSession.status).not_in(TERMINAL_STATUSES))).first()
    _, version = render_system_prompt(rt.settings)
    return {
        "dev_mode": rt.settings.dev_mode,
        "camera": rt.camera.status(),
        "robot": rt.robot.status(),
        "sim": rt.world is not None,
        "evaluator": rt.evaluator.name,
        "max_commands": rt.settings.max_commands,
        "system_prompt_version": version,
        "active_benchmark_id": active.id if active else None,
        "running_session_id": running.id if running else None,
    }


@router.get("/system-prompt")
def system_prompt(rt: Runtime = Depends(get_runtime)) -> dict:
    text, version = render_system_prompt(rt.settings)
    return {"text": text, "version": version}


@router.get("/camera/snapshot")
async def snapshot(rt: Runtime = Depends(get_runtime)) -> Response:
    try:
        img = await rt.camera.capture()
    except Exception as e:  # noqa: BLE001
        raise HTTPException(503, f"Camera unavailable: {e}") from e
    return Response(content=encode_jpeg(img, 90), media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.get("/camera/stream")
async def stream(rt: Runtime = Depends(get_runtime)) -> StreamingResponse:
    interval = 1.0 / max(1, rt.settings.camera_stream_fps)

    async def frames():
        while True:
            jpeg = await rt.camera.stream_jpeg()
            if jpeg:
                yield (
                    b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                    + str(len(jpeg)).encode()
                    + b"\r\n\r\n"
                    + jpeg
                    + b"\r\n"
                )
            await asyncio.sleep(interval)

    return StreamingResponse(
        frames(),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-store"},
    )


@router.get("/sim/state")
def get_sim_state(rt: Runtime = Depends(get_runtime)) -> dict:
    if rt.world is None:
        raise HTTPException(404, "Simulator is off (set CAMERA_MODE=sim or ROBOT_MODE=sim)")
    return {"cups": rt.world.labels(), "options": SIM_STATE_OPTIONS}


@router.post("/sim/state")
def set_sim_state(body: SimStateIn, rt: Runtime = Depends(get_runtime)) -> dict:
    if rt.world is None:
        raise HTTPException(404, "Simulator is off (set CAMERA_MODE=sim or ROBOT_MODE=sim)")
    if rt.robot_lock.locked():
        raise HTTPException(409, "A session is running")
    try:
        rt.world.set_state(body.cups)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    return {"cups": rt.world.labels(), "options": SIM_STATE_OPTIONS}
