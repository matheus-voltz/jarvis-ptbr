"""Desktop window for the Jarvis orb: frameless, transparent, always on top, draggable.

Starts the nexus bridge in a background thread and shows its page in a native
window (pywebview uses WebKit on macOS, so no browser is needed).

Run:
  cd ~/Jarvis && PYTHONPATH=src .venv/bin/python -m desktop_app.orb_window

Dragging: hold the mouse on the orb and move it (easy_drag). The window
position is saved to ~/.config/jarvis/orb_window.json and restored on start.

Full screen: double-click the orb or press F to toggle full screen; Esc leaves it.
The choice is saved and restored on start. JARVIS_ORB_FULLSCREEN=1 forces it on.

Visibility: the window starts hidden and appears when Jarvis is active (listening,
thinking, speaking, or running a task). It hides again after IDLE_HIDE_SEC seconds
without activity.
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

import webview

from desktop_app import nexus_bridge

WINDOW_FILE = Path.home() / ".config" / "jarvis" / "orb_window.json"
SIZE = 300
IDLE_HIDE_SEC = 20.0
POLL_SEC = 0.2
# Page shown in the window. "quantum" = Quantum Core orb with HUD (default);
# JARVIS_ORB_PAGE=nexus brings back the original compact particle orb.
PAGES = {
    "quantum": ("quantum.html", 760, 540),
    "nexus": ("index.html", 360, 420),
}
_PAGE, WIDTH, HEIGHT = PAGES.get(os.environ.get("JARVIS_ORB_PAGE", "quantum"), PAGES["quantum"])
URL = f"http://127.0.0.1:{nexus_bridge.PORT}/{_PAGE}"


def _load_position():
    try:
        data = json.loads(WINDOW_FILE.read_text(encoding="utf-8"))
        return int(data["x"]), int(data["y"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _load_fullscreen() -> bool:
    if os.environ.get("JARVIS_ORB_FULLSCREEN") == "1":
        return True
    try:
        return bool(json.loads(WINDOW_FILE.read_text(encoding="utf-8")).get("fullscreen"))
    except (OSError, ValueError, AttributeError):
        return False


_fullscreen = False


def _save_position(window) -> None:
    try:
        WINDOW_FILE.parent.mkdir(parents=True, exist_ok=True)
        data = {"fullscreen": _fullscreen}
        if _fullscreen:
            # Keep the windowed spot; full-screen coordinates are not useful.
            old = _load_position()
            if old:
                data.update(x=old[0], y=old[1])
        else:
            data.update(x=window.x, y=window.y)
        WINDOW_FILE.write_text(json.dumps(data), encoding="utf-8")
    except (OSError, AttributeError):
        pass


class _Api:
    """Called from the page: double-click / F toggles full screen, Esc leaves it."""

    def __init__(self) -> None:
        self.window = None
        self._windowed = None  # (x, y) to return to

    def _native(self):
        from webview.platforms.cocoa import BrowserView

        inst = BrowserView.instances.get(self.window.uid)
        return inst.window if inst is not None else None

    def _on_main(self, fn) -> None:
        """Run fn on the Cocoa main thread and wait for it."""
        from PyObjCTools import AppHelper

        done = threading.Event()

        def run():
            try:
                fn()
            finally:
                done.set()

        AppHelper.callAfter(run)
        done.wait(2.0)

    def enter(self) -> None:
        """Cover the whole screen the window is on (frameless windows cannot use
        macOS native full screen, so the window frame is set to the screen's).
        Works in native coordinates, so it is right with several displays."""
        nw = self._native()
        if nw is None:
            return

        def go():
            screen = nw.screen()
            if screen is None:
                return
            if self._windowed is None:
                self._windowed = nw.frame()
            nw.setFrame_display_(screen.frame(), True)

        self._on_main(go)
        self.set_window_drag(False)
        self._tell_page(True)

    def leave(self) -> None:
        nw = self._native()
        frame = self._windowed
        self._windowed = None

        def go():
            if nw is None:
                return
            if frame is not None:
                nw.setFrame_display_(frame, True)
            else:
                f = nw.frame()
                f.size.width, f.size.height = WIDTH, HEIGHT
                nw.setFrame_display_(f, True)

        self._on_main(go)
        self._tell_page(False)

    def set_window_drag(self, enabled: bool) -> None:
        """Page asks to turn window dragging off while the mouse is over the orb,
        so a drag there rotates the orb instead of moving the window."""
        try:
            from webview.platforms.cocoa import BrowserView

            inst = BrowserView.instances.get(self.window.uid)
            if inst is not None:
                inst.easy_drag = bool(enabled) and not _fullscreen
        except Exception:
            pass

    def _tell_page(self, full: bool) -> None:
        try:
            self.window.evaluate_js(f"window.__jarvisSetFull && window.__jarvisSetFull({'true' if full else 'false'})")
        except Exception:
            pass

    def toggle_fullscreen(self) -> bool:
        global _fullscreen
        if self.window is None:
            return _fullscreen
        if _fullscreen:
            self.leave()
        else:
            self.enter()
        _fullscreen = not _fullscreen
        if not _fullscreen:
            self.set_window_drag(True)
        _save_position(self.window)
        return _fullscreen

    def exit_fullscreen(self) -> bool:
        if _fullscreen:
            return self.toggle_fullscreen()
        return False


_KEYS_JS = """
(function () {
  if (window.__jarvisFullscreenKeys) return;
  window.__jarvisFullscreenKeys = true;
  function api() { return window.pywebview && window.pywebview.api; }
  document.addEventListener('dblclick', function () { if (api()) api().toggle_fullscreen(); });
  document.addEventListener('keydown', function (e) {
    if (!api()) return;
    if (e.key === 'f' || e.key === 'F') api().toggle_fullscreen();
    else if (e.key === 'Escape') api().exit_fullscreen();
  });
})();
"""


def _start_bridge() -> None:
    server = nexus_bridge.Server(("127.0.0.1", nexus_bridge.PORT), nexus_bridge.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()


_placed = False
_place_lock = threading.Lock()


def _place_once(window) -> None:
    """Move to the saved spot after the window is on screen. Passing x/y to
    create_window crashes pywebview (windowDidMove_ before the window has a screen).
    Also done before full screen, so it fills the display the orb was on."""
    global _placed
    with _place_lock:
        if _placed:
            return
        _placed = True
        pos = _load_position()
        if pos:
            try:
                time.sleep(0.2)
                window.move(*pos)
                time.sleep(0.2)
            except Exception:
                pass


def _watch_activity(window) -> None:
    """Show the orb while Jarvis is active; hide it after a quiet period."""
    last_active = 0.0
    shown = False
    if os.environ.get("JARVIS_ORB_SHOW") == "1" or _fullscreen:
        # Keep the orb on screen even while Jarvis is idle.
        window.show()
        _place_once(window)
        return
    while True:
        try:
            state = nexus_bridge.current_state()["orb"]
        except Exception:
            state = "idle"
        now = time.monotonic()
        if state not in ("idle",):
            last_active = now
            if not shown:
                window.show()
                _place_once(window)
                shown = True
        elif shown and not _fullscreen and now - last_active > IDLE_HIDE_SEC:
            window.hide()
            shown = False
        time.sleep(POLL_SEC)


def main() -> None:
    if not nexus_bridge.PAGE_DIR.is_dir():
        raise SystemExit(f"Página não encontrada: {nexus_bridge.PAGE_DIR}")
    _start_bridge()

    global _fullscreen
    _fullscreen = _load_fullscreen()
    api = _Api()
    window = webview.create_window(
        "Jarvis",
        URL,
        width=WIDTH,
        height=HEIGHT,
        frameless=True,
        transparent=True,
        on_top=True,
        easy_drag=True,
        background_color="#000000",
        # Always start hidden: a visible window is moved before it has a screen,
        # which crashes pywebview's windowDidMove_. _watch_activity shows it.
        hidden=True,
        js_api=api,
    )
    api.window = window
    def _on_loaded() -> None:
        window.evaluate_js(_KEYS_JS)
        if _fullscreen and api._windowed is None:
            window.show()
            _place_once(window)
            api.enter()

    window.events.loaded += _on_loaded
    window.events.closed += lambda: _save_position(window)
    # Save while dragging too (debounced), so a restart via pkill keeps the new spot.
    save_timer: list[threading.Timer] = []

    def _on_moved(*_args) -> None:
        for t in save_timer:
            t.cancel()
        save_timer[:] = [threading.Timer(0.5, _save_position, args=(window,))]
        save_timer[0].daemon = True
        save_timer[0].start()

    window.events.moved += _on_moved
    threading.Thread(target=_watch_activity, args=(window,), daemon=True).start()
    webview.start(debug=False)


if __name__ == "__main__":
    main()
