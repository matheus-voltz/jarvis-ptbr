"""OpenRouter free → Google → DeepSeek, with a cooldown on the free tier."""

import json
from unittest.mock import patch

import pytest
import requests

from jarvis.llm.cascade import (
    DEEPSEEK_MODEL,
    FREE_MODELS,
    GOOGLE_CHAT_URL,
    GOOGLE_MODELS,
    reset_state,
)
from jarvis.llm.openai_compatible import OpenAICompatibleBackend

pytestmark = pytest.mark.unit

OPENROUTER = "https://openrouter.ai/api/v1/chat/completions"


class _Resp:
    def __init__(self, status, payload, lines=None):
        self.status_code = status
        self._payload = payload
        self.text = payload if isinstance(payload, str) else json.dumps(payload)
        self.ok = 200 <= status < 300
        self._lines = lines or []

    def json(self):
        if isinstance(self._payload, dict):
            return self._payload
        return json.loads(self.text)

    def raise_for_status(self):
        if not self.ok:
            err = requests.HTTPError(f"status {self.status_code}")
            err.response = self
            raise err

    def iter_lines(self):
        return iter(self._lines)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _ok(model, content="olá"):
    return _Resp(200, {
        "model": model,
        "choices": [{"message": {"role": "assistant", "content": content}}],
    })


@pytest.fixture
def isolated(monkeypatch, tmp_path):
    monkeypatch.setenv("JARVIS_LLM_COOLDOWN_PATH", str(tmp_path / "cool.json"))
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-openrouter")
    monkeypatch.setenv("GEMINI_API_KEY", "test-google")
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    reset_state()
    yield
    reset_state()


def _backend():
    return OpenAICompatibleBackend("https://openrouter.ai/api/v1", api_key="config-key")


def test_free_models_are_tried_as_one_openrouter_list(isolated):
    seen = []

    def post(url, **kwargs):
        seen.append((url, kwargs["json"], kwargs["headers"]))
        return _ok(FREE_MODELS[0])

    with patch("jarvis.llm.http.post", side_effect=post):
        text = _backend().direct("meta/muse-ember-1.1:free", "sys", "oi", timeout_sec=3)

    assert text == "olá"
    assert len(seen) == 1
    url, body, headers = seen[0]
    assert url == OPENROUTER
    assert body["models"] == FREE_MODELS
    assert DEEPSEEK_MODEL not in body["models"]
    assert body["model"] == FREE_MODELS[0]
    assert headers["Authorization"] == "Bearer test-openrouter"


def test_daily_quota_falls_through_to_google_and_then_skips_free(isolated, capsys):
    calls = []

    def post(url, **kwargs):
        body = kwargs["json"]
        calls.append((url, body.get("model"), body.get("models")))
        if body.get("models"):
            return _Resp(429, {"error": {"message": "Rate limit exceeded: free-models-per-day"}})
        return _ok("gemini-2.5-flash", "google")

    with patch("jarvis.llm.http.post", side_effect=post):
        first = _backend().chat("qualquer", [{"role": "user", "content": "oi"}])
        second = _backend().chat("qualquer", [{"role": "user", "content": "de novo"}])

    assert first["message"]["content"] == "google"
    assert second["message"]["content"] == "google"
    free_calls = [item for item in calls if item[2]]
    assert len(free_calls) == 1
    assert calls[0][2] == FREE_MODELS
    assert all(item[0] == GOOGLE_CHAT_URL for item in calls if not item[2])
    assert DEEPSEEK_MODEL not in [item[1] for item in calls]
    assert "Google" in capsys.readouterr().out


def test_google_outage_ends_at_deepseek(isolated, capsys):
    calls = []

    def post(url, **kwargs):
        body = kwargs["json"]
        calls.append((url, body.get("model"), "models" in body))
        if body.get("models"):
            raise requests.Timeout("slow")
        if "generativelanguage" in url:
            return _Resp(503, {"error": "down"})
        return _ok(DEEPSEEK_MODEL, "pago")

    with patch("jarvis.llm.http.post", side_effect=post):
        result = _backend().chat("qualquer", [{"role": "user", "content": "oi"}], timeout_sec=4)

    assert result["message"]["content"] == "pago"
    assert calls[0][2] is True
    assert calls[1][0] == GOOGLE_CHAT_URL
    assert calls[1][1] == GOOGLE_MODELS[0]
    assert calls[-1][1] == DEEPSEEK_MODEL
    assert calls[-1][2] is False
    out = capsys.readouterr().out
    assert "DeepSeek" in out
    assert "deepseek/deepseek-chat" in out


def test_three_free_failures_open_the_breaker(isolated):
    calls = []

    def post(url, **kwargs):
        body = kwargs["json"]
        calls.append(body.get("models"))
        if body.get("models"):
            raise requests.Timeout("slow")
        if "generativelanguage" in url:
            return _Resp(503, "nope")
        return _ok(DEEPSEEK_MODEL, "ok")

    with patch("jarvis.llm.http.post", side_effect=post):
        for _ in range(4):
            _backend().chat("m", [{"role": "user", "content": "oi"}], timeout_sec=2)

    free_attempts = [item for item in calls if item]
    assert len(free_attempts) == 3
    assert calls[-2:] == [None, None] or calls[-1] is None
    assert sum(1 for item in calls if item) == 3


def test_local_server_does_not_cascade(isolated):
    seen = []

    def post(url, **kwargs):
        seen.append((url, kwargs["json"]))
        return _ok("local-model")

    with patch("jarvis.llm.http.post", side_effect=post):
        text = OpenAICompatibleBackend("http://127.0.0.1:1234/v1").direct(
            "local-model", "sys", "oi",
        )

    assert text == "olá"
    assert seen[0][0] == "http://127.0.0.1:1234/v1/chat/completions"
    assert "models" not in seen[0][1]
    assert seen[0][1]["model"] == "local-model"


def test_stream_falls_through_when_free_is_limited(isolated):
    def post(url, **kwargs):
        body = kwargs["json"]
        if body.get("models"):
            return _Resp(429, {"error": {"message": "free-models-per-day"}})
        return _Resp(200, {}, lines=[
            b'data: {"model":"gemini-2.5-flash","choices":[{"delta":{"content":"oi"}}]}',
            b"",
            b"data: [DONE]",
        ])

    tokens = []
    with patch("jarvis.llm.http.post", side_effect=post):
        text = _backend().streaming("m", "sys", "oi", on_token=tokens.append, timeout_sec=3)

    assert text == "oi"
    assert tokens == ["oi"]
