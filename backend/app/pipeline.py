"""Runs one session end to end:

  initial photo -> VLM (system prompt + operator prompt + photo, nothing else)
  -> parse + validate plan -> robot motions, one at a time -> settle -> final photo

Every step is written to the database and broadcast to SSE subscribers. Only one session
runs at a time (one physical arm). Abort is soft: it cancels a pending VLM call, but a
motion that has started always finishes (killing lerobot mid-pour can drop the cup).
"""

import asyncio
import copy
import logging
import time
from typing import Any

from sqlmodel import col, select

from .camera.imaging import encode_jpeg, sha256_hex, vlm_image
from .db import db
from .models import TERMINAL_STATUSES, Benchmark, BenchSession, utcnow
from .robot.commands import validate_plan
from .runtime import Runtime
from .schemas import session_dict
from .util import iso
from .vlm.client import VLMError, models_match
from .vlm.response_parser import parse_vlm_response

log = logging.getLogger(__name__)


def recover_interrupted_sessions() -> int:
    """Sessions left mid-run by a server restart can never finish; mark them failed."""
    with db() as s:
        rows = s.exec(select(BenchSession).where(col(BenchSession.status).not_in(TERMINAL_STATUSES))).all()
        for r in rows:
            r.status = "failed"
            r.failure_kind = "internal"
            r.error = "Interrupted: the server restarted while this session was running"
            r.finished_at = utcnow()
            s.add(r)
        s.commit()
        return len(rows)


class SessionRun:
    def __init__(self, rt: Runtime, session_id: str):
        self.rt = rt
        self.sid = session_id
        self.timings: dict[str, int] = {}
        self.t_start = time.monotonic()

    # --- helpers ---------------------------------------------------------------
    def update(self, **fields: Any) -> BenchSession:
        with db() as s:
            row = s.get(BenchSession, self.sid)
            if row is None:
                raise RuntimeError(f"Session {self.sid} disappeared")
            for k, v in fields.items():
                setattr(row, k, v)
            s.add(row)
            s.commit()
        self.rt.bus.publish(self.sid, session_dict(row, self.rt.abort_requested(self.sid)))
        return row

    def _lap(self, name: str, started: float) -> None:
        self.timings[f"{name}_ms"] = int((time.monotonic() - started) * 1000)

    async def _photo(self, stage: str, bench_id: str, seq: int) -> dict[str, Any]:
        st = self.rt.settings
        img = await self.rt.camera.capture()
        raw = await asyncio.to_thread(encode_jpeg, img, 92)
        sent = await asyncio.to_thread(vlm_image, img, self.rt.crop, st.vlm_image_max_edge, st.vlm_image_quality)
        folder = st.images_dir / bench_id
        folder.mkdir(parents=True, exist_ok=True)
        base = f"{seq:03d}_{self.sid}_{stage}"
        (folder / f"{base}.jpg").write_bytes(sent)
        (folder / f"{base}_raw.jpg").write_bytes(raw)
        return {
            f"{stage}_image": f"{bench_id}/{base}.jpg",
            f"{stage}_image_raw": f"{bench_id}/{base}_raw.jpg",
            f"{stage}_image_sha256": sha256_hex(sent),
            "_jpeg": sent,
        }

    async def _finish(self, status: str, bench: Benchmark, row: BenchSession, *, capture_final: bool = True, **fields: Any) -> None:
        if capture_final:
            self.update(status="capturing_final", timings=dict(self.timings))
            t = time.monotonic()
            try:
                photo = await self._photo("final", bench.id, row.seq)
                photo.pop("_jpeg")
                fields.update(photo)
                self._lap("capture_final", t)
            except Exception as e:  # noqa: BLE001
                log.warning("Final photo failed for %s: %s", self.sid, e)
                if status == "completed":
                    status = "failed"
                    fields["failure_kind"] = "camera"
                    fields["error"] = f"Final photo failed: {e}"
                else:
                    fields["error"] = "; ".join(filter(None, [fields.get("error"), f"Final photo failed: {e}"]))
        self.timings["total_ms"] = int((time.monotonic() - self.t_start) * 1000)
        self.update(status=status, finished_at=utcnow(), timings=dict(self.timings), **fields)

    # --- entry point -------------------------------------------------------------
    async def run(self) -> None:
        try:
            async with self.rt.robot_lock:
                await self._run(self.rt.abort_event(self.sid))
        except asyncio.CancelledError:
            self._fail_quietly("Server stopped while the session was running")
            raise
        except Exception as e:  # noqa: BLE001
            log.exception("Session %s crashed", self.sid)
            self._fail_quietly(f"{type(e).__name__}: {e}")
        finally:
            self.rt.aborts.pop(self.sid, None)

    def _fail_quietly(self, msg: str) -> None:
        try:
            self.update(status="failed", failure_kind="internal", error=msg, finished_at=utcnow(), timings=dict(self.timings))
        except Exception:  # noqa: BLE001
            log.exception("Could not record failure for %s", self.sid)

    async def _run(self, abort: asyncio.Event) -> None:
        rt = self.rt
        with db() as s:
            row = s.get(BenchSession, self.sid)
            bench = s.get(Benchmark, row.benchmark_id) if row else None
        if row is None or bench is None:
            raise RuntimeError("Session or benchmark not found")
        self.t_start = time.monotonic()
        self.update(status="capturing_initial", started_at=utcnow())

        # 1) Initial photo: the only view of the cups the VLM will get.
        t = time.monotonic()
        try:
            photo = await self._photo("initial", bench.id, row.seq)
        except Exception as e:  # noqa: BLE001
            self._lap("capture_initial", t)
            await self._finish("failed", bench, row, capture_final=False, failure_kind="camera", error=f"Initial photo failed: {e}")
            return
        image_jpeg = photo.pop("_jpeg")
        self._lap("capture_initial", t)
        if abort.is_set():
            self.update(**photo)
            await self._finish("aborted", bench, row, skip_reason="aborted")
            return
        self.update(**photo, status="querying_vlm", timings=dict(self.timings))

        # 2) Ask the VLM. Only the system prompt, the operator's prompt and the photo are sent.
        try:
            spec = rt.registry.get(bench.vlm_key)
            client = rt.registry.client(spec)
        except (KeyError, RuntimeError) as e:
            await self._finish("failed", bench, row, capture_final=False, failure_kind="vlm_api", error=f"Model unavailable: {e}")
            return
        t = time.monotonic()
        vlm_task = asyncio.create_task(client.complete(bench.system_prompt, row.prompt, image_jpeg))
        abort_task = asyncio.create_task(abort.wait())
        done, _ = await asyncio.wait({vlm_task, abort_task}, return_when=asyncio.FIRST_COMPLETED)
        abort_task.cancel()
        self._lap("vlm", t)
        if vlm_task not in done:
            vlm_task.cancel()
            await self._finish("aborted", bench, row, skip_reason="aborted")
            return
        try:
            result = vlm_task.result()
        except VLMError as e:
            await self._finish(
                "failed", bench, row, capture_final=False, failure_kind="vlm_api", error=str(e),
                vlm_attempts=e.attempts, vlm_params=e.request_params,
            )
            return
        self.update(
            vlm_raw_text=result.text,
            vlm_reasoning_trace=result.reasoning_trace,
            vlm_returned_model=result.returned_model,
            vlm_model_match=models_match(spec.model, result.returned_model),
            vlm_usage=result.usage,
            vlm_latency_ms=result.latency_ms,
            vlm_params=result.request_params,
            vlm_attempts=result.attempts,
            vlm_finish_reason=result.finish_reason,
            timings=dict(self.timings),
        )

        # 3) Parse and validate. Any problem means the arm does not move at all.
        parsed = parse_vlm_response(result.text)
        max_commands = int(bench.settings_snapshot.get("max_commands", rt.settings.max_commands))
        validation = validate_plan(parsed.commands, rt.robot.available_motions(), max_commands)
        if not parsed.ok:
            skip_reason = "parse_error"
        elif parsed.feasible is False:
            skip_reason = "infeasible"
        elif not validation.valid:
            skip_reason = "invalid_command"
        elif not validation.commands:
            skip_reason = "no_commands"
        else:
            skip_reason = None
        contradictory = parsed.feasible is False and bool(parsed.commands)
        self.update(
            parse_ok=parsed.ok,
            parse_error=parsed.error,
            plan_observations=parsed.observations,
            plan_reasoning=parsed.reasoning,
            plan_feasible=parsed.feasible,
            plan_commands=[c.to_dict() for c in validation.checks],
            plan_valid=parsed.ok and validation.valid and not contradictory,
            skip_reason=skip_reason,
            error="; ".join(validation.errors) if skip_reason == "invalid_command" else None,
        )
        if skip_reason is not None:
            await self._finish("completed", bench, row)
            return
        if abort.is_set():
            await self._finish("aborted", bench, row, skip_reason="aborted")
            return

        # 4) Run the motions in order.
        commands = validation.commands
        steps: list[dict[str, Any]] = [
            {"index": i, "command": c.raw, "motion": c.motion_key, "status": "pending"} for i, c in enumerate(commands)
        ]
        self.update(status="executing", execution=copy.deepcopy(steps))
        status, extra = "completed", {}
        t = time.monotonic()
        for i, cmd in enumerate(commands):
            if abort.is_set():
                for step in steps[i:]:
                    step["status"] = "skipped"
                status = "aborted"
                break
            steps[i].update(status="running", started_at=iso(utcnow()))
            self.update(execution=copy.deepcopy(steps))
            res = await rt.robot.execute(cmd)
            steps[i].update(
                status="done" if res.ok else "failed",
                ended_at=iso(utcnow()),
                duration_ms=res.duration_ms,
                exit_code=res.exit_code,
                episode=res.episode,
                log_tail=res.log_tail,
                error=res.error,
            )
            if not res.ok:
                for step in steps[i + 1 :]:
                    step["status"] = "skipped"
                status = "failed"
                extra = {"failure_kind": "robot", "error": f"Command {i + 1} ({cmd.describe()}) failed: {res.error}"}
                self.update(execution=copy.deepcopy(steps))
                break
            self.update(execution=copy.deepcopy(steps))
        self._lap("execute", t)
        self.update(execution=copy.deepcopy(steps), timings=dict(self.timings))
        if any(step["status"] in ("done", "failed") for step in steps):
            await asyncio.sleep(rt.settings.settle_seconds)

        # 5) Final photo.
        await self._finish(status, bench, row, **extra)
