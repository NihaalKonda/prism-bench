"""Long-lived services shared by the API and the session pipeline."""

import asyncio
from dataclasses import dataclass, field

from fastapi import Request

from .camera.base import Camera
from .camera.imaging import Crop, parse_crop
from .eval import Evaluator, get_evaluator
from .events import EventBus
from .robot.base import RobotAdapter
from .settings import Settings
from .sim.world import SimWorld
from .vlm.registry import ModelRegistry


@dataclass
class Runtime:
    settings: Settings
    crop: Crop | None
    world: SimWorld | None
    camera: Camera
    robot: RobotAdapter
    registry: ModelRegistry
    evaluator: Evaluator
    bus: EventBus = field(default_factory=EventBus)
    robot_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    aborts: dict[str, asyncio.Event] = field(default_factory=dict)
    # Graded evaluations on hardware wait here until the operator confirms the cups are set up.
    setups: dict[str, asyncio.Event] = field(default_factory=dict)
    tasks: set[asyncio.Task] = field(default_factory=set)

    def abort_event(self, session_id: str) -> asyncio.Event:
        return self.aborts.setdefault(session_id, asyncio.Event())

    def abort_requested(self, session_id: str) -> bool:
        ev = self.aborts.get(session_id)
        return ev is not None and ev.is_set()

    def spawn(self, coro) -> asyncio.Task:  # noqa: ANN001
        task = asyncio.create_task(coro)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        return task


def build_runtime(settings: Settings) -> Runtime:
    crop = parse_crop(settings.camera_crop)
    needs_world = settings.camera_mode == "sim" or settings.robot_mode == "sim"
    world = SimWorld() if needs_world else None

    camera: Camera
    if settings.camera_mode == "sim":
        from .camera.sim_cam import SimCamera

        camera = SimCamera(world)  # type: ignore[arg-type]
    else:
        from .camera.opencv_cam import OpenCVCamera

        camera = OpenCVCamera(settings.camera_index, settings.camera_width, settings.camera_height, settings.camera_rotate, crop)

    robot: RobotAdapter
    if settings.robot_mode == "sim":
        from .robot.sim import SimRobot

        robot = SimRobot(world, settings.sim_motion_seconds)  # type: ignore[arg-type]
    else:
        from .robot.lerobot_replay import LeRobotConfig, LeRobotReplayAdapter

        robot = LeRobotReplayAdapter(LeRobotConfig.load(settings.config_dir / "robot.yaml"))

    # The fake VLM may only peek at the simulator when the camera is simulated too.
    fake_world = world if settings.camera_mode == "sim" else None
    registry = ModelRegistry(settings.config_dir / "models.yaml", settings.dev_mode, fake_world, settings.fake_vlm_latency_s)

    return Runtime(
        settings=settings,
        crop=crop,
        world=world,
        camera=camera,
        robot=robot,
        registry=registry,
        evaluator=get_evaluator(settings.evaluator),
    )


def get_runtime(request: Request) -> Runtime:
    return request.app.state.rt
