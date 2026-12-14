"""Search the user's Obsidian vault by meaning.

The vault is indexed ahead of time by ``scripts/index_vault.py``: each note is
split into heading-sized chunks, embedded with the local ``nomic-embed-text``
model, and stored as JSON. This tool embeds the question and returns the closest
chunks, so Jarvis can answer from the notes without opening every file.

The vault is only ever read. Re-running the index is incremental: notes whose
modification time did not change keep their stored embeddings.
"""

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import numpy as np
except Exception:  # broken native binary must not take the daemon down
    np = None
import requests

from ...debug import debug_log
from ..base import Tool, ToolContext
from ..types import ToolExecutionResult

def _configured_vault() -> Path:
    """JARVIS_VAULT_PATH from the environment or ~/.config/jarvis/.env."""
    value = os.environ.get("JARVIS_VAULT_PATH", "").strip()
    if not value:
        env_file = Path.home() / ".config" / "jarvis" / ".env"
        try:
            for line in env_file.read_text(encoding="utf-8").splitlines():
                if line.strip().startswith("JARVIS_VAULT_PATH="):
                    value = line.split("=", 1)[1].strip().strip('"').strip("'")
        except OSError:
            pass
    return Path(value).expanduser() if value else Path.home() / "Documents" / "Obsidian"


VAULT_PATH = _configured_vault()
INDEX_PATH = Path.home() / ".local/share/jarvis/vault_index.json"
OLLAMA_URL = os.environ.get("JARVIS_OLLAMA_URL", "http://127.0.0.1:11434")
EMBED_MODEL = "nomic-embed-text"

# nomic-embed-text expects a task prefix on both sides of the retrieval.
_DOCUMENT_PREFIX = "search_document: "
_QUERY_PREFIX = "search_query: "

CHUNK_CHARS = 1200
TOP_K = 4
_SKIP_PREFIX = "."  # .obsidian, .trash and other hidden folders


def _embed(text: str, prefix: str) -> Optional[List[float]]:
    try:
        resp = requests.post(
            f"{OLLAMA_URL}/api/embeddings",
            json={"model": EMBED_MODEL, "prompt": prefix + text},
            timeout=30,
        )
        resp.raise_for_status()
        vec = resp.json().get("embedding")
        return [float(x) for x in vec] if isinstance(vec, list) else None
    except Exception as exc:
        debug_log(f"vault embed failed: {exc}", "vault")
        return None


def _iter_notes(vault: Path) -> List[Path]:
    notes = []
    for path in vault.rglob("*.md"):
        parts = path.relative_to(vault).parts
        if any(part.startswith(_SKIP_PREFIX) for part in parts[:-1]):
            continue
        notes.append(path)
    return sorted(notes)


def _chunk_note(path: Path, vault: Path) -> List[Dict[str, str]]:
    """Split a note into chunks, starting a new one at each heading or when full."""
    rel = path.relative_to(vault).as_posix()
    title = path.stem
    chunks: List[Dict[str, str]] = []
    heading = title
    buf: List[str] = []

    def flush() -> None:
        body = "\n".join(buf).strip()
        if body:
            chunks.append({"path": rel, "heading": heading, "text": body})
        buf.clear()

    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if line.startswith("#"):
            flush()
            heading = line.lstrip("#").strip() or title
        buf.append(line)
        if sum(len(part) for part in buf) > CHUNK_CHARS:
            flush()
    flush()
    return chunks


def _load_index(index_path: Path) -> Dict[str, Any]:
    if not index_path.exists():
        return {}
    try:
        return json.loads(index_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def build_index(vault: Path = VAULT_PATH, index_path: Path = INDEX_PATH) -> Dict[str, int]:
    """Embed every note in ``vault`` that changed since the last run."""
    previous = _load_index(index_path).get("files", {})
    files: Dict[str, Any] = {}
    stats = {"notes": 0, "reused": 0, "embedded": 0, "failed": 0}

    for note in _iter_notes(vault):
        rel = note.relative_to(vault).as_posix()
        stats["notes"] += 1
        try:
            mtime = note.stat().st_mtime
        except OSError:
            stats["failed"] += 1
            continue

        cached = previous.get(rel)
        if cached and cached.get("mtime") == mtime:
            files[rel] = cached
            stats["reused"] += 1
            continue

        entries = []
        complete = True
        for chunk in _chunk_note(note, vault):
            vec = _embed(f"{chunk['heading']}\n{chunk['text']}", _DOCUMENT_PREFIX)
            if vec is None:
                complete = False
                stats["failed"] += 1
                continue
            entries.append({**chunk, "vec": vec})
            stats["embedded"] += 1
        # A note with a failed embedding keeps no mtime, so the next run retries it.
        files[rel] = {"mtime": mtime if complete else None, "chunks": entries}

    index_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = index_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"model": EMBED_MODEL, "files": files}, ensure_ascii=False), encoding="utf-8")
    tmp.replace(index_path)
    return stats


_cache: Dict[str, Any] = {"mtime": None, "chunks": []}


def _chunks_from_index(index_path: Path) -> List[Dict[str, Any]]:
    if not index_path.exists():
        return []
    mtime = index_path.stat().st_mtime
    if _cache["mtime"] != mtime:
        data = _load_index(index_path)
        chunks = [c for f in data.get("files", {}).values() for c in f.get("chunks", [])]
        _cache["mtime"] = mtime
        _cache["chunks"] = chunks
    return _cache["chunks"]


def search_vault(query: str, index_path: Path = INDEX_PATH, top_k: int = TOP_K) -> Optional[List[Tuple[float, Dict[str, Any]]]]:
    """Return the ``top_k`` chunks closest to ``query``, or None if no index exists."""
    if np is None:
        debug_log("vault search unavailable: numpy failed to import", "vault")
        return []
    if not index_path.exists():
        return None
    chunks = _chunks_from_index(index_path)
    if not chunks:
        return []
    query_vec = _embed(query, _QUERY_PREFIX)
    if query_vec is None:
        return []

    matrix = np.array([c["vec"] for c in chunks], dtype=np.float32)
    matrix /= np.linalg.norm(matrix, axis=1, keepdims=True) + 1e-9
    q = np.array(query_vec, dtype=np.float32)
    q /= np.linalg.norm(q) + 1e-9
    scores = matrix @ q
    best = np.argsort(-scores)[:top_k]
    return [(float(scores[i]), chunks[i]) for i in best]


class VaultSearchTool(Tool):
    """Look up passages in the user's own notes (Obsidian vault)."""

    @property
    def name(self) -> str:
        return "searchVault"

    @property
    def description(self) -> str:
        return (
            "Search the user's personal Obsidian notes (their Obsidian vault: study notes on "
            "tech, AWS, Laravel, databases, glossary terms) by meaning. Use when the user asks "
            "about something they wrote down or studied, or mentions their notes or 'cérebro'."
        )

    @property
    def inputSchema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "What to look for in the notes"},
            },
            "required": ["query"],
        }

    def run(self, args: Optional[Dict[str, Any]], context: ToolContext) -> ToolExecutionResult:
        query = str((args or {}).get("query", "")).strip()
        if not query:
            return ToolExecutionResult(success=False, reply_text="Tell me what to look for in your notes.")

        context.user_print("📚 Searching your notes...")
        results = search_vault(query)
        if results is None:
            return ToolExecutionResult(
                success=False,
                reply_text="The notes index does not exist yet. Run scripts/index_vault.py first.",
            )
        if not results:
            return ToolExecutionResult(success=True, reply_text="Nothing about that in the notes.")

        passages = "\n\n".join(
            f"[{c['path']} › {c['heading']}]\n{c['text']}" for _score, c in results
        )
        return ToolExecutionResult(success=True, reply_text=passages)
