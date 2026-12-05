import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, Request
from sse_starlette.sse import EventSourceResponse

from ..db import db
from ..models import TERMINAL_STATUSES, BenchSession
from ..runtime import Runtime, get_runtime
from ..schemas import GroundTruthPatch, session_dict

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


def _get(sid: str) -> BenchSession:
    with db() as s:
        row = s.get(BenchSession, sid)
    if row is None:
        raise HTTPException(404, "Session not found")
    return row


@router.get("/{sid}")
def get_session(sid: str, rt: Runtime = Depends(get_runtime)) -> dict:
    return session_dict(_get(sid), rt.abort_requested(sid))


@router.get("/{sid}/events")
async def session_events(sid: str, request: Request, rt: Runtime = Depends(get_runtime)) -> EventSourceResponse:
    """SSE: a full session snapshot now, then one on every change. Closes after a terminal status
    (the client should close its EventSource then, or the browser will reconnect)."""
    _get(sid)

    async def events():
        q = rt.bus.subscribe(sid)  # subscribe before the snapshot so no update is missed
        try:
            row = _get(sid)
            yield {"event": "update", "data": json.dumps(session_dict(row, rt.abort_requested(sid)))}
            if row.status in TERMINAL_STATUSES:
                return
            while True:
                try:
                    data = await asyncio.wait_for(q.get(), timeout=20)
                except TimeoutError:
                    if await request.is_disconnected():
                        return
                    continue
                yield {"event": "update", "data": json.dumps(data)}
                if data["status"] in TERMINAL_STATUSES:
                    return
        finally:
            rt.bus.unsubscribe(sid, q)

    return EventSourceResponse(events(), ping=15)


@router.post("/{sid}/abort")
def abort_session(sid: str, rt: Runtime = Depends(get_runtime)) -> dict:
    """Soft abort: cancels a pending VLM call; a motion already started always finishes."""
    row = _get(sid)
    if row.status in TERMINAL_STATUSES:
        raise HTTPException(409, "Session already finished")
    rt.abort_event(sid).set()
    data = session_dict(row, True)
    rt.bus.publish(sid, data)
    return data


@router.patch("/{sid}/ground-truth")
def patch_ground_truth(sid: str, body: GroundTruthPatch, rt: Runtime = Depends(get_runtime)) -> dict:
    """Operator labels. Stored for the eval only; the VLM never sees them."""
    provided = body.model_fields_set
    with db() as s:
        row = s.get(BenchSession, sid)
        if row is None:
            raise HTTPException(404, "Session not found")
        if "initial_state" in provided:
            row.gt_initial_state = body.initial_state
        if "success" in provided:
            row.gt_success = body.success
        if "notes" in provided:
            row.gt_notes = (body.notes or "").strip() or None
        s.add(row)
        s.commit()
    data = session_dict(row, rt.abort_requested(sid))
    rt.bus.publish(sid, data)
    return data
