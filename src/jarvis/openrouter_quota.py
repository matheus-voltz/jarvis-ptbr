"""Remember when OpenRouter refused us (429) so Jarvis skips it until the quota resets.

Without this, every utterance and every reply first tried OpenRouter, waited for
the 429 and only then fell back to local Whisper / Piper, which made Jarvis slow.
"""

from __future__ import annotations

import datetime as _dt
import threading
import time

_lock = threading.Lock()
_blocked_until: dict[str, float] = {}

# A plain 429 (per-minute limit) blocks for this long; the daily free limit
# blocks until 00:00 UTC, when OpenRouter resets it.
SHORT_BLOCK_S = 60.0


def _next_utc_midnight() -> float:
    now = _dt.datetime.now(_dt.timezone.utc)
    tomorrow = (now + _dt.timedelta(days=1)).replace(hour=0, minute=0, second=5, microsecond=0)
    return tomorrow.timestamp()


def note_failure(service: str, status, body: str = "") -> None:
    """Record a 429 from OpenRouter for "stt" or "tts"."""
    if status != 429:
        return
    daily = "per-day" in (body or "").lower() or "per day" in (body or "").lower()
    until = _next_utc_midnight() if daily else time.time() + SHORT_BLOCK_S
    with _lock:
        _blocked_until[service] = max(_blocked_until.get(service, 0.0), until)


def is_blocked(service: str) -> bool:
    with _lock:
        return time.time() < _blocked_until.get(service, 0.0)
