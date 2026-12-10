"""Control Spotify and the Mac volume with AppleScript.

Spotify's AppleScript can play, pause, skip and play a known playlist URI, but
it cannot search. Moods map to public Spotify editorial playlists; anything
else opens a search in the Spotify app for the user to pick.
"""

from __future__ import annotations

import subprocess
import urllib.parse

from ...debug import debug_log
from ..base import Tool, ToolContext
from ..types import ToolExecutionResult

# Public Spotify playlists (titles checked on open.spotify.com).
MOOD_PLAYLISTS = {
    "focus": ("spotify:playlist:37i9dQZF1DWZeKCadgRdKQ", "Deep Focus"),
    "study": ("spotify:playlist:37i9dQZF1DX8NTLI2TtZa6", "Intense Studying"),
    "lofi": ("spotify:playlist:37i9dQZF1DWWQRwui0ExPn", "lofi beats"),
    "happy": ("spotify:playlist:37i9dQZF1DX3rxVfibe1L0", "Mood Booster"),
    "workout": ("spotify:playlist:37i9dQZF1DX76Wlfdnj7AP", "Beast Mode"),
}

ACTIONS = ["play", "pause", "next", "previous", "now_playing", "play_mood", "search",
           "volume_up", "volume_down", "set_volume"]
_STEP = 15


def _osa(script: str, timeout: int = 20) -> str:
    proc = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or "").strip()[:200])
    return (proc.stdout or "").strip()


def _spotify(command: str) -> str:
    return _osa(f'tell application "Spotify" to {command}')


def _now_playing() -> str:
    state = _spotify("player state as string")
    if state != "playing":
        return f"Spotify: {state}."
    track = _spotify('(name of current track) & " — " & (artist of current track)')
    return f"Tocando agora: {track}."


def _system_volume() -> int:
    return int(_osa("output volume of (get volume settings)") or 0)


class ControlMusicTool(Tool):
    @property
    def name(self) -> str:
        return "controlMusic"

    @property
    def description(self) -> str:
        return (
            "Control music on Spotify and the Mac volume: play, pause, next, previous, now_playing, "
            "volume_up, volume_down, set_volume (value 0-100), play_mood (mood: focus, study, lofi, "
            "happy, workout) for requests like play something to focus, and search (query) to open "
            "a song, artist or album search in Spotify."
        )

    @property
    def inputSchema(self):
        return {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ACTIONS},
                "mood": {"type": "string", "enum": list(MOOD_PLAYLISTS)},
                "query": {"type": "string", "description": "Song, artist or album for action=search."},
                "value": {"type": "integer", "description": "Volume 0-100 for set_volume."},
            },
            "required": ["action"],
        }

    def run(self, args, context: ToolContext) -> ToolExecutionResult:
        args = args or {}
        action = (args.get("action") or "").strip()
        try:
            if action == "play":
                _spotify("play")
                return ToolExecutionResult(success=True, reply_text=_now_playing())
            if action == "pause":
                _spotify("pause")
                return ToolExecutionResult(success=True, reply_text="Música pausada.")
            if action in ("next", "previous"):
                _spotify("next track" if action == "next" else "previous track")
                return ToolExecutionResult(success=True, reply_text=_now_playing())
            if action == "now_playing":
                return ToolExecutionResult(success=True, reply_text=_now_playing())
            if action == "play_mood":
                mood = args.get("mood") or "focus"
                uri, title = MOOD_PLAYLISTS.get(mood, MOOD_PLAYLISTS["focus"])
                _spotify(f'play track "{uri}"')
                return ToolExecutionResult(success=True, reply_text=f"Tocando a playlist {title} no Spotify.")
            if action == "search":
                query = (args.get("query") or "").strip()
                if not query:
                    return ToolExecutionResult(success=False, reply_text="Preciso saber o que procurar.",
                                               error_message="missing query")
                _osa(f'open location "spotify:search:{urllib.parse.quote(query)}"')
                return ToolExecutionResult(
                    success=True,
                    reply_text=f"Abri a busca por \"{query}\" no Spotify. O Spotify não deixa eu escolher a faixa sozinho.",
                )
            if action in ("volume_up", "volume_down", "set_volume"):
                if action == "set_volume":
                    target = int(args.get("value") if args.get("value") is not None else 50)
                else:
                    target = _system_volume() + (_STEP if action == "volume_up" else -_STEP)
                target = max(0, min(100, target))
                _osa(f"set volume output volume {target}")
                return ToolExecutionResult(success=True, reply_text=f"Volume em {target} por cento.")
        except subprocess.TimeoutExpired:
            return ToolExecutionResult(success=False, reply_text="O Spotify não respondeu a tempo.",
                                       error_message="timeout")
        except (RuntimeError, ValueError) as e:
            debug_log(f"music control failed: {e}", "tools")
            text = str(e)
            spoken = ("Falta permissão para o Jarvis controlar o Spotify."
                      if "-1743" in text else "Não consegui controlar o Spotify. Ele está instalado e aberto?")
            return ToolExecutionResult(success=False, reply_text=spoken, error_message=text)
        return ToolExecutionResult(success=False, reply_text="Não entendi o que fazer com a música.",
                                   error_message=f"unknown action {action!r}")
