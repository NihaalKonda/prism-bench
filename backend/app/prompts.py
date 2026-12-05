import hashlib

from .robot.commands import command_spec
from .settings import Settings
from .vlm.response_parser import OUTPUT_SCHEMA


def render_system_prompt(settings: Settings) -> tuple[str, str]:
    """Returns (prompt text, short version hash). A benchmark stores both when it starts."""
    template = (settings.prompts_dir / "system_prompt.md").read_text(encoding="utf-8")
    text = (
        template.replace("{{COMMAND_SPEC}}", command_spec(settings.max_commands))
        .replace("{{OUTPUT_SCHEMA}}", OUTPUT_SCHEMA)
        .replace("{{MAX_COMMANDS}}", str(settings.max_commands))
        .strip()
    )
    version = hashlib.sha256(text.encode("utf-8")).hexdigest()[:10]
    return text, version
