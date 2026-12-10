"""Local bridge: serves the nexus-orb page and exposes Jarvis state as JSON.

Reads the same files the rest of Jarvis already writes:
  - daemon state:  <tempdir>/jarvis_state          (plain text, JarvisState value)
  - task status:   ~/.config/jarvis/orb_task.json  (executing / done / error)

Run:
  cd ~/Jarvis && PYTHONPATH=src .venv/bin/python -m desktop_app.nexus_bridge
then open http://127.0.0.1:8790/
"""

from __future__ import annotations

import json
import re
import socketserver
import sys
import tempfile
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PAGE_DIR = Path(__file__).resolve().parents[2] / "preview" / "jarvis-nexus"
DAEMON_STATE_FILE = Path(tempfile.gettempdir()) / "jarvis_state"
TASK_FILE = Path.home() / ".config" / "jarvis" / "orb_task.json"
LEVEL_FILE = Path.home() / ".config" / "jarvis" / "tts_level.json"
# Mic button: the page writes the wish here, the daemon applies it and confirms
MIC_CONTROL_FILE = Path.home() / ".config" / "jarvis" / "mic_control.json"
MIC_STATUS_FILE = Path.home() / ".config" / "jarvis" / "mic_status.json"
PORT = 8790

# Daemon JarvisState -> nexus-orb state
DAEMON_TO_NEXUS = {
    "asleep": "idle",
    "idle": "idle",
    "listening": "listening",
    "thinking": "processing",
    "speaking": "speaking",
    "dictating": "listening",
    "dictation_processing": "processing",
}
# Task status -> nexus-orb state (takes priority while active)
TASK_TO_NEXUS = {"executing": "working", "done": "complete", "error": "error"}


def current_state() -> dict:
    daemon = "asleep"
    try:
        daemon = DAEMON_STATE_FILE.read_text(encoding="utf-8").strip() or "asleep"
    except OSError:
        pass

    task = None
    try:
        data = json.loads(TASK_FILE.read_text(encoding="utf-8"))
        if time.time() < float(data["until"]):
            task = str(data["state"])
    except (OSError, ValueError, KeyError, TypeError):
        pass

    level = None
    progress = None
    try:
        data = json.loads(LEVEL_FILE.read_text(encoding="utf-8"))
        if time.time() < float(data["until"]):
            level = float(data["level"])
            progress = data.get("progress")
    except (OSError, ValueError, KeyError, TypeError):
        pass

    task_label = None
    try:
        task_label = json.loads(TASK_FILE.read_text(encoding="utf-8")).get("label")
    except (OSError, ValueError, AttributeError):
        pass

    from jarvis.subtitle import read_subtitle

    requested = False
    try:
        requested = bool(json.loads(MIC_CONTROL_FILE.read_text(encoding="utf-8"))["paused"])
    except (OSError, ValueError, KeyError, TypeError):
        pass
    applied = None
    try:
        value = json.loads(MIC_STATUS_FILE.read_text(encoding="utf-8")).get("paused")
        applied = value if isinstance(value, bool) else None
    except (OSError, ValueError, AttributeError):
        pass

    nexus = TASK_TO_NEXUS.get(task) or DAEMON_TO_NEXUS.get(daemon, "idle")
    return {
        "daemon": daemon, "task": task, "task_label": task_label, "orb": nexus,
        "level": level, "progress": progress, "subtitle": read_subtitle(),
        "mic": {"paused": requested, "applied": applied},
    }


def set_mic_paused(paused: bool) -> None:
    MIC_CONTROL_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = MIC_CONTROL_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps({"paused": paused, "ts": time.time()}), encoding="utf-8")
    tmp.replace(MIC_CONTROL_FILE)


def system_usage() -> dict:
    """CPU and memory of this Mac, for the HUD."""
    import psutil

    mem = psutil.virtual_memory()
    used = mem.total - mem.available
    return {
        "cpu": psutil.cpu_percent(interval=None),
        "mem": round(used / mem.total * 100, 1),
        "mem_used_gb": round(used / 1024 ** 3, 1),
        "mem_total_gb": round(mem.total / 1024 ** 3),
    }


LOG_DIR = Path(__file__).resolve().parents[2] / "logs"
# Repetitive lines that would flood the HUD log panel
LOG_NOISE = ("Audio capture:", "utterance stays below", "utterance captured:", "diary update")
LOG_TAG_RE = re.compile(r"^\[\s*([A-Za-z_]+)\s*\]\s?(.*)$")


def recent_logs(limit: int = 30) -> dict:
    """Last useful lines of the newest daemon log, for the HUD."""
    try:
        files = [p for p in LOG_DIR.glob("daemon*.log") if p.is_file()]
        newest = max(files, key=lambda p: p.stat().st_mtime)
    except (OSError, ValueError):
        return {"file": None, "lines": []}
    try:
        with newest.open("rb") as fh:
            fh.seek(0, 2)
            size = fh.tell()
            fh.seek(max(0, size - 48_000))
            raw = fh.read().decode("utf-8", errors="replace")
    except OSError:
        return {"file": newest.name, "lines": []}
    lines: list[dict] = []
    for text in raw.splitlines()[1:] if size > 48_000 else raw.splitlines():
        text = text.strip()
        if not text or set(text) <= {"─", "-", "="} or any(n in text for n in LOG_NOISE):
            continue
        match = LOG_TAG_RE.match(text)
        tag, msg = (match.group(1).lower(), match.group(2)) if match else ("", text)
        item = {"tag": tag, "text": msg[:240]}
        if lines and lines[-1] == item:
            continue
        lines.append(item)
    return {"file": newest.name, "mtime": newest.stat().st_mtime, "lines": lines[-limit:]}


MEMORY_FEED_MAX_AGE_S = 6 * 3600


def memory_feed() -> dict:
    """Recent memory activity (remembered / saved / learned / forgotten), newest first."""
    try:
        from jarvis.orb_memory import read_feed
        items = read_feed()
    except Exception:
        items = []
    cutoff = time.time() - MEMORY_FEED_MAX_AGE_S
    fresh = [i for i in items if float(i.get("ts") or 0) >= cutoff]
    return {"items": list(reversed(fresh))[:8]}


class Server(ThreadingHTTPServer):
    """Skips the reverse DNS lookup in server_bind(), which stalls on some networks."""

    def server_bind(self):
        socketserver.TCPServer.server_bind(self)
        self.server_name = "localhost"
        self.server_port = self.server_address[1]


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PAGE_DIR), **kwargs)

    def _json(self, data: dict, status: int = 200) -> None:
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802 (stdlib API)
        path = self.path.split("?")[0]
        if path == "/state":
            return self._json(current_state())
        if path == "/system":
            return self._json(system_usage())
        if path == "/logs":
            return self._json(recent_logs())
        if path == "/memory":
            return self._json(memory_feed())
        super().do_GET()

    def do_POST(self):  # noqa: N802 (stdlib API)
        if self.path.split("?")[0] != "/mic":
            return self._json({"error": "not found"}, 404)
        try:
            length = min(int(self.headers.get("Content-Length") or 0), 1024)
            paused = json.loads(self.rfile.read(length) or b"{}")["paused"]
            if not isinstance(paused, bool):
                raise ValueError
        except (ValueError, KeyError, TypeError):
            return self._json({"error": "send {\"paused\": true|false}"}, 400)
        set_mic_paused(paused)
        return self._json(current_state()["mic"])

    def log_message(self, fmt, *args):  # keep the terminal quiet
        pass


def main() -> None:
    if not PAGE_DIR.is_dir():
        sys.exit(f"Pasta da página não encontrada: {PAGE_DIR}")
    server = Server(("127.0.0.1", PORT), Handler)
    print(f"Orbe Jarvis em http://127.0.0.1:{PORT}/  (Ctrl+C para parar)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
