import base64

from app.vlm.anthropic_client import AnthropicClient, to_messages_api
from app.vlm.client import build_messages
from app.vlm.registry import ModelRegistry
from app.settings import Settings


def test_openai_messages_convert_to_messages_api():
    jpeg = b"\xff\xd8fake"
    msgs = build_messages("SYSTEM TEXT", "Make green", jpeg, "high")
    msgs += [{"role": "assistant", "content": '{"plan": []}'}, {"role": "user", "content": "Confirmed."}]
    system, out = to_messages_api(msgs)
    assert system == "SYSTEM TEXT"
    assert [m["role"] for m in out] == ["user", "assistant", "user"]
    image, text = out[0]["content"]
    assert image == {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(jpeg).decode()}}
    assert text == {"type": "text", "text": "Make green"}
    assert out[1]["content"] == [{"type": "text", "text": '{"plan": []}'}]


def test_fable_routes_to_the_anthropic_sdk(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-fable-5-2")
    st = Settings()
    reg = ModelRegistry(st.config_dir / "models.yaml", False, None, 0)
    spec = reg.get("claude-fable-5.2")
    assert spec.provider == "anthropic" and spec.model == "claude-fable-5-2" and spec.ready
    client = reg.client(spec)
    assert isinstance(client, AnthropicClient)
    params = client.request_params()
    assert "temperature" not in params and params["thinking"]["type"] == "adaptive"


def test_missing_anthropic_key_is_reported(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    st = Settings()
    spec = ModelRegistry(st.config_dir / "models.yaml", False, None, 0).get("claude-fable-5.2")
    assert not spec.ready and any("ANTHROPIC_API_KEY" in i for i in spec.issues)
