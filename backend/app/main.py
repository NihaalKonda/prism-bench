import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .db import init_db
from .evals.engine import check_answer_key
from .evals.runner import recover_interrupted_runs
from .pipeline import recover_interrupted_sessions
from .routes import benchmarks, evals, hardware, models, sessions
from .runtime import build_runtime
from .settings import get_settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("prism")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    init_db(settings)
    check_answer_key()
    if n := recover_interrupted_sessions():
        log.warning("Marked %d interrupted session(s) as failed", n)
    if n := recover_interrupted_runs():
        log.warning("Marked %d interrupted evaluation run(s) as failed", n)
    rt = build_runtime(settings)
    rt.camera.start()
    app.state.rt = rt
    log.info(
        "PRISM Bench ready: camera=%s robot=%s evaluator=%s dev_mode=%s",
        settings.camera_mode, settings.robot_mode, rt.evaluator.name, settings.dev_mode,
    )
    try:
        yield
    finally:
        for task in list(rt.tasks):
            task.cancel()
        rt.camera.stop()


def create_app() -> FastAPI:
    settings = get_settings()
    settings.images_dir.mkdir(parents=True, exist_ok=True)

    app = FastAPI(title="PRISM Bench", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for module in (hardware, models, benchmarks, sessions, evals):
        app.include_router(module.router)
    app.mount("/media", StaticFiles(directory=settings.images_dir), name="media")

    # Serve the built frontend (make serve) so a demo needs only one process.
    dist = settings.frontend_dist
    if (dist / "index.html").exists():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str) -> FileResponse:
            if path.startswith(("api/", "media/")):
                raise HTTPException(404)
            file = (dist / path).resolve()
            if path and file.is_file() and file.is_relative_to(dist.resolve()):
                return FileResponse(file)
            return FileResponse(dist / "index.html")

    return app


app = create_app()
