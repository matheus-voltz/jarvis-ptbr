"""Task status for the orb: the daemon writes it, the orb reads it.

The shared JarvisState only covers conversation states. Tool work needs
"executing", "done" and "error", so they go through a small file instead.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Optional

_STATUS_FILE = Path.home() / ".config" / "jarvis" / "orb_task.json"


def set_orb_task(state: str, ttl_sec: float = 60.0, label: str | None = None) -> None:
    """Publish a task state (with an optional label, e.g. the tool name) for ttl_sec seconds. Never raises."""
    try:
        _STATUS_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = _STATUS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps({"state": state, "label": label, "until": time.time() + ttl_sec}), encoding="utf-8")
        os.replace(tmp, _STATUS_FILE)
    except Exception:
        pass


def read_orb_task() -> Optional[str]:
    """Return the active task state, or None when absent or expired."""
    try:
        data = json.loads(_STATUS_FILE.read_text(encoding="utf-8"))
        if time.time() < float(data["until"]):
            return str(data["state"])
    except Exception:
        pass
    return None
