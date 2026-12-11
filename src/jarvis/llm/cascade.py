"""Chat fallback across OpenRouter free models, Google AI Studio, then DeepSeek.

Used only when the configured base URL is OpenRouter. Local OpenAI-compatible
servers keep the single-request path.

Order, stopped at the first usable reply:
1. OpenRouter ``models`` array of free models (one request).
2. Google's OpenAI-compatible endpoint (``gemini-3.5-flash``, then
   ``gemini-flash-lite-latest`` if that model is missing).
3. ``deepseek/deepseek-chat`` on OpenRouter (paid, same OpenRouter key).

A daily free-tier quota, or three free-tier failures in a row, puts step 1
on cooldown so later turns skip a provider we already know is blocked.
Keys come from the environment, never from source.
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import requests

from . import http
from .backend import ToolsNotSupportedError
from .errors import is_timeout_error
from .streaming import check_stream_deadline, iter_stream_lines

FREE_MODELS: List[str] = [
    "google/gemma-4-31b-it:free",
    "meta/muse-ember-1.1:free",
    "nvidia/nemotron-3.5-super-vl:free",
]
GOOGLE_CHAT_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
GOOGLE_MODELS: List[str] = ["gemini-3.5-flash", "gemini-flash-lite-latest"]
DEEPSEEK_MODEL = "deepseek/deepseek-chat"

# Statuses that mean "this provider cannot answer", so the next one should run.
_FAILOVER_STATUS = {402, 404, 408, 429, 500, 502, 503, 504}
_STREAK_LIMIT = 3
_HOUR_S = 3600.0

_lock = threading.Lock()
_until: float = 0.0
_streak: int = 0
_loaded = False


def uses_cascade(base_url: str) -> bool:
    return "openrouter.ai" in (base_url or "").lower()


def reset_state() -> None:
    """Clear the in-memory breaker. Tests also point the state file elsewhere."""
    global _until, _streak, _loaded
    with _lock:
        _until = 0.0
        _streak = 0
        _loaded = True
        path = _state_path()
        try:
            path.unlink()
        except OSError:
            pass


def _state_path() -> Path:
    override = os.environ.get("JARVIS_LLM_COOLDOWN_PATH", "").strip()
    if override:
        return Path(override)
    return Path.home() / ".cache" / "jarvis" / "llm_free_cooldown.json"


def _next_utc_midnight() -> float:
    now = _dt.datetime.now(_dt.timezone.utc)
    tomorrow = (now + _dt.timedelta(days=1)).replace(
        hour=0, minute=0, second=5, microsecond=0,
    )
    return tomorrow.timestamp()


def _load_state() -> None:
    global _until, _streak, _loaded
    if _loaded:
        return
    _loaded = True
    try:
        data = json.loads(_state_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if isinstance(data, dict):
        try:
            _until = float(data.get("until") or 0.0)
        except (TypeError, ValueError):
            _until = 0.0
        try:
            _streak = int(data.get("streak") or 0)
        except (TypeError, ValueError):
            _streak = 0


def _save_state() -> None:
    path = _state_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps({"until": _until, "streak": _streak}),
            encoding="utf-8",
        )
    except OSError:
        pass


def free_blocked() -> bool:
    with _lock:
        _load_state()
        return time.time() < _until


def _note_free_failure(body: str) -> None:
    """Cooldown until UTC midnight on a daily quota, else after repeated failures."""
    global _until, _streak
    text = (body or "").lower()
    daily = any(token in text for token in ("per-day", "per day", "free-models-per-day", "daily"))
    with _lock:
        _load_state()
        if daily:
            _until = max(_until, _next_utc_midnight())
            _streak = 0
        else:
            _streak += 1
            if _streak >= _STREAK_LIMIT:
                _until = max(_until, time.time() + _HOUR_S)
                _streak = 0
        _save_state()


def _note_free_success() -> None:
    global _streak
    with _lock:
        _load_state()
        _streak = 0
        _save_state()


def _env_or_file(names: List[str], filename: str) -> str:
    for name in names:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    path = Path.home() / ".config" / "jarvis" / filename
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return ""
    wanted = set(names)
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key.strip() in wanted:
            cleaned = value.strip().strip('"').strip("'")
            if cleaned:
                return cleaned
    return ""


def openrouter_key(fallback: str = "") -> str:
    found = _env_or_file(["OPENROUTER_API_KEY"], ".env")
    return found or (fallback or "").strip()


def google_key() -> str:
    return _env_or_file(["GEMINI_API_KEY", "GOOGLE_API_KEY"], "gemini.env")


def _headers(key: str) -> Dict[str, str]:
    return {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {key}",
    }


def _message(data: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(data, dict):
        return None
    msg = data.get("message")
    if isinstance(msg, dict):
        return msg
    choices = data.get("choices")
    if isinstance(choices, list) and choices and isinstance(choices[0], dict):
        msg = choices[0].get("message")
        if isinstance(msg, dict):
            return msg
    return None


def _usable(data: Any) -> bool:
    msg = _message(data)
    if not isinstance(msg, dict):
        return False
    content = msg.get("content")
    if isinstance(content, str) and content.strip():
        return True
    return bool(msg.get("tool_calls"))


def _served_model(data: Any, fallback: str) -> str:
    if isinstance(data, dict):
        model = data.get("model")
        if isinstance(model, str) and model.strip():
            return model.strip()
    return fallback


def _log_reply(label: str, model: str) -> None:
    # Daemon log: which provider and which model actually answered.
    print(f"  🧠 Resposta via {label} ({model})", flush=True)


class _Step:
    def __init__(self, kind: str, label: str, url: str, key: str, model: str, free: bool) -> None:
        self.kind = kind
        self.label = label
        self.url = url
        self.key = key
        self.model = model
        self.free = free

    def body(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        body = dict(payload)
        body.pop("models", None)
        body["model"] = self.model
        if self.free:
            body["models"] = list(FREE_MODELS)
        return body


def _plan(openrouter_url: str, or_key: str) -> List[_Step]:
    steps: List[_Step] = []
    if or_key and not free_blocked():
        steps.append(_Step(
            "openrouter-free", "OpenRouter grátis", openrouter_url, or_key, FREE_MODELS[0], True,
        ))
    gkey = google_key()
    if gkey:
        for model in GOOGLE_MODELS:
            steps.append(_Step("google", "Google", GOOGLE_CHAT_URL, gkey, model, False))
    elif not steps:
        print("  ↪️ Google sem chave (GEMINI_API_KEY ou GOOGLE_API_KEY)", flush=True)
    if or_key:
        steps.append(_Step(
            "openrouter-deepseek", "DeepSeek", openrouter_url, or_key, DEEPSEEK_MODEL, False,
        ))
    return steps


class _Hit:
    def __init__(self, kind: str, status: Optional[int] = None, body: str = "", data: Any = None) -> None:
        self.kind = kind
        self.status = status
        self.body = body
        self.data = data


def _post(step: _Step, payload: Dict[str, Any], timeout_sec: float) -> _Hit:
    try:
        with http.post(
            step.url,
            json=step.body(payload),
            headers=_headers(step.key),
            timeout=timeout_sec,
        ) as resp:
            status = resp.status_code
            if status in _FAILOVER_STATUS or status in (400, 401, 403):
                try:
                    text = (resp.text or "")[:400]
                except Exception:
                    text = ""
                kind = "bad_request" if status == 400 else "auth" if status in (401, 403) else "failover"
                return _Hit(kind, status, text)
            try:
                resp.raise_for_status()
                data = resp.json()
            except requests.exceptions.HTTPError:
                return _Hit("http", status, "")
            return _Hit("ok", status, "", data)
    except requests.exceptions.Timeout:
        return _Hit("timeout")
    except requests.exceptions.ConnectionError as exc:
        if is_timeout_error(exc):
            return _Hit("timeout")
        return _Hit("connection")
    except Exception:
        return _Hit("error")


def _skip_reason(hit: _Hit) -> str:
    if hit.kind == "timeout":
        return "timeout"
    if hit.kind == "connection":
        return "sem conexão"
    if hit.status is not None:
        return f"HTTP {hit.status}"
    return hit.kind


def complete(
    openrouter_url: str,
    openrouter_key_fallback: str,
    payload: Dict[str, Any],
    timeout_sec: float,
    tools: bool,
) -> Optional[Dict[str, Any]]:
    """Return the raw JSON of the first provider that answers, or None.

    Raises ToolsNotSupportedError when every provider rejects tools with 400,
    and ConnectionError when every provider is unreachable (and none timed out).
    """
    or_key = openrouter_key(openrouter_key_fallback)
    steps = _plan(openrouter_url, or_key)
    if not steps:
        print("  ❌ LLM sem chave de provedor", flush=True)
        return None

    saw_timeout = False
    saw_connection = False
    tool_rejections = 0
    attempted = 0
    skip_openrouter = False
    google_failed = False

    for step in steps:
        if skip_openrouter and step.kind.startswith("openrouter"):
            continue
        if google_failed and step.kind == "google":
            continue
        attempted += 1
        hit = _post(step, payload, timeout_sec)
        if hit.kind == "ok" and _usable(hit.data):
            if step.free:
                _note_free_success()
            _log_reply(step.label, _served_model(hit.data, step.model))
            return hit.data if isinstance(hit.data, dict) else None
        if hit.kind == "ok":
            # 200 with nothing we can say or call. Try the next provider.
            hit = _Hit("failover", hit.status, "")

        if step.free and hit.kind in {"failover", "timeout", "connection", "bad_request", "error", "http"}:
            _note_free_failure(hit.body if hit.status == 429 else "")

        if hit.kind == "timeout":
            saw_timeout = True
        elif hit.kind == "connection":
            saw_connection = True
        elif hit.kind == "auth" and step.kind.startswith("openrouter"):
            skip_openrouter = True
        elif hit.kind == "bad_request" and tools:
            tool_rejections += 1
        elif hit.kind == "bad_request" and not tools:
            print(f"  ❌ LLM HTTP error (status {hit.status})", flush=True)
            return None
        elif step.kind == "google" and not (hit.kind == "failover" and hit.status == 404):
            # Flash and lite share a quota. A 404 means the model name is wrong.
            google_failed = True

        if step.kind == "google" and hit.kind == "failover" and hit.status == 404 and step.model == GOOGLE_MODELS[0]:
            print(f"  ↪️ {step.label} sem o modelo {step.model}, tentando o lite", flush=True)
            continue

        if hit.kind in {"failover", "timeout", "connection", "auth", "bad_request", "error", "http"}:
            print(f"  ↪️ {step.label} indisponível ({_skip_reason(hit)})", flush=True)
            continue

    if tools and tool_rejections and tool_rejections == attempted:
        raise ToolsNotSupportedError(
            "Providers returned HTTP 400 — native tools API not supported"
        )
    if saw_connection and not saw_timeout:
        print("  ❌ LLM connection error", flush=True)
        raise requests.exceptions.ConnectionError("llm providers unreachable")
    if saw_timeout:
        print(f"  ⏱️ LLM request timed out (configured timeout: {timeout_sec:g}s)", flush=True)
    return None


def stream(
    openrouter_url: str,
    openrouter_key_fallback: str,
    payload: Dict[str, Any],
    timeout_sec: float,
    on_token: Optional[Callable[[str], None]] = None,
) -> Optional[str]:
    """Stream the first provider that yields text."""
    or_key = openrouter_key(openrouter_key_fallback)
    steps = _plan(openrouter_url, or_key)
    if not steps:
        print("  ❌ LLM sem chave de provedor", flush=True)
        return None
    return _stream_open(steps, payload, timeout_sec, on_token)


def _stream_open(
    steps: List[_Step],
    payload: Dict[str, Any],
    timeout_sec: float,
    on_token: Optional[Callable[[str], None]],
) -> Optional[str]:
    saw_timeout = False
    google_failed = False
    skip_openrouter = False
    for step in steps:
        if google_failed and step.kind == "google":
            continue
        if skip_openrouter and step.kind.startswith("openrouter"):
            continue
        deadline = time.monotonic() + timeout_sec
        try:
            with http.post(
                step.url,
                json=step.body(payload),
                headers=_headers(step.key),
                timeout=timeout_sec,
                stream=True,
            ) as resp:
                status = resp.status_code
                if status in _FAILOVER_STATUS or status in (400, 401, 403):
                    try:
                        text = (resp.text or "")[:400]
                    except Exception:
                        text = ""
                    if step.free:
                        _note_free_failure(text if status == 429 else "")
                    if status in (401, 403) and step.kind.startswith("openrouter"):
                        skip_openrouter = True
                    if step.kind == "google" and status != 404:
                        google_failed = True
                    print(f"  ↪️ {step.label} indisponível (HTTP {status})", flush=True)
                    continue
                resp.raise_for_status()
                parts: List[str] = []
                served = step.model
                for raw in iter_stream_lines(resp, deadline):
                    if not raw:
                        continue
                    line = raw.decode("utf-8", errors="ignore") if isinstance(raw, bytes) else raw
                    if not line.startswith("data:"):
                        continue
                    payload_str = line[len("data:"):].strip()
                    if payload_str == "[DONE]":
                        break
                    try:
                        chunk = json.loads(payload_str)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(chunk, dict) and isinstance(chunk.get("model"), str) and chunk["model"].strip():
                        served = chunk["model"].strip()
                    choices = chunk.get("choices") if isinstance(chunk, dict) else None
                    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
                        continue
                    delta = choices[0].get("delta")
                    if not isinstance(delta, dict):
                        continue
                    content = delta.get("content")
                    if isinstance(content, str) and content:
                        parts.append(content)
                        if on_token:
                            on_token(content)
                check_stream_deadline(deadline)
                text = "".join(parts).strip()
                if not text:
                    print(f"  ↪️ {step.label} respondeu vazio", flush=True)
                    continue
                if step.free:
                    _note_free_success()
                _log_reply(step.label, served)
                return "".join(parts)
        except requests.exceptions.Timeout:
            saw_timeout = True
            if step.free:
                _note_free_failure("")
            print(f"  ↪️ {step.label} indisponível (timeout)", flush=True)
        except requests.exceptions.ConnectionError as exc:
            if is_timeout_error(exc):
                saw_timeout = True
                if step.free:
                    _note_free_failure("")
                print(f"  ↪️ {step.label} indisponível (timeout)", flush=True)
                continue
            if step.free:
                _note_free_failure("")
            print(f"  ↪️ {step.label} indisponível (sem conexão)", flush=True)
        except Exception:
            print(f"  ↪️ {step.label} indisponível (erro)", flush=True)
    if saw_timeout:
        print(f"  ⏱️ LLM request timed out (configured timeout: {timeout_sec:g}s)", flush=True)
    return None
