"""Particle orb: a floating sphere of dots that shows Jarvis's state.

Visual language follows the reference board:
  asleep / idle     -> still dot sphere, bright rim, slow spin
  listening         -> bright equatorial band of dots that pulses with the voice
  thinking          -> dot sphere with three orbiting trails that fade out
  speaking          -> white-hot core, concentric rings and wave bars either side
  dictating         -> green equatorial band, like listening
  dictation_proc.   -> teal trails, like thinking
  warning           -> amber sphere with sparks at the rim
  error             -> red sphere with jagged spikes and jitter
  executing         -> purple sphere with two orbital rings
  done              -> teal sphere inside a ring, with a check mark
  silent            -> dim, small, almost still

The window is frameless and always on top. Drag it anywhere; the position is saved.
"""

from __future__ import annotations

import json
import math
import random
from pathlib import Path
from typing import Dict, Tuple

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QBrush, QColor, QPainter, QPen, QRadialGradient
from PyQt6.QtWidgets import QWidget

_POSITION_FILE = Path.home() / ".config" / "jarvis" / "orb_position.json"

N_DOTS = 520
TRAIL_LEN = 14

# state -> (dot rgb, glow rgb, spin speed rad/s, pulse amplitude, jitter)
STYLES: Dict[str, Tuple[Tuple[int, int, int], Tuple[int, int, int], float, float, float]] = {
    "asleep":              ((70, 130, 255), (40, 90, 220), 0.25, 0.00, 0.0),
    "idle":                ((70, 130, 255), (40, 90, 220), 0.35, 0.02, 0.0),
    "silent":              ((90, 110, 150), (60, 80, 120), 0.08, 0.00, 0.0),
    "listening":           ((90, 170, 255), (60, 140, 255), 0.45, 0.18, 0.0),
    "thinking":            ((80, 170, 255), (60, 140, 255), 1.10, 0.04, 0.0),
    "speaking":            ((150, 205, 255), (255, 235, 200), 0.60, 0.22, 0.0),
    "dictating":           ((80, 230, 150), (50, 200, 120), 0.45, 0.15, 0.0),
    "dictation_processing":((70, 215, 205), (50, 190, 180), 1.10, 0.05, 0.0),
    "warning":             ((255, 190, 90), (255, 150, 40), 0.70, 0.05, 0.0),
    "error":               ((255, 80, 80), (235, 40, 40), 0.40, 0.03, 0.03),
    "executing":           ((170, 130, 255), (130, 90, 255), 0.90, 0.04, 0.0),
    "done":                ((110, 235, 210), (60, 200, 180), 0.30, 0.02, 0.0),
}


def _fibonacci_sphere(n: int):
    points = []
    golden = math.pi * (3 - math.sqrt(5))
    for i in range(n):
        y = 1 - (i / (n - 1)) * 2
        r = math.sqrt(max(0.0, 1 - y * y))
        theta = golden * i
        points.append((math.cos(theta) * r, y, math.sin(theta) * r))
    return points


_SPHERE = _fibonacci_sphere(N_DOTS)
_RNG = random.Random(7)
_SPARKS = [(_RNG.uniform(0, math.tau), _RNG.uniform(1.02, 1.25), _RNG.random()) for _ in range(18)]
_SPIKES = [(_RNG.uniform(0, math.tau), _RNG.uniform(0.25, 0.55)) for _ in range(14)]


class ParticleOrb(QWidget):
    """Animated dot sphere. Call set_state() with a state name."""

    def __init__(self, parent=None, size: int = 160):
        super().__init__(parent)
        self._state = "idle"
        self._t = 0.0
        self._angle = 0.0
        self._drag_offset = None
        self.setFixedSize(size, size)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(33)  # ~30 fps
        self._load_position()

    # --- state and animation clock -------------------------------------

    def set_state(self, state: str) -> None:
        if state in STYLES and state != self._state:
            self._state = state
            self.update()

    @property
    def state(self) -> str:
        return self._state

    def _tick(self) -> None:
        _, _, speed, _, _ = STYLES[self._state]
        self._t += 1 / 30
        self._angle += speed / 30
        self.update()

    # --- drag to move, like a desktop widget ---------------------------

    def mousePressEvent(self, event):  # noqa: N802 (Qt API)
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):  # noqa: N802 (Qt API)
        if self._drag_offset is not None:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event):  # noqa: N802 (Qt API)
        if self._drag_offset is not None:
            self._drag_offset = None
            self._save_position()
            event.accept()

    def _load_position(self) -> None:
        try:
            with open(_POSITION_FILE, "r", encoding="utf-8") as fh:
                pos = json.load(fh)
            self.move(int(pos["x"]), int(pos["y"]))
        except Exception:
            pass  # no saved position yet; the window manager places it

    def _save_position(self) -> None:
        try:
            _POSITION_FILE.parent.mkdir(parents=True, exist_ok=True)
            with open(_POSITION_FILE, "w", encoding="utf-8") as fh:
                json.dump({"x": self.x(), "y": self.y()}, fh)
        except Exception:
            pass

    # --- drawing --------------------------------------------------------

    def paintEvent(self, event):  # noqa: N802 (Qt API)
        dot_rgb, glow_rgb, _, pulse, jitter = STYLES[self._state]
        st = self._state
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        cx, cy = w / 2, h / 2
        base_r = min(w, h) * 0.30
        t = self._t

        beat = math.sin(t * 9.0) * pulse if st in ("listening", "speaking", "dictating") else 0.0
        radius = base_r * (1 + math.sin(t * 2.0) * 0.02 + beat + (0.08 if st == "listening" else 0.0))
        if st == "silent":
            radius = base_r * 0.7

        # Speaking: wave bars on both sides, behind the sphere
        if st == "speaking":
            self._draw_wave_bars(painter, cx, cy, radius, t, glow_rgb)

        # Speaking: concentric rings radiating from the core
        if st == "speaking":
            for k in range(3):
                phase = (t * 0.9 + k / 3) % 1.0
                painter.setPen(QPen(QColor(*glow_rgb, int(200 * (1 - phase))), 1.6))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                r = base_r * (1.05 + phase * 1.0)
                painter.drawEllipse(QPointF(cx, cy), r, r)

        # Halo behind the sphere
        halo = QRadialGradient(QPointF(cx, cy), radius * 1.5)
        halo.setColorAt(0.0, QColor(*glow_rgb, 70))
        halo.setColorAt(1.0, QColor(*glow_rgb, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(halo))
        painter.drawEllipse(QPointF(cx, cy), radius * 1.5, radius * 1.5)

        # Sphere dots, rotated around Y then tilted around X
        ca, sa = math.cos(self._angle), math.sin(self._angle)
        tilt = 0.35
        ct, sb = math.cos(tilt), math.sin(tilt)
        band = st in ("listening", "dictating")
        for (x, y, z) in _SPHERE:
            x1 = x * ca + z * sa
            z1 = -x * sa + z * ca
            y2 = y * ct - z1 * sb
            z2 = y * sb + z1 * ct
            jx = (math.sin(t * 40 + y * 7) * jitter) if jitter else 0.0
            px = cx + (x1 + jx) * radius
            py = cy + y2 * radius
            depth = (z2 + 1) / 2
            rim = (1 - abs(z2)) ** 3  # dots at the edge look brighter and bigger
            size = 0.7 + 1.4 * depth + 1.3 * rim
            alpha = 50 + 170 * depth + 60 * rim
            if band and abs(y) < 0.18:  # equatorial band lights up with the voice
                size *= 1.0 + 1.2 * max(0.0, beat + 0.3)
                alpha = min(255, alpha + 80)
            if st == "silent":
                alpha *= 0.5
            painter.setBrush(QColor(*dot_rgb, int(alpha)))
            painter.drawEllipse(QPointF(px, py), size, size)

        # Thinking / dictation processing / executing: orbiting trails
        if st in ("thinking", "dictation_processing", "executing"):
            self._draw_orbits(painter, cx, cy, radius, glow_rgb, st)

        # Warning: sparks around the rim
        if st == "warning":
            for seed_a, seed_r, seed_p in _SPARKS:
                twinkle = 0.5 + 0.5 * math.sin(t * 5 + seed_p * 20)
                a = seed_a + t * 0.15
                sr = radius * seed_r
                painter.setBrush(QColor(*glow_rgb, int(120 + 135 * twinkle)))
                painter.drawEllipse(QPointF(cx + math.cos(a) * sr, cy + math.sin(a) * sr), 1.6, 1.6)

        # Error: jagged spikes at the rim
        if st == "error":
            painter.setPen(QPen(QColor(*glow_rgb, 200), 1.4))
            for seed_a, seed_len in _SPIKES:
                a = seed_a + math.sin(t * 8 + seed_a) * 0.04
                r0 = radius * 1.02
                r1 = radius * (1.02 + seed_len * (0.6 + 0.4 * math.sin(t * 10 + seed_a * 3)))
                painter.drawLine(QPointF(cx + math.cos(a) * r0, cy + math.sin(a) * r0),
                                 QPointF(cx + math.cos(a) * r1, cy + math.sin(a) * r1))
            painter.setPen(Qt.PenStyle.NoPen)

        # Core glow: white-hot when speaking
        core = QRadialGradient(QPointF(cx, cy), radius * 0.45)
        core.setColorAt(0.0, QColor(255, 250, 240, 230 if st == "speaking" else 120))
        core.setColorAt(1.0, QColor(*glow_rgb, 0))
        painter.setBrush(QBrush(core))
        painter.drawEllipse(QPointF(cx, cy), radius * 0.45, radius * 0.45)

        # Done: ring around the sphere, with a check mark
        if st == "done":
            painter.setPen(QPen(QColor(*dot_rgb, 200), 1.6))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(cx, cy), radius * 1.12, radius * 1.12)
            painter.setPen(QPen(QColor(*dot_rgb), 3.6, Qt.PenStyle.SolidLine,
                                Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.drawLine(QPointF(cx - radius * 0.35, cy), QPointF(cx - radius * 0.08, cy + radius * 0.27))
            painter.drawLine(QPointF(cx - radius * 0.08, cy + radius * 0.27), QPointF(cx + radius * 0.38, cy - radius * 0.22))

        painter.end()

    def _draw_wave_bars(self, painter, cx, cy, radius, t, glow_rgb):
        painter.setPen(Qt.PenStyle.NoPen)
        for side in (-1, 1):
            for i in range(7):
                x = cx + side * (radius * 1.12 + i * 4.5)
                amp = (0.35 + 0.65 * abs(math.sin(t * 9 + i * 0.9 + (0 if side < 0 else 1.7)))) * radius * 0.42
                painter.setBrush(QColor(*glow_rgb, int(150 - i * 14)))
                painter.drawRoundedRect(QRectF(x - 1.2, cy - amp, 2.4, 2 * amp), 1.2, 1.2)

    def _draw_orbits(self, painter, cx, cy, radius, glow_rgb, st):
        rings = 2 if st != "thinking" else 3
        for ring in range(rings):
            tilt_r = 0.42 + ring * 0.12
            rot = ring * 1.05
            speed = 1.2 - ring * 0.35
            for k in range(48):  # faint full path
                a = k / 48 * math.tau
                ox = math.cos(a) * radius * 1.38
                oy = math.sin(a) * radius * tilt_r * 1.2
                rx = ox * math.cos(rot) - oy * math.sin(rot)
                ry = ox * math.sin(rot) + oy * math.cos(rot)
                painter.setBrush(QColor(*glow_rgb, 45))
                painter.drawEllipse(QPointF(cx + rx, cy + ry), 1.0, 1.0)
            for trail in range(TRAIL_LEN):  # bright head with fading tail
                a = self._angle * speed - trail * 0.09 + ring * 2.1
                ox = math.cos(a) * radius * 1.38
                oy = math.sin(a) * radius * tilt_r * 1.2
                rx = ox * math.cos(rot) - oy * math.sin(rot)
                ry = ox * math.sin(rot) + oy * math.cos(rot)
                fade = 1 - trail / TRAIL_LEN
                painter.setBrush(QColor(*glow_rgb, int(230 * fade)))
                s = 1.2 + 1.4 * fade
                painter.drawEllipse(QPointF(cx + rx, cy + ry), s, s)


# --- Standalone runner: shows the orb and follows the daemon's shared state ---

# Daemon JarvisState value -> orb style
_DAEMON_TO_ORB = {
    "asleep": "asleep",
    "idle": "idle",
    "listening": "listening",
    "thinking": "thinking",
    "speaking": "speaking",
    "dictating": "dictating",
    "dictation_processing": "dictation_processing",
}


def main() -> None:
    import sys
    import time

    from PyQt6.QtWidgets import QApplication

    from desktop_app.face_widget import get_jarvis_state
    from jarvis.orb_status import read_orb_task

    app = QApplication(sys.argv)
    orb = ParticleOrb(size=120)
    idle_hide_sec = 20.0  # hidden until Jarvis wakes; hides again after this idle time
    last_active = [0.0]
    manager = get_jarvis_state()

    def _poll() -> None:
        try:
            daemon_state = manager.state.value
        except Exception:
            return
        task = read_orb_task()  # executing / done / error, set by tool runs
        effective = task or _DAEMON_TO_ORB.get(daemon_state, "idle")
        orb.set_state(effective)
        now = time.monotonic()
        if effective not in ("asleep", "idle", "silent"):
            last_active[0] = now
        if effective not in ("asleep", "silent") and not orb.isVisible():
            orb.show()
        elif orb.isVisible() and now - last_active[0] > idle_hide_sec:
            orb.hide()

    poller = QTimer()
    poller.timeout.connect(_poll)
    poller.start(150)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
