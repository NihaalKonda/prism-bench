from pathlib import Path

from app.vlm.client import build_messages, models_match
from app.vlm.registry import ModelRegistry

MODELS_YAML = Path(__file__).resolve().parent.parent / "config" / "models.yaml"


def test_messages_contain_only_system_prompt_operator_prompt_and_image():
    msgs = build_messages("SYSTEM", "Make purple in the top right cup", b"\xff\xd8jpeg", "high")
    assert [m["role"] for m in msgs] == ["system", "user"]
    assert msgs[0]["content"] == "SYSTEM"
    parts = msgs[1]["content"]
    assert [p["type"] for p in parts] == ["image_url", "text"]
    assert parts[0]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert parts[0]["image_url"]["detail"] == "high"
    assert parts[1]["text"] == "Make purple in the top right cup"


def test_models_match():
    assert models_match("anthropic/claude-fable-5.2", "claude-fable-5-2-20261101")
    assert models_match("kimi-k3.1-pro", "kimi-k3.1-pro")
    assert models_match("kimi-k3.1-pro", "kimi-k2.8-preview") is False
    assert models_match("glm-5.4", None) is None


def test_registry_readiness_follows_env(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.delenv("MODAL_KIMI_BASE_URL", raising=False)
    monkeypatch.delenv("MODAL_KIMI_MODEL", raising=False)
    reg = ModelRegistry(MODELS_YAML, dev_mode=False, world=None, fake_latency_s=0)
    keys = [s.key for s in reg.list()]
    assert keys == ["claude-fable-5.2", "gpt-6.2-astra", "gemini-4-neon", "kimi-k3.1-pro", "glm-5.4"]  # fake hidden
    claude = reg.get("claude-fable-5.2")
    assert not claude.ready and any("ANTHROPIC_API_KEY" in i for i in claude.issues)
    kimi = reg.get("kimi-k3.1-pro")
    assert kimi.model == "kimi-k3.1-pro"  # ${MODAL_KIMI_MODEL:-kimi-k3.1-pro}
    assert any("base URL" in i for i in kimi.issues)

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-fable-5-2")
    reg = ModelRegistry(MODELS_YAML, dev_mode=True, world=None, fake_latency_s=0)
    claude = reg.get("claude-fable-5.2")
    assert claude.ready and claude.provider == "anthropic"
    assert claude.model == "claude-fable-5-2"
    assert "test-key" not in str(claude.public())
    assert reg.get("fake").ready
