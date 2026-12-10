"""Subtitle channel for the orb window: what the user said and what Jarvis is saying.

Files are written under ~/.config/jarvis and read by the nexus bridge.
Each entry has an expiry time, so stale text disappears on its own.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

SUBTITLE_FILE = Path.home() / ".config" / "jarvis" / "subtitle.json"
SUMMARY_CHARS = 90  # the user's line is shortened to a one-line summary


def _read() -> dict:
    try:
        return json.loads(SUBTITLE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write(data: dict) -> None:
    try:
        SUBTITLE_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = SUBTITLE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(SUBTITLE_FILE)
    except OSError:
        pass


def set_user(text: str, seconds: float = 6.0) -> None:
    """One-line summary of what the user said, shown in a faded line."""
    summary = " ".join(text.split())
    if len(summary) > SUMMARY_CHARS:
        summary = summary[: SUMMARY_CHARS - 1].rstrip() + "…"
    data = _read()
    data.update({"user": summary, "user_until": time.time() + seconds})
    _write(data)


def set_reply(text: str, seconds: float) -> None:
    """Jarvis's reply, shown word by word while it is spoken."""
    data = _read()
    data.update({"reply": " ".join(text.split()), "reply_until": time.time() + seconds})
    _write(data)


def read_subtitle() -> dict:
    """Return the live subtitle fields; expired ones come back as None."""
    data = _read()
    now = time.time()
    return {
        "user": data.get("user") if now < float(data.get("user_until", 0)) else None,
        "reply": data.get("reply") if now < float(data.get("reply_until", 0)) else None,
    }
