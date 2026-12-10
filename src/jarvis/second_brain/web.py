"""Local page to see, fix and delete everything in the second brain.

Bound to 127.0.0.1. The Host check blocks DNS rebinding, and writes need a
custom header, which another website cannot send without a CORS preflight that
this server never grants.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from ..debug import debug_log
from .store import CATEGORIES, forget_in_graph, open_brain

PORT = 8791
URL = f"http://127.0.0.1:{PORT}/"
_PAGE = Path(__file__).with_name("page.html")


def make_server(db_path: str, port: int = PORT) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # keep the daemon log clean
            pass

        def _local(self) -> bool:
            actual = self.server.server_address[1]
            return self.headers.get("Host", "") in (f"127.0.0.1:{actual}", f"localhost:{actual}")

        def _send(self, status: int, body: bytes, kind: str = "application/json"):
            self.send_response(status)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, data, status: int = 200):
            self._send(status, json.dumps(data, ensure_ascii=False).encode())

        def do_GET(self):
            if not self._local():
                return self._json({"error": "forbidden"}, 403)
            if self.path == "/":
                return self._send(200, _PAGE.read_bytes(), "text/html")
            if self.path == "/api/memories":
                with open_brain(db_path) as brain:
                    return self._json({"categories": CATEGORIES, "memories": brain.export()})
            return self._json({"error": "not found"}, 404)

        def do_POST(self):
            if not self._local() or self.headers.get("X-Jarvis-Brain") != "1":
                return self._json({"error": "forbidden"}, 403)
            try:
                length = min(int(self.headers.get("Content-Length", 0)), 20000)
                data = json.loads(self.rfile.read(length) or b"{}")
                with open_brain(db_path) as brain:
                    return self._action(brain, data)
            except Exception as exc:
                debug_log(f"second brain page error: {exc}", "memory")
                return self._json({"error": "falhou"}, 400)

        def _action(self, brain, data):
            if self.path == "/api/add":
                memory, outcome = brain.add(
                    data.get("content", ""), data.get("category", "PROFILE"),
                    source="painel", importance=data.get("importance", "normal"))
                return self._json({"outcome": outcome}, 200 if memory else 400)
            if self.path == "/api/edit":
                old = brain.get(int(data["id"]))
                memory = brain.edit(int(data["id"]), content=data.get("content"),
                                    category=data.get("category"),
                                    importance=data.get("importance"))
                if memory and old and old.content != memory.content:
                    forget_in_graph(db_path, [old.content])
                return self._json({"ok": bool(memory)}, 200 if memory else 400)
            if self.path == "/api/confirm":
                memory = brain.confirm(int(data["id"]))
                if memory and memory.replaces_id:
                    old = brain.get(memory.replaces_id)
                    if old:
                        forget_in_graph(db_path, [old.content])
                return self._json({"ok": bool(memory)})
            if self.path == "/api/delete":
                removed = brain.remove(int(data["id"]))
                forget_in_graph(db_path, [m.content for m in removed])
                return self._json({"ok": bool(removed)})
            if self.path == "/api/backup":
                return self._json({"file": brain.backup()})
            return self._json({"error": "not found"}, 404)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def start_in_background(db_path: str) -> bool:
    try:
        server = make_server(db_path)
    except OSError as exc:
        debug_log(f"second brain page not started: {exc}", "memory")
        return False
    threading.Thread(target=server.serve_forever, name="jarvis-second-brain", daemon=True).start()
    print(f"🧠 Second brain: {URL}", flush=True)
    return True
