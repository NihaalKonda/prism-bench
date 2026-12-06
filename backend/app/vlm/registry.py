"""Loads config/models.yaml and hands out a client per model."""

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from ..sim.world import SimWorld
from .client import OpenAICompatClient, VLMClient
from .anthropic_client import AnthropicClient
from .fake import FakeVLMClient

_ENV_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}")


def _interpolate(value: Any, missing: list[str]) -> Any:
    if isinstance(value, str):

        def repl(m: re.Match) -> str:
            name, default = m.group(1), m.group(2)
            env = os.environ.get(name)
            if env:
                return env
            if default is not None:
                return default
            missing.append(name)
            return ""

        return _ENV_RE.sub(repl, value)
    if isinstance(value, dict):
        return {k: _interpolate(v, missing) for k, v in value.items()}
    if isinstance(value, list):
        return [_interpolate(v, missing) for v in value]
    return value


@dataclass
class ModelSpec:
    key: str
    label: str
    vendor: str | None
    route: str
    provider: str  # openai_compat | fake
    model: str
    base_url: str | None
    api_key_env: str | None
    api_key: str | None = field(repr=False)
    extra_headers: dict[str, str] = field(default_factory=dict, repr=False)
    extra_body: dict[str, Any] = field(default_factory=dict)
    max_tokens: int | None = None
    max_tokens_param: str = "max_tokens"
    temperature: float | None = None
    timeout_s: float = 180
    retries: int = 2
    image_detail: str | None = "high"
    dev_only: bool = False
    issues: list[str] = field(default_factory=list)

    @property
    def ready(self) -> bool:
        return not self.issues

    def public(self) -> dict[str, Any]:
        """Safe to send to the browser and to store with a benchmark (no secrets)."""
        return {
            "key": self.key,
            "label": self.label,
            "vendor": self.vendor,
            "route": self.route,
            "provider": self.provider,
            "model": self.model,
            "base_url": self.base_url,
            "max_tokens": self.max_tokens,
            "max_tokens_param": self.max_tokens_param,
            "temperature": self.temperature,
            "timeout_s": self.timeout_s,
            "retries": self.retries,
            "image_detail": self.image_detail,
            "extra_body": self.extra_body or None,
            "dev_only": self.dev_only,
            "ready": self.ready,
            "issues": self.issues,
        }


class ModelRegistry:
    def __init__(self, path: Path, dev_mode: bool, world: SimWorld | None, fake_latency_s: float):
        self.path = path
        self.dev_mode = dev_mode
        self.world = world
        self.fake_latency_s = fake_latency_s
        self._specs = self._load()
        self._clients: dict[str, VLMClient] = {}

    def _load(self) -> dict[str, ModelSpec]:
        cfg = yaml.safe_load(self.path.read_text()) or {}
        routes: dict[str, dict] = cfg.get("routes") or {}
        defaults: dict = cfg.get("defaults") or {}
        specs: dict[str, ModelSpec] = {}
        for entry in cfg.get("models") or []:
            route_name = entry.get("route", "")
            route = routes.get(route_name)
            issues: list[str] = []
            missing: list[str] = []
            if route is None:
                issues.append(f"Unknown route '{route_name}' in models.yaml")
                route = {}
            merged = {**defaults, **{k: v for k, v in route.items() if k not in ("base_url", "api_key_env", "provider")}, **entry}
            provider = route.get("provider", "openai_compat")
            base_url = _interpolate(route.get("base_url"), missing) or None
            api_key_env = route.get("api_key_env")
            api_key = os.environ.get(api_key_env) if api_key_env else None
            model = _interpolate(str(entry.get("model", "")), missing)
            extra_headers = _interpolate(merged.get("extra_headers") or {}, missing)
            extra_body = _interpolate(merged.get("extra_body") or {}, missing)

            if provider == "openai_compat":
                if not base_url:
                    issues.append(f"Set the base URL for route '{route_name}' in backend/.env")
                if api_key_env and not api_key:
                    issues.append(f"Set {api_key_env} in backend/.env")
                for name in dict.fromkeys(missing):
                    issues.append(f"Set {name} in backend/.env")
            if provider == "anthropic":
                if api_key_env and not api_key:
                    issues.append(f"Set {api_key_env} in backend/.env")
                for name in dict.fromkeys(missing):
                    issues.append(f"Set {name} in backend/.env")
            if not model:
                issues.append("No model name configured")

            spec = ModelSpec(
                key=str(entry["key"]),
                label=str(entry.get("label", entry["key"])),
                vendor=entry.get("vendor"),
                route=route_name,
                provider=provider,
                model=model,
                base_url=base_url,
                api_key_env=api_key_env,
                api_key=api_key,
                extra_headers={str(k): str(v) for k, v in extra_headers.items()},
                extra_body=extra_body,
                max_tokens=merged.get("max_tokens"),
                max_tokens_param=str(merged.get("max_tokens_param", "max_tokens")),
                temperature=merged.get("temperature"),
                timeout_s=float(merged.get("timeout_s", 180)),
                retries=int(merged.get("retries", 2)),
                image_detail=merged.get("image_detail"),
                dev_only=bool(entry.get("dev_only", False)),
                issues=list(dict.fromkeys(issues)),
            )
            specs[spec.key] = spec
        return specs

    def list(self) -> list[ModelSpec]:
        return [s for s in self._specs.values() if self.dev_mode or not s.dev_only]

    def get(self, key: str) -> ModelSpec:
        spec = self._specs.get(key)
        if spec is None or (spec.dev_only and not self.dev_mode):
            raise KeyError(key)
        return spec

    def client(self, spec: ModelSpec) -> VLMClient:
        if not spec.ready:
            raise RuntimeError(f"{spec.label} is not configured: {'; '.join(spec.issues)}")
        if spec.key not in self._clients:
            if spec.provider == "fake":
                self._clients[spec.key] = FakeVLMClient(self.world, self.fake_latency_s)
            elif spec.provider == "anthropic":
                self._clients[spec.key] = AnthropicClient(spec)
            else:
                self._clients[spec.key] = OpenAICompatClient(spec)
        return self._clients[spec.key]
