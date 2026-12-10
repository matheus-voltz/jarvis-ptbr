"""Memory activity for the orb panel: the daemon writes it, the orb reads it.

Each entry says what Jarvis did with his memory in the current conversation:
"lembrou" (a saved fact was used), "guardou" (saved on request),
"aprendeu" (learned after the conversation) or "esqueceu" (deleted).
Kept in a small JSON file, newest last, capped and local only.
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import List

FEED_FILE = Path(os.environ.get("JARVIS_ORB_MEMORY_FILE") or Path.home() / ".config" / "jarvis" / "orb_memory.json")
MAX_ITEMS = 12
_lock = threading.Lock()


def read_feed(path: Path = FEED_FILE) -> List[dict]:
    try:
        items = json.loads(path.read_text(encoding="utf-8"))
        return items if isinstance(items, list) else []
    except Exception:
        return []


def note(kind: str, text: str, path: Path = FEED_FILE) -> None:
    """Add one entry. Repeats of the same text move to the top. Never raises."""
    text = " ".join((text or "").split())[:160]
    if not text:
        return
    try:
        with _lock:
            items = [i for i in read_feed(path) if not (i.get("kind") == kind and i.get("text") == text)]
            items.append({"kind": kind, "text": text, "ts": time.time()})
            items = items[-MAX_ITEMS:]
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
            os.chmod(tmp, 0o600)
            os.replace(tmp, path)
    except Exception:
        pass
