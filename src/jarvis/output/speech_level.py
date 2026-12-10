"""Publishes the amplitude of the voice being played, for the orb.

The Piper playback callback calls publish_chunk() with each block of samples.
The value is written to ~/.config/jarvis/tts_level.json, which the nexus bridge reads.
Files are written at most every 50 ms, and the value expires after 0.5 s.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

LEVEL_FILE = Path.home() / ".config" / "jarvis" / "tts_level.json"
_MIN_INTERVAL = 0.05
_last_write = 0.0


def _write(level: float, progress: float | None = None) -> None:
    global _last_write
    try:
        LEVEL_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = LEVEL_FILE.with_suffix(".tmp")
        payload = {"level": level, "until": time.time() + 0.5}
        if progress is not None:
            payload["progress"] = progress
        tmp.write_text(json.dumps(payload), encoding="utf-8")
        tmp.replace(LEVEL_FILE)
        _last_write = time.monotonic()
    except OSError:
        pass


def publish_chunk(samples, progress: float | None = None) -> None:
    """samples: numpy array of int16 PCM; progress: fraction of the utterance played.
    Never raises into the audio thread."""
    if time.monotonic() - _last_write < _MIN_INTERVAL:
        return
    try:
        import numpy as np

        x = np.asarray(samples, dtype=np.float32) / 32768.0
        rms = float(np.sqrt(np.mean(x * x))) if x.size else 0.0
        _write(min(1.0, rms * 4.0), progress)
    except Exception:
        pass


def clear() -> None:
    _write(0.0)
