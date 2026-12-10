"""Create notes in the user's Obsidian vault.

Jarvis only ever creates new Markdown files, inside the ``Jarvis/`` folder of
the vault (the same vault ``searchVault`` reads). Existing notes are never
edited or overwritten: a name clash gets a numeric suffix. Notes are plain
files, so the Obsidian app does not need to be open.
"""

from __future__ import annotations

import datetime as _dt
import re
from pathlib import Path

from ...debug import debug_log
from ..base import Tool, ToolContext
from ..types import ToolExecutionResult
from .vault_search import VAULT_PATH

NOTES_FOLDER = "Jarvis"
_MAX_CHARS = 20000


def _safe_title(title: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|#^\[\]\n\r\t]+', " ", title or "").strip(" .")
    return re.sub(r"\s+", " ", cleaned)[:80] or "Nota do Jarvis"


def create_note(title: str, content: str, vault: Path = VAULT_PATH, now: _dt.datetime | None = None) -> Path:
    """Write a new note and return its path. Never overwrites."""
    if not vault.is_dir():
        raise FileNotFoundError(str(vault))
    folder = vault / NOTES_FOLDER
    folder.mkdir(exist_ok=True)
    base = _safe_title(title)
    path = folder / f"{base}.md"
    n = 2
    while path.exists():
        path = folder / f"{base} {n}.md"
        n += 1
    now = now or _dt.datetime.now()
    text = (content or "").strip()[:_MAX_CHARS]
    body = (
        "---\n"
        f"created: {now.strftime('%Y-%m-%dT%H:%M')}\n"
        "source: jarvis\n"
        "---\n\n"
        + ("" if text.startswith("# ") else f"# {base}\n\n")
        + f"{text}\n"
    )
    with open(path, "x", encoding="utf-8") as fh:  # "x": fail rather than overwrite
        fh.write(body)
    return path


class CreateObsidianNoteTool(Tool):
    @property
    def name(self) -> str:
        return "createObsidianNote"

    @property
    def description(self) -> str:
        return (
            "Create a new note in the user's Obsidian vault (folder Jarvis). Use when the user asks "
            "to write down, note, anota, save an idea or a list in Obsidian or in his notes. "
            "title is short; content is the note body in Markdown, written from what the user said "
            "(organize it, but do not invent facts). Never edits existing notes."
        )

    @property
    def inputSchema(self):
        return {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Short note title."},
                "content": {"type": "string", "description": "Note body in Markdown."},
            },
            "required": ["title", "content"],
        }

    def run(self, args, context: ToolContext) -> ToolExecutionResult:
        args = args or {}
        title = (args.get("title") or "").strip()
        content = (args.get("content") or "").strip()
        if not content:
            return ToolExecutionResult(success=False, reply_text="Preciso saber o que anotar.",
                                       error_message="missing content")
        try:
            path = create_note(title, content)
        except FileNotFoundError:
            return ToolExecutionResult(
                success=False,
                reply_text="Não consegui criar a nota: não achei a pasta do Obsidian no Mac.",
                error_message=f"vault missing: {VAULT_PATH}",
            )
        except OSError as e:
            debug_log(f"obsidian note failed: {e}", "tools")
            return ToolExecutionResult(success=False, reply_text="Não consegui gravar a nota no Obsidian.",
                                       error_message=str(e))
        return ToolExecutionResult(
            success=True,
            reply_text=f"Nota criada no Obsidian: {NOTES_FOLDER}/{path.name}.",
        )
