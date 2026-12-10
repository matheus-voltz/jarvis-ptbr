"""Double-clap trigger: two sharp claps within a short window wake Jarvis.

Runs its own microphone stream next to the voice listener. Detection uses an
impulse test (a clap is a short, loud transient after a quiet stretch) and a
refractory period so one clap cannot fire twice.
"""

from __future__ import annotations

import os
import threading
import time
from typing import Callable, Optional

import numpy as np

SAMPLE_RATE = 16000
BLOCK_SIZE = 256  # 16 ms per block

PEAK_THRESHOLD = 0.35  # linear amplitude (0..1) a clap must reach
IMPULSE_RATIO = 4.0  # clap peak must be this many times the recent background RMS
MIN_GAP_SEC = 0.15  # two claps closer than this are one sound
MAX_GAP_SEC = 0.9  # two claps further apart than this are not a pair
REFRACTORY_SEC = 2.0  # quiet period after a trigger


class ClapDetector:
    """Pure detection logic, separated from audio I/O so it can be tested."""

    def __init__(self, peak_threshold: float = PEAK_THRESHOLD,
                 impulse_ratio: float = IMPULSE_RATIO,
                 min_gap: float = MIN_GAP_SEC, max_gap: float = MAX_GAP_SEC,
                 refractory: float = REFRACTORY_SEC) -> None:
        self.peak_threshold = peak_threshold
        self.impulse_ratio = impulse_ratio
        self.min_gap = min_gap
        self.max_gap = max_gap
        self.refractory = refractory
        self._background_rms = 0.01
        self._last_clap: Optional[float] = None
        self._last_trigger = -1e9

    def process(self, block: np.ndarray, now: float) -> bool:
        """Feed one block of mono float samples. Returns True when a clap pair is found."""
        if block.size == 0:
            return False
        peak = float(np.max(np.abs(block)))
        rms = float(np.sqrt(np.mean(block * block))) + 1e-6

        is_clap = (
            peak >= self.peak_threshold
            and peak >= self.impulse_ratio * max(self._background_rms, 1e-4)
        )
        # Track background slowly, but never let a clap raise it.
        if not is_clap:
            self._background_rms = 0.95 * self._background_rms + 0.05 * rms

        if not is_clap:
            return False
        if now - self._last_trigger < self.refractory:
            return False

        triggered = False
        if self._last_clap is not None:
            gap = now - self._last_clap
            if self.min_gap <= gap <= self.max_gap:
                triggered = True
                self._last_trigger = now
                self._last_clap = None
        if not triggered:
            # Ignore a second hit inside min_gap: it is the same clap bouncing.
            if self._last_clap is None or now - self._last_clap > self.min_gap:
                self._last_clap = now
        return triggered


class ClapTrigger(threading.Thread):
    """Listens to the default microphone and calls ``on_clap`` for each double clap."""

    def __init__(self, on_clap: Callable[[], None], detector: Optional[ClapDetector] = None) -> None:
        super().__init__(name="clap-trigger", daemon=True)
        self._on_clap = on_clap
        self._detector = detector or ClapDetector()
        self._stop_event = threading.Event()

    def stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:
        try:
            import sounddevice as sd
        except Exception as exc:  # PortAudio missing or sounddevice not importable
            print(f"👏 Clap trigger disabled: {exc}", flush=True)
            return

        def _callback(indata, frames, time_info, status):  # noqa: ARG001
            block = indata[:, 0] if indata.ndim > 1 else indata
            if self._detector.process(np.asarray(block, dtype=np.float32), time.monotonic()):
                threading.Thread(target=self._on_clap, daemon=True).start()

        try:
            with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, blocksize=BLOCK_SIZE,
                                dtype="float32", callback=_callback):
                print("👏 Clap trigger listening (two claps to wake Jarvis)", flush=True)
                while not self._stop_event.wait(0.5):
                    pass
        except Exception as exc:
            print(f"👏 Clap trigger could not open the microphone: {exc}", flush=True)


def clap_trigger_enabled() -> bool:
    return os.environ.get("JARVIS_CLAP_TRIGGER", "0") == "1"
