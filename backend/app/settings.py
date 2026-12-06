from functools import lru_cache
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BACKEND_DIR / ".env"

# Export .env into os.environ so config/models.yaml can interpolate ${VARS} (API keys, Modal URLs).
# Real environment variables win over the file.
load_dotenv(ENV_FILE, override=False)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8", extra="ignore")

    data_dir: Path = BACKEND_DIR / "data"
    config_dir: Path = BACKEND_DIR / "config"
    prompts_dir: Path = BACKEND_DIR / "prompts"
    frontend_dist: Path = BACKEND_DIR.parent / "frontend" / "dist"

    dev_mode: bool = False
    camera_mode: Literal["opencv", "sim"] = "sim"
    robot_mode: Literal["lerobot", "sim"] = "sim"

    camera_index: int = 0
    camera_width: int | None = 1920
    camera_height: int | None = 1080
    camera_rotate: int = 0
    camera_crop: str | None = None  # normalized "x,y,w,h"
    camera_stream_fps: int = 12

    vlm_image_max_edge: int = 1568
    vlm_image_quality: int = 90

    max_commands: int = 6
    settle_seconds: float = 2.0
    sim_motion_seconds: float = 2.5
    fake_vlm_latency_s: float = 1.5

    evaluator: str = "placeholder"

    # PRISMBench graded evaluations (app/evals). Model turns allowed per instruction in the
    # action phase (pours + the terminal action + rejected attempts) before it is cut off.
    eval_max_action_turns: int = 8
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @field_validator("camera_rotate")
    @classmethod
    def _check_rotate(cls, v: int) -> int:
        if v not in (0, 90, 180, 270):
            raise ValueError("CAMERA_ROTATE must be 0, 90, 180 or 270")
        return v

    @field_validator("camera_crop", "camera_width", "camera_height", mode="before")
    @classmethod
    def _blank_is_none(cls, v):
        return None if isinstance(v, str) and not v.strip() else v

    @property
    def db_path(self) -> Path:
        return self.data_dir / "prism.db"

    @property
    def images_dir(self) -> Path:
        return self.data_dir / "images"


@lru_cache
def get_settings() -> Settings:
    return Settings()
