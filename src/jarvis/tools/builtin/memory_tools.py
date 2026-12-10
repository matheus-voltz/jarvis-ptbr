"""Save, look up, correct and delete long-term memory on request.

Memory also grows in the background after each conversation. These tools cover
the explicit cases ("guarda que eu moro em São Paulo", "o que você sabe sobre
mim?", "esquece isso"), and the reply only confirms after the write succeeded.

The second brain (``jarvis.second_brain``) holds categorised facts. How Jarvis
must behave ("directives") is also written to the memory graph, whose profile is
injected into every reply.
"""

import re
import time
import webbrowser
from contextlib import closing
from typing import Any, Dict, List, Optional

from ...debug import debug_log
from ...orb_memory import note as orb_note
from ...memory.graph import GraphMemoryStore, normalise_fact
from ...second_brain.store import CATEGORIES, forget_in_graph, open_brain
from ...second_brain.web import URL as BRAIN_URL
from ..base import Tool, ToolContext
from ..types import ToolExecutionResult
from .whatsapp import _is_yes

BRANCHES = ("user", "directives", "world")

# Requests about how Jarvis should talk or act belong to "directives".
_DIRECTIVE_RE = re.compile(
    r"\bvoc[eê]\b|\brespost|\brespond|\bfal[ae]r?\b|\bme\s+cham[ae]r?\b|\bsempre\b|\bnunca\b",
    re.IGNORECASE,
)
_STOPWORDS = {
    "sobre", "que", "qual", "quais", "você", "voce", "lembra", "sabe", "minha", "meu", "meus",
    "minhas", "para", "pra", "com", "uma", "um", "the", "what", "about", "do", "da", "de", "dos",
    "das", "isso", "esse", "essa", "tem", "algo", "alguma", "coisa", "mim", "eu",
}


def classify_fact(fact: str) -> str:
    return "directives" if _DIRECTIVE_RE.search(fact) else "user"


def _save_to_brain(db_path: str, fact: str, branch: str) -> None:
    category = {"user": "PROFILE", "directives": "PREFERENCES"}.get(branch, "KNOWLEDGE")
    try:
        with open_brain(db_path) as brain:
            brain.add(fact, category, source="pedido por voz")
    except Exception as exc:
        debug_log(f"second brain write failed: {exc}", "memory")


def save_fact(db_path: str, fact: str, branch: str = "user") -> Optional[bool]:
    """Append ``fact`` to ``branch``. True if stored, False if already known, None on failure."""
    fact = " ".join(fact.split()).strip(" .")
    if not fact or branch not in BRANCHES:
        return None
    try:
        with closing(GraphMemoryStore(db_path)) as store:
            if normalise_fact(fact) in store.get_branch_fact_keys(branch):
                return False
            node = store.append_to_node(branch, fact)
        if node is None:
            return None
        _save_to_brain(db_path, fact, branch)
        return True
    except Exception as exc:
        debug_log(f"rememberFact failed: {exc}", "memory")
        return None


def _keywords(query: str) -> List[str]:
    words = re.findall(r"\w+", query.lower())
    return [w for w in words if len(w) > 2 and w not in _STOPWORDS]


def recall(db_path: str, query: str, limit: int = 8) -> List[str]:
    """Return remembered fact lines that mention any keyword of ``query``."""
    keywords = _keywords(query)
    if not keywords:
        return []
    lines: List[str] = []
    try:
        with closing(GraphMemoryStore(db_path, read_only=True)) as store:
            for node in store.get_all_nodes():
                for line in (node.data or "").splitlines():
                    low = line.lower()
                    if line.strip() and any(k in low for k in keywords) and line not in lines:
                        lines.append(line.strip())
    except Exception as exc:
        debug_log(f"recallMemory graph search failed: {exc}", "memory")
    return lines[:limit]


class RememberFactTool(Tool):
    """Store or correct a memory immediately."""

    @property
    def name(self) -> str:
        return "rememberFact"

    @property
    def description(self) -> str:
        return (
            "Save something to long-term memory (the user's second brain) right now. Use "
            "whenever the user asks you to remember or note something, or corrects or changes "
            "something you knew (then set 'replaces' to what is now outdated). Never claim you "
            "saved something without calling this tool. Categories: PROFILE (identity, life), "
            "PERSONALITY, INTERESTS, PROFESSIONAL (work, skills), PROJECTS, GOALS, KNOWLEDGE, "
            "PREFERENCES (including how you must behave), HISTORY (events, decisions)."
        )

    @property
    def inputSchema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "fact": {"type": "string", "description": "The fact, as one short sentence"},
                "category": {"type": "string", "enum": list(CATEGORIES)},
                "importance": {"type": "string", "enum": ["high", "normal", "temporary"]},
                "replaces": {"type": "string",
                             "description": "The old information this one replaces, if any"},
            },
            "required": ["fact", "category"],
        }

    def run(self, args: Optional[Dict[str, Any]], context: ToolContext) -> ToolExecutionResult:
        args = args or {}
        fact = str(args.get("fact", "")).strip()
        if not fact:
            return ToolExecutionResult(success=False, reply_text="Tell me what to remember.")
        context.user_print("🧠 Saving to memory...")
        db_path = context.cfg.db_path
        category = str(args.get("category", "")).upper()
        replaces = str(args.get("replaces", "") or "").strip()
        try:
            with open_brain(db_path) as brain:
                old = None
                if replaces:
                    matches = brain.search(replaces, limit=1)
                    old = matches[0][0] if matches else None
                if category not in CATEGORIES:
                    category = old.category if old else "PROFILE"
                memory, outcome = brain.add(
                    fact, category, source="pedido por voz",
                    importance=str(args.get("importance") or "normal"),
                    replaces_id=old.id if old else None,
                )
        except Exception as exc:
            debug_log(f"rememberFact failed: {exc}", "memory")
            return ToolExecutionResult(success=False, reply_text="Saving to memory failed.")
        if outcome == "secret":
            return ToolExecutionResult(
                success=False,
                reply_text="That looks like a password or secret, so it was not saved.",
            )
        if memory is None:
            return ToolExecutionResult(success=False, reply_text="Saving to memory failed.")
        if outcome == "updated":
            forget_in_graph(db_path, [old.content])
        if category == "PREFERENCES" and classify_fact(memory.content) == "directives":
            try:
                with closing(GraphMemoryStore(db_path)) as store:
                    if normalise_fact(memory.content) not in store.get_branch_fact_keys("directives"):
                        store.append_to_node("directives", memory.content)
            except Exception as exc:
                debug_log(f"directive not mirrored to graph: {exc}", "memory")
        orb_note("guardou", memory.content)
        if outcome == "duplicate":
            return ToolExecutionResult(success=True, reply_text=f"Already in memory: {memory.content}")
        if outcome == "updated":
            return ToolExecutionResult(
                success=True,
                reply_text=f"Updated memory. Before: {old.content}. Now: {memory.content}",
            )
        return ToolExecutionResult(
            success=True, reply_text=f"Saved to memory ({category}): {memory.content}")


class RecallMemoryTool(Tool):
    """Look up what Jarvis remembers."""

    @property
    def name(self) -> str:
        return "recallMemory"

    @property
    def description(self) -> str:
        return (
            "Look up what you remember: the user's second brain and past conversations. Use "
            "when the user asks what you know or remember. For 'what do you know about me?' "
            "set everything=true."
        )

    @property
    def inputSchema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Topic to look up, a few keywords"},
                "everything": {"type": "boolean", "description": "List all that is known"},
            },
        }

    def run(self, args: Optional[Dict[str, Any]], context: ToolContext) -> ToolExecutionResult:
        args = args or {}
        query = str(args.get("query", "")).strip()
        everything = args.get("everything") is True
        if not query and not everything:
            return ToolExecutionResult(success=False, reply_text="Tell me what to look up.")
        context.user_print("🧠 Searching memory...")
        db_path = context.cfg.db_path
        try:
            with open_brain(db_path) as brain:
                found = brain.list()[:60] if everything else [m for m, _ in brain.search(query)]
        except Exception as exc:
            debug_log(f"recallMemory brain search failed: {exc}", "memory")
            found = []
        facts = [f"[{m.category}] {m.content}" for m in found]
        if not everything:
            for m in found[:3]:
                orb_note("lembrou", m.content)
        if not facts and query:
            facts = recall(db_path, query)

        diary: List[str] = []
        keywords = _keywords(query)
        if keywords and context.db is not None:
            try:
                from ...memory.conversation import search_conversation_memory_by_keywords
                diary = search_conversation_memory_by_keywords(
                    context.db, keywords, context.cfg, timeout_sec=10.0, max_results=3,
                )
            except Exception as exc:
                debug_log(f"recallMemory diary search failed: {exc}", "memory")

        if not facts and not diary:
            return ToolExecutionResult(
                success=True, reply_text="Nothing in memory about that. Tell the user you don't know yet.")
        parts = []
        if facts:
            parts.append("Remembered facts:\n" + "\n".join(f"- {f}" for f in facts))
        if diary:
            parts.append("Past conversations:\n" + "\n".join(f"- {d}" for d in diary))
        return ToolExecutionResult(success=True, reply_text="\n\n".join(parts))


_FORGET_TTL = 120.0
_pending_forget: Dict[str, Any] = {}
_CONFIRM_DELETE = {"apaga", "apague", "esquece", "esqueça", "delete", "yes"}


class ForgetMemoryTool(Tool):
    """Delete a memory, after the user confirms which one."""

    @property
    def name(self) -> str:
        return "forgetMemory"

    @property
    def description(self) -> str:
        return (
            "Delete something from long-term memory when the user asks you to forget it. "
            "First call it with 'query': it returns what would be deleted; read that to the "
            "user and ask. Only after they say yes, call it again with confirm=true."
        )

    @property
    def inputSchema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "What to forget"},
                "confirm": {"type": "boolean", "description": "True only after the user said yes"},
            },
        }

    def run(self, args: Optional[Dict[str, Any]], context: ToolContext) -> ToolExecutionResult:
        args = args or {}
        db_path = context.cfg.db_path
        said = context.original_prompt or ""
        if args.get("confirm") is True:
            pending = dict(_pending_forget)
            if not pending or time.time() - pending["at"] > _FORGET_TTL:
                return ToolExecutionResult(
                    success=False, reply_text="Nothing waiting to be deleted. Call with 'query' first.")
            first = (re.findall(r"\w+", said.lower()) or [""])[0]
            # The yes must come from a later utterance than the request.
            if said == pending["said"] or not (_is_yes(said) or first in _CONFIRM_DELETE):
                return ToolExecutionResult(
                    success=False, reply_text="The user has not confirmed yet. Ask them: delete it?")
            _pending_forget.clear()
            with open_brain(db_path) as brain:
                removed = brain.remove(pending["id"])
            forget_in_graph(db_path, [m.content for m in removed])
            if not removed:
                return ToolExecutionResult(success=False, reply_text="It was already gone.")
            orb_note("esqueceu", removed[0].content)
            return ToolExecutionResult(success=True, reply_text=f"Deleted: {removed[0].content}")

        query = str(args.get("query", "")).strip()
        if not query:
            return ToolExecutionResult(success=False, reply_text="Tell me what to forget.")
        with open_brain(db_path) as brain:
            matches = brain.search(query, limit=1)
        if not matches:
            return ToolExecutionResult(success=True, reply_text="Nothing in memory matches that.")
        memory = matches[0][0]
        _pending_forget.clear()
        _pending_forget.update(id=memory.id, at=time.time(), said=said)
        return ToolExecutionResult(
            success=True,
            reply_text=f"Not deleted yet. Ask the user to confirm deleting: {memory.content}",
        )


class OpenSecondBrainTool(Tool):
    """Open the page that shows everything Jarvis knows."""

    @property
    def name(self) -> str:
        return "openSecondBrain"

    @property
    def description(self) -> str:
        return (
            "Open the user's second brain page on screen, where they can see, fix and delete "
            "everything you know about them."
        )

    @property
    def inputSchema(self) -> Dict[str, Any]:
        return {"type": "object", "properties": {}}

    def run(self, args: Optional[Dict[str, Any]], context: ToolContext) -> ToolExecutionResult:
        if not webbrowser.open(BRAIN_URL):
            return ToolExecutionResult(success=False, reply_text="Could not open the page.")
        return ToolExecutionResult(success=True, reply_text="The second brain page is open.")
