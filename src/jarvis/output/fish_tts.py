"""fish.audio text-to-speech engine (cloud).

Configuration is read from ~/.config/jarvis/fish.env, never from the chat or the code:

    FISH_API_KEY=...        # your fish.audio API key
    FISH_VOICE_ID=...       # the voice model id to use
    FISH_MODEL=...          # optional: the speech model (e.g. s2.1); empty = API default

Set tts_engine to "fish" in ~/.config/jarvis/config.json to use it.
Each reply is sent to fish.audio, so the text leaves this Mac.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
import threading
from pathlib import Path
from typing import Callable, Optional

import numpy as np

from ..debug import debug_log
from . import speech_level

ENV_FILE = Path.home() / ".config" / "jarvis" / "fish.env"
API_URL = "https://api.fish.audio/v1/tts"
OPENROUTER_URL = "https://openrouter.ai/api/v1/audio/speech"
DEFAULT_MODEL = "s2.1-pro"  # unverified ID: the first real call confirms it
TIMEOUT_SEC = 40
# Spoken lines are kept as mp3 on disk so a repeated line plays at once without a new API call.
CACHE_DIR = Path(os.environ.get("JARVIS_TTS_CACHE_DIR") or Path.home() / ".cache" / "jarvis" / "tts")
CACHE_MAX_MB = float(os.environ.get("JARVIS_TTS_CACHE_MB", "200"))  # 0 turns the cache off


def _load_env() -> dict:
    values = {}
    try:
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip('"').strip("'")
    except OSError:
        pass
    return values


class FishTTS:
    """Same interface as PiperTTS: start, stop, speak, interrupt, enabled."""

    def __init__(self, enabled: bool = True):
        env = _load_env()
        self.api_key = os.environ.get("FISH_API_KEY") or env.get("FISH_API_KEY", "")
        self.voice_id = os.environ.get("FISH_VOICE_ID") or env.get("FISH_VOICE_ID", "")
        self.model = os.environ.get("FISH_MODEL") or env.get("FISH_MODEL") or DEFAULT_MODEL
        # FISH_PROVIDER=openrouter: synthesize via OpenRouter with the chat key from config.json.
        self.provider = (os.environ.get("FISH_PROVIDER") or env.get("FISH_PROVIDER") or "fish").lower()
        if self.provider == "openrouter":
            try:
                import json
                cfg = json.loads((Path.home() / ".config" / "jarvis" / "config.json").read_text(encoding="utf-8"))
                self.api_key = cfg.get("llm_api_key", "") or self.api_key
            except (OSError, ValueError):
                pass
        self.enabled = enabled and bool(self.api_key and self.voice_id)
        self._interrupt = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._speaking = False
        self._stream = None
        self._last_text = ""
        self._fallback = None
        if enabled and not self.enabled:
            print(f"  ⚠️ fish.audio desativado: falta FISH_API_KEY ou FISH_VOICE_ID em {ENV_FILE}", flush=True)

    def start(self) -> None:
        if self.enabled:
            print("✅ fish.audio TTS pronto", flush=True)

    def stop(self) -> None:
        self.interrupt()

    def is_speaking(self) -> bool:
        if self._fallback and getattr(self._fallback, "is_speaking", None):
            try:
                if self._fallback.is_speaking():
                    return True
            except Exception:
                pass
        return self._speaking

    def get_last_spoken_text(self) -> str:
        return self._last_text

    def interrupt(self) -> None:
        self._interrupt.set()
        if self._fallback:
            try:
                self._fallback.interrupt()
            except Exception:
                pass
        stream = self._stream
        if stream is not None:
            try:
                stream.abort()
            except Exception:
                pass

    def speak(self, text: str, completion_callback: Optional[Callable[[], None]] = None,
              duration_callback: Optional[Callable[[float], None]] = None) -> None:
        if not self.enabled or not text.strip():
            if completion_callback is not None:
                completion_callback()
            return
        self._last_text = text
        # Queue behind the line that is still playing. Starting a new line on top
        # of it cut the earlier one off mid-word (e.g. the "Claro, já vejo isso"
        # filler before a tool result).
        previous = self._thread
        self._thread = threading.Thread(
            target=self._run_after, args=(previous, text, completion_callback, duration_callback), daemon=True)
        self._thread.start()

    def _run_after(self, previous, text, completion_callback, duration_callback) -> None:
        if previous is not None and previous.is_alive() and previous is not threading.current_thread():
            previous.join()
        self._interrupt.clear()
        self._run(text, completion_callback, duration_callback)

    def _run(self, text, completion_callback, duration_callback) -> None:
        import sounddevice as sd

        interrupted = False
        # Synthesize with one retry (free OpenRouter models rate-limit with 429);
        # if the cloud voice still fails, speak with the local Piper voice instead of staying silent.
        from .. import openrouter_quota
        samples = None
        cached = self._cache_get(text)
        if cached is not None:
            samples, sample_rate = cached
        # After a 429 the quota is gone until it resets: go straight to Piper.
        if samples is not None:
            attempts = 0  # cached line: no API call needed
        elif self.provider == "openrouter" and openrouter_quota.is_blocked("tts"):
            attempts = 0
        else:
            attempts = 2
        for attempt in range(attempts):
            try:
                samples, sample_rate = self._synthesize(text)
                break
            except Exception as exc:
                print(f"  ⚠️ fish.audio falhou (tentativa {attempt + 1}): {exc}", flush=True)
                debug_log(f"fish.audio error: {exc}", "tts")
                response = getattr(exc, "response", None)
                status = getattr(response, "status_code", None)
                if self.provider == "openrouter" and status == 429:
                    openrouter_quota.note_failure("tts", status, getattr(response, "text", "") or "")
                    break
                if self._interrupt.wait(2.0):
                    break
        if samples is None:
            if self._interrupt.is_set():
                return
            fallback = self._fallback_engine()
            if fallback is not None:
                fallback.speak(text, completion_callback=completion_callback, duration_callback=duration_callback)
            elif completion_callback is not None:
                completion_callback()
            return
        self._speaking = True
        try:
            if duration_callback is not None:
                duration_callback(len(samples) / sample_rate)
            position = [0]
            block = 1024

            def callback(outdata, frames, time_info, status):
                if self._interrupt.is_set():
                    raise sd.CallbackAbort()
                start = position[0]
                end = start + frames
                chunk = samples[start:end]
                speech_level.publish_chunk(chunk, min(1.0, end / max(1, len(samples))))
                if len(chunk) < frames:
                    outdata[:len(chunk), 0] = chunk
                    outdata[len(chunk):, 0] = 0
                    raise sd.CallbackStop()
                outdata[:, 0] = chunk
                position[0] = end

            stream = sd.OutputStream(samplerate=sample_rate, channels=1, dtype="int16",
                                     blocksize=block, callback=callback)
            self._stream = stream
            stream.start()
            while stream.active and not self._interrupt.is_set():
                self._interrupt.wait(0.05)
            interrupted = self._interrupt.is_set()
        except Exception as exc:
            print(f"  ⚠️ fish.audio falhou: {exc}", flush=True)
            debug_log(f"fish.audio error: {exc}", "tts")
        finally:
            try:
                if self._stream is not None:
                    self._stream.close()
            except Exception:
                pass
            self._stream = None
            self._speaking = False
            speech_level.clear()
        if completion_callback is not None and not interrupted:
            completion_callback()

    def _fallback_engine(self):
        """Local Piper voice used when the cloud voice fails (built once, on first need)."""
        if self._fallback is None:
            try:
                from .tts import PiperTTS
                model = Path.home() / ".local" / "share" / "jarvis" / "models" / "piper" / "pt_BR-faber-medium.onnx"
                self._fallback = PiperTTS(enabled=True, model_path=str(model), length_scale=0.9)
                self._fallback.start()
                print("  🔁 usando voz local (Piper) como reserva", flush=True)
            except Exception as exc:
                debug_log(f"piper fallback unavailable: {exc}", "tts")
                self._fallback = False
        return self._fallback or None

    def _cache_path(self, text: str) -> Path:
        key = "\x1f".join([self.provider, self.model or "", self.voice_id, text.strip()])
        return CACHE_DIR / (hashlib.sha256(key.encode("utf-8")).hexdigest() + ".mp3")

    def _cache_get(self, text: str):
        if CACHE_MAX_MB <= 0:
            return None
        path = self._cache_path(text)
        try:
            content = path.read_bytes()
            os.utime(path)  # mark as recently used so pruning keeps it
            result = self._decode(content)
            debug_log(f"fish.audio cache hit: {path.name[:12]}", "tts")
            return result
        except FileNotFoundError:
            return None
        except Exception as exc:
            debug_log(f"fish.audio cache read failed: {exc}", "tts")
            try:
                path.unlink()
            except OSError:
                pass
            return None

    def _cache_put(self, text: str, content: bytes) -> None:
        if CACHE_MAX_MB <= 0 or not content:
            return
        try:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            path = self._cache_path(text)
            tmp = path.with_suffix(".tmp")
            tmp.write_bytes(content)
            tmp.replace(path)
            self._cache_prune()
        except Exception as exc:
            debug_log(f"fish.audio cache write failed: {exc}", "tts")

    def _cache_prune(self) -> None:
        files = [(f.stat().st_mtime, f.stat().st_size, f) for f in CACHE_DIR.glob("*.mp3")]
        total = sum(size for _, size, _ in files)
        limit = CACHE_MAX_MB * 1024 * 1024
        for _, size, f in sorted(files):
            if total <= limit:
                break
            try:
                f.unlink()
                total -= size
            except OSError:
                pass

    def _synthesize(self, text: str):
        content = self._fetch_mp3(text)
        result = self._decode(content)
        self._cache_put(text, content)
        return result

    def _fetch_mp3(self, text: str) -> bytes:
        import requests

        if self.provider == "openrouter":
            # OpenRouter's OpenAI-compatible speech endpoint (e.g. fish-audio/s3-pro:free).
            response = requests.post(
                OPENROUTER_URL,
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                json={"model": self.model, "input": text, "voice": self.voice_id, "response_format": "mp3"},
                timeout=TIMEOUT_SEC,
            )
            response.raise_for_status()
            return response.content
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        if self.model:
            headers["model"] = self.model
        response = requests.post(
            API_URL,
            headers=headers,
            json={"text": text, "reference_id": self.voice_id, "format": "mp3"},
            timeout=TIMEOUT_SEC,
        )
        response.raise_for_status()
        return response.content

    def _decode(self, content: bytes):
        # The API returns mp3; decode to 16-bit mono PCM with ffmpeg (already installed).
        rate = 44100
        decoded = subprocess.run(
            ["ffmpeg", "-loglevel", "error", "-i", "pipe:0", "-f", "s16le", "-ac", "1", "-ar", str(rate), "pipe:1"],
            input=content, capture_output=True, timeout=TIMEOUT_SEC,
        )
        if decoded.returncode != 0 or not decoded.stdout:
            raise RuntimeError(f"falha ao decodificar o áudio do fish.audio: {decoded.stderr[:200]!r}")
        samples = np.frombuffer(decoded.stdout, dtype=np.int16).copy()
        return samples, rate
