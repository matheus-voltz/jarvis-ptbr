"""Shared native-audio safety for unit tests and eval qualification."""

import importlib
import os
import sys

import pytest


_audio_attempts: set[str] = set()


def _reject_audio_operation(operation):
    def blocked(*args, **kwargs):
        context = os.environ.get("PYTEST_CURRENT_TEST", "test collection or shutdown")
        _audio_attempts.add(f"{operation} ({context})")
        raise AssertionError(f"🔇 Physical audio access is forbidden in tests: {operation}. Use an owned fake.")
    return blocked


def _install_fake_sounddevice_if_unavailable():
    """Headless CI may lack PortAudio, leaving product modules with sd=None.

    Tests exercise capture logic through owned fakes patched onto the
    sounddevice module, so provide an inert stand-in when the real backend
    cannot load. Physical operations on it are blocked below like the real
    ones. Subprocess tests for missing PortAudio run fresh interpreters and
    are unaffected.
    """
    try:
        importlib.import_module("sounddevice")
        return
    except Exception:
        pass
    import types

    fake = types.ModuleType("sounddevice")

    class PortAudioError(Exception):
        pass

    class CallbackStop(Exception):
        pass

    class CallbackAbort(Exception):
        pass

    def _unavailable(*args, **kwargs):
        raise PortAudioError("PortAudio library not found (fake backend)")

    for name in ("play", "rec", "playrec", "InputStream", "OutputStream",
                 "RawInputStream", "RawOutputStream", "Stream", "RawStream",
                 "check_input_settings", "check_output_settings"):
        setattr(fake, name, _unavailable)
    fake.query_devices = lambda *args, **kwargs: []
    fake.query_hostapis = lambda *args, **kwargs: []
    fake.default = types.SimpleNamespace(device=(None, None), samplerate=None,
                                         channels=None, dtype=None, latency=None)
    fake.PortAudioError = PortAudioError
    fake.CallbackStop = CallbackStop
    fake.CallbackAbort = CallbackAbort
    sys.modules["sounddevice"] = fake


def pytest_sessionstart(session):
    """Keep native audio entry points blocked for the test process lifetime."""
    _audio_attempts.clear()
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    _install_fake_sounddevice_if_unavailable()
    operations = {
        "sounddevice": ("play", "rec", "playrec", "InputStream", "OutputStream",
                        "RawInputStream", "RawOutputStream", "Stream", "RawStream"),
        "winsound": ("PlaySound", "Beep", "MessageBeep"),
        "pygame": ("init", "mixer.init", "mixer.music.play"),
    }
    for backend, names in operations.items():
        try:
            module = importlib.import_module(backend)
        except Exception:
          # A backend that cannot load (e.g. PortAudio without an audio
          # server on headless Linux CI) has nothing to block.
            continue
        for name in names:
            target = module
            parts = name.split(".")
            for part in parts[:-1]:
                target = getattr(target, part, None) if target else None
            if target and hasattr(target, parts[-1]):
                setattr(target, parts[-1], _reject_audio_operation(f"{backend}.{name}"))


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_sessionfinish(session, exitstatus):
    """Caught audio errors in all shutdown hooks still make qualification fail."""
    yield
    if not _audio_attempts:
        return
    message = "🔇 Physical audio access rejected during tests:\n" + "\n".join(
        f"  🔇 {attempt}" for attempt in sorted(_audio_attempts)
    )
    reporter = session.config.pluginmanager.get_plugin("terminalreporter")
    if reporter is not None:
        reporter.write_line(message)
    else:
        sys.stderr.write(message + "\n")
    if os.environ.get("GITHUB_ACTIONS") == "true":
        for attempt in sorted(_audio_attempts):
            print(f"::error title=Physical audio access rejected::{attempt}")
    if session.exitstatus == pytest.ExitCode.OK:
        session.exitstatus = pytest.ExitCode.TESTS_FAILED


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    """Surface failures as GitHub Actions annotations (readable without logs)."""
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return

    def esc(text):
        return str(text).replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")

    for kind in ("failed", "error"):
        for report in terminalreporter.stats.get(kind, []):
            detail = ""
            if getattr(report, "longrepr", None) is not None:
                detail = str(report.longrepr)[-1200:]
            print(f"::error title={esc(report.nodeid)}::{esc(detail)}")


