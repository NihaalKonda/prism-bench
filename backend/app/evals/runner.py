"""Runs graded evaluations end to end, one at a time on the one arm:

  prepare cups -> initial photo -> per instruction:
      [photo on the first only] + instruction -> state/plan reply (saved before anything moves)
      -> PLAN_ACK -> one action per model turn: validate -> robot -> confirmation
      -> until a terminal action (or the turn limit) -> grade
  -> final photo -> grade (symbolic and, when observations exist, verified)

The conversation is kept for the whole evaluation and starts fresh for the next one; the
simulator (or the operator, on hardware) resets the cups between evaluations. Every attempted
action is logged with its execution result, including rejected and failed ones. Abort is soft,
as in the session pipeline: it is honoured between model turns, never during a motion.
"""

from __future__ import annotations

import asyncio
import copy
import logging
import time
from typing import Any

from sqlmodel import col, select

from ..camera.imaging import encode_jpeg, sha256_hex, vlm_image
from ..db import db
from ..models import EvalRun, utcnow
from ..robot.commands import RobotCommand
from ..runtime import Runtime
from ..util import iso
from ..vlm.client import VLMError, VLMResult, image_part, models_match
from . import engine
from .protocol import PLAN_ACK, confirmation, parse_action_reply, parse_plan_reply
from .serialize import run_dict

log = logging.getLogger(__name__)

# "superseded": replaced by a retry of the same evaluation; kept for the record, never scored.
EVAL_TERMINAL = {"completed", "failed", "aborted", "superseded"}


def bus_key(run_id: str) -> str:
    return f"eval:{run_id}"


def recover_interrupted_runs() -> int:
    with db() as s:
        rows = s.exec(select(EvalRun).where(col(EvalRun.status).not_in(EVAL_TERMINAL))).all()
        for r in rows:
            r.status = "aborted" if r.status in ("queued", "awaiting_setup") else "failed"
            r.failure_kind = "internal" if r.status == "failed" else None
            r.error = "Interrupted: the server restarted before this evaluation finished"
            r.finished_at = utcnow()
            s.add(r)
        s.commit()
        return len(rows)


def auto_environment(rt: Runtime) -> bool:
    """With the simulated robot, the simulator is the environment and can be reset automatically."""
    return rt.settings.robot_mode == "sim" and rt.world is not None


class _Stop(Exception):
    """Ends the run early: status, failure kind, message."""

    def __init__(self, status: str, failure_kind: str | None, message: str | None):
        super().__init__(message)
        self.status, self.failure_kind, self.message = status, failure_kind, message


class EvalExecution:
    def __init__(self, rt: Runtime, run_id: str):
        self.rt = rt
        self.rid = run_id
        self.timings: dict[str, int] = {}
        self.records: list[dict[str, Any]] = []
        self.messages: list[dict[str, Any]] = []  # what is sent to the model (image inline)
        self.stored: list[dict[str, Any]] = []  # same conversation, image replaced by a file reference

    # --- persistence ----------------------------------------------------------------------
    def update(self, **fields: Any) -> EvalRun:
        with db() as s:
            row = s.get(EvalRun, self.rid)
            if row is None:
                raise RuntimeError(f"Eval run {self.rid} disappeared")
            for k, v in fields.items():
                setattr(row, k, v)
            s.add(row)
            s.commit()
        self.rt.bus.publish(bus_key(self.rid), run_dict(row, self.rt.abort_requested(self.rid), detail=True))
        return row

    def save_records(self, **fields: Any) -> None:
        self.update(records=copy.deepcopy(self.records), messages=copy.deepcopy(self.stored), **fields)

    def say(self, role: str, content: Any, stored: Any = None) -> None:
        self.messages.append({"role": role, "content": content})
        self.stored.append({"role": role, "content": content if stored is None else stored})

    # --- pieces -----------------------------------------------------------------------------
    async def photo(self, stage: str, row: EvalRun) -> dict[str, Any]:
        st = self.rt.settings
        img = await self.rt.camera.capture()
        raw = await asyncio.to_thread(encode_jpeg, img, 92)
        sent = await asyncio.to_thread(vlm_image, img, self.rt.crop, st.vlm_image_max_edge, st.vlm_image_quality)
        folder = st.images_dir / "evals" / row.id
        folder.mkdir(parents=True, exist_ok=True)
        rel = f"evals/{row.id}/{stage}"
        (st.images_dir / f"{rel}.jpg").write_bytes(sent)
        (st.images_dir / f"{rel}_raw.jpg").write_bytes(raw)
        return {
            f"{stage}_image": f"{rel}.jpg",
            f"{stage}_image_raw": f"{rel}_raw.jpg",
            f"{stage}_image_sha256": sha256_hex(sent),
            "_jpeg": sent,
        }

    def observe(self) -> dict[str, str] | None:
        """Simulator readout of the cups, evaluator-side only (never sent to the model)."""
        if not auto_environment(self.rt):
            return None
        return engine.normalize_cups(self.rt.world.labels())  # type: ignore[union-attr]

    async def ask(self, client: Any, spec: Any, abort: asyncio.Event) -> tuple[VLMResult, dict[str, Any]]:
        """One model turn. Raises _Stop on abort or API failure."""
        t = time.monotonic()
        task = asyncio.create_task(client.chat(copy.deepcopy(self.messages)))
        stopper = asyncio.create_task(abort.wait())
        done, _ = await asyncio.wait({task, stopper}, return_when=asyncio.FIRST_COMPLETED)
        stopper.cancel()
        self.timings["vlm_ms"] = self.timings.get("vlm_ms", 0) + int((time.monotonic() - t) * 1000)
        if task not in done:
            task.cancel()
            raise _Stop("aborted", None, "Aborted by the operator")
        try:
            result = task.result()
        except VLMError as e:
            raise _Stop("failed", "vlm_api", f"Model call failed after {e.attempts} attempt(s): {e}") from e
        meta = {
            "latency_ms": result.latency_ms,
            "returned_model": result.returned_model,
            "model_match": models_match(spec.model, result.returned_model),
            "usage": result.usage,
            "attempts": result.attempts,
            "finish_reason": result.finish_reason,
            "reasoning_trace": result.reasoning_trace,
            "at": iso(utcnow()),
        }
        return result, meta

    def regrade(self, row: EvalRun) -> dict[str, Any]:
        grade = engine.grade_symbolic(row.task_id, self.records)
        return {"grade": grade, "score": grade["total"]}

    # --- entry point --------------------------------------------------------------------------
    async def execute(self) -> str:
        """Runs the evaluation. Returns its final status."""
        abort = self.rt.abort_event(self.rid)
        t0 = time.monotonic()
        try:
            await self._execute(abort)
            status, kind, message = "completed", None, None
        except _Stop as stop:
            status, kind, message = stop.status, stop.failure_kind, stop.message
        except asyncio.CancelledError:
            self._fail_quietly("Server stopped while the evaluation was running")
            raise
        except Exception as e:  # noqa: BLE001
            log.exception("Eval run %s crashed", self.rid)
            status, kind, message = "failed", "internal", f"{type(e).__name__}: {e}"
        finally:
            self.rt.aborts.pop(self.rid, None)
        self.timings["total_ms"] = int((time.monotonic() - t0) * 1000)
        try:
            await self._finish(status, kind, message)
        except Exception:  # noqa: BLE001
            log.exception("Could not finish eval run %s", self.rid)
            self._fail_quietly("Could not save the final state")
            return "failed"
        return status

    def _fail_quietly(self, msg: str) -> None:
        try:
            self.update(status="failed", failure_kind="internal", error=msg, finished_at=utcnow(), phase=None)
        except Exception:  # noqa: BLE001
            log.exception("Could not record failure for eval run %s", self.rid)

    async def _finish(self, status: str, kind: str | None, message: str | None) -> None:
        with db() as s:
            row = s.get(EvalRun, self.rid)
        fields: dict[str, Any] = {}
        if row.initial_image and kind != "camera":
            # The final photo documents what the arm actually left behind, also after a failure.
            self.update(status="capturing_final", phase=None)
            try:
                photo = await self.photo("final", row)
                photo.pop("_jpeg")
                fields.update(photo)
            except Exception as e:  # noqa: BLE001
                log.warning("Final photo failed for eval %s: %s", self.rid, e)
        graded = self.regrade(row)
        verified = engine.grade_verified(row.task_id, self.records, row.review, graded["grade"])
        self.update(
            status=status,
            failure_kind=kind,
            error=message,
            phase=None,
            current_prompt=None,
            finished_at=utcnow(),
            timings=dict(self.timings),
            records=copy.deepcopy(self.records),
            messages=copy.deepcopy(self.stored),
            verified=verified,
            agreement=engine.agreement(graded["grade"], row.review),
            **graded,
            **fields,
        )

    async def _execute(self, abort: asyncio.Event) -> None:
        rt = self.rt
        with db() as s:
            row = s.get(EvalRun, self.rid)
        if row is None:
            raise RuntimeError("Eval run not found")
        if abort.is_set():
            raise _Stop("aborted", None, "Aborted before it started")
        self.update(status="preparing", started_at=utcnow())

        try:
            spec = rt.registry.get(row.vlm_key)
            client = rt.registry.client(spec)
        except (KeyError, RuntimeError) as e:
            raise _Stop("failed", "vlm_api", f"Model unavailable: {e}") from e

        # 1) The environment. The simulator is reset to the task's starting cups; on hardware the
        #    operator confirmed the setup when starting the run (checked by the API).
        initial = engine.initial_state(row.task_id)
        if auto_environment(rt):
            rt.world.set_state(engine.cups_to_sim(initial))  # type: ignore[union-attr]

        # 2) Initial photo: the only image the model will get in this evaluation.
        self.update(status="capturing_initial")
        t = time.monotonic()
        try:
            photo = await self.photo("initial", row)
        except Exception as e:  # noqa: BLE001
            raise _Stop("failed", "camera", f"Initial photo failed: {e}") from e
        jpeg = photo.pop("_jpeg")
        self.timings["capture_initial_ms"] = int((time.monotonic() - t) * 1000)
        row = self.update(**photo, status="running")
        image_ref = {"type": "image", "file": row.initial_image, "sha256": row.initial_image_sha256}

        # 3) The conversation.
        self.say("system", row.system_prompt)
        max_turns = rt.settings.eval_max_action_turns
        for i, instruction in enumerate(engine.instructions(row.task_id)):
            if abort.is_set():
                raise _Stop("aborted", None, "Aborted by the operator")
            rec: dict[str, Any] = {
                "prompt": i + 1,
                "instruction": instruction,
                "image_sent": i == 0,
                "started_at": iso(utcnow()),
                "finished_at": None,
                "response": {},
                "response_raw": None,
                "parse_ok": None,
                "parse_error": None,
                "plan_vlm": None,
                "actions": [],
                "end_reason": None,
                "observed_before": self.observe(),
                "observed_after": None,
                "observation_source": "simulator" if auto_environment(rt) else None,
            }
            self.records.append(rec)
            if i == 0:
                self.say("user", [image_part(jpeg, spec.image_detail), {"type": "text", "text": instruction}], [image_ref, {"type": "text", "text": instruction}])
            else:
                self.say("user", instruction)
            self.save_records(current_prompt=i + 1, phase="planning")

            try:
                await self._instruction(rec, client, spec, abort, max_turns)
            except _Stop as stop:
                rec["end_reason"] = "aborted" if stop.status == "aborted" else ("vlm_error" if stop.failure_kind == "vlm_api" else "robot_failure")
                rec["finished_at"] = iso(utcnow())
                rec["observed_after"] = self.observe()
                self.save_records(**self.regrade(row))
                raise

            rec["observed_after"] = self.observe()
            rec["finished_at"] = iso(utcnow())
            self.save_records(**self.regrade(row))

    async def _instruction(self, rec: dict[str, Any], client: Any, spec: Any, abort: asyncio.Event, max_turns: int) -> None:
        rt = self.rt
        # Step 1: state + plan. Persisted before any physical action.
        result, meta = await self.ask(client, spec, abort)
        self.say("assistant", result.text)
        response, ok, err = parse_plan_reply(result.text)
        rec.update(response=response, response_raw=result.text, parse_ok=ok, parse_error=err, plan_vlm=meta)
        self.say("user", PLAN_ACK)
        self.save_records(phase="acting")

        # Step 2: actions, one per model turn.
        pours = 0
        for turn in range(1, max_turns + 1):
            if abort.is_set():
                raise _Stop("aborted", None, "Aborted by the operator")
            result, meta = await self.ask(client, spec, abort)
            self.say("assistant", result.text)
            action, error = parse_action_reply(result.text)
            entry: dict[str, Any] = {**action, "raw": result.text, "turn": turn, "vlm": meta, "requested_at": iso(utcnow())}
            rec["actions"].append(entry)

            if error is not None:
                entry.update(executed=False, status="rejected", error=error)
                self.say("user", confirmation("rejected", error=error))
                self.save_records()
                continue

            if action["action"] in engine.TERMINAL_ACTIONS:
                entry.update(executed=True, status="accepted")
                rec["end_reason"] = "terminal"
                self.save_records()
                if pours:
                    await asyncio.sleep(rt.settings.settle_seconds)
                return

            # A validated pour: through the existing robot interface, exactly once.
            cmd = RobotCommand(
                raw=f"pour({action['source']}, {action['destination']})",
                action="pour",
                src=engine.CUP_TO_POS[str(action["source"])],
                dst=engine.CUP_TO_POS[str(action["destination"])],
            )
            entry["motion"] = cmd.motion_key
            if cmd.motion_key not in rt.robot.available_motions():
                entry.update(executed=False, status="unavailable", error=f"No recorded motion {cmd.motion_key}")
                self.say("user", confirmation("failed", action, "The robot could not perform this pour."))
                self.save_records()
                continue
            entry.update(status="running", started_at=iso(utcnow()))
            self.save_records(phase="pouring")
            res = await rt.robot.execute(cmd)
            pours += 1
            self.timings["robot_ms"] = self.timings.get("robot_ms", 0) + res.duration_ms
            entry.update(
                executed=res.ok,
                status="executed" if res.ok else "failed",
                ended_at=iso(utcnow()),
                duration_ms=res.duration_ms,
                exit_code=res.exit_code,
                episode=res.episode,
                log_tail=res.log_tail,
                error=res.error,
            )
            if not res.ok:
                # The arm's state is uncertain after a failed motion: stop instead of carrying on.
                self.save_records(phase=None)
                raise _Stop("failed", "robot", f"Pour {cmd.describe()} failed: {res.error}")
            self.say("user", confirmation("executed", action))
            self.save_records(phase="acting")

        rec["end_reason"] = "turn_limit"
        if pours:
            await asyncio.sleep(rt.settings.settle_seconds)


def _mark_aborted(run_ids: list[str], message: str) -> None:
    with db() as s:
        for rid in run_ids:
            row = s.get(EvalRun, rid)
            if row is not None and row.status in ("queued", "awaiting_setup"):
                row.status = "aborted"
                row.error = message
                row.finished_at = utcnow()
                s.add(row)
        s.commit()


async def _await_setup(rt: Runtime, rid: str) -> bool:
    """Hardware: park the run until the operator confirms the cups match its starting layout.
    Returns False if the operator aborted instead."""
    setup = rt.setups.setdefault(rid, asyncio.Event())
    abort = rt.abort_event(rid)
    with db() as s:
        row = s.get(EvalRun, rid)
        row.status = "awaiting_setup"
        s.add(row)
        s.commit()
    rt.bus.publish(bus_key(rid), run_dict(row, False, detail=True))
    waits = {asyncio.create_task(setup.wait()), asyncio.create_task(abort.wait())}
    await asyncio.wait(waits, return_when=asyncio.FIRST_COMPLETED)
    for w in waits:
        w.cancel()
    rt.setups.pop(rid, None)
    return not abort.is_set()


async def run_suite(rt: Runtime, run_ids: list[str]) -> None:
    """Runs a model's evaluations in order on the one arm (one press of Run eval).

    The first evaluation starts right away: pressing Run eval confirms its cups are set up. After
    each evaluation the suite pauses (status awaiting_setup) until the operator resets the cups and
    presses Resume eval. Each evaluation is independent (fresh conversation, cups reset), so a
    failed one does not stop the rest. Only an operator abort stops the remaining evaluations.
    With the simulated robot the simulator is also reset to the starting cups when a run begins.
    """
    async with rt.robot_lock:
        for n, rid in enumerate(run_ids):
            if rt.abort_requested(rid):
                _mark_aborted(run_ids[n:], "Stopped by the operator")
                break
            if n > 0:
                if not await _await_setup(rt, rid):
                    _mark_aborted(run_ids[n:], "Stopped by the operator")
                    break
                with db() as s:
                    row = s.get(EvalRun, rid)
                    row.environment = {**row.environment, "environment_confirmed": True, "confirmed_at": iso(utcnow())}
                    s.add(row)
                    s.commit()
            status = await EvalExecution(rt, rid).execute()
            if status == "aborted":
                _mark_aborted(run_ids[n + 1 :], "Stopped by the operator")
                break
        for rid in run_ids:
            rt.aborts.pop(rid, None)
            rt.setups.pop(rid, None)
