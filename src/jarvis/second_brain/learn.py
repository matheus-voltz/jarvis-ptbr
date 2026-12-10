"""Continuous learning: pick lasting facts out of what the user said."""

from __future__ import annotations

import json
import re
from typing import List

from ..debug import debug_log
from ..llm import get_llm_backend
from ..orb_memory import note as orb_note
from .store import CATEGORIES, SecondBrain, open_brain

_PROMPT = """You maintain a long-term memory about one user.
You get what the user said recently and the memories already saved.
Return a JSON array of NEW lasting facts the user stated about themselves
(identity, personality, interests, work, projects, goals, knowledge, preferences,
important events and decisions).

Rules:
- Only what the user clearly stated about themselves. No guesses, no inferences,
  nothing about requests, questions, examples, jokes or other people's lives.
- Skip commands to the assistant, small talk, weather, time and one-off tasks.
- Skip anything already saved with the same meaning.
- Write each fact as one short sentence in the user's language.
- "sensitive" is true for health, religion, politics, sexuality, ethnicity,
  criminal matters, passwords, document or card numbers, account balances,
  income, debts, home address, and private matters of third parties.
- "replaces" is the id of a saved memory that this fact makes outdated, else null.
- "importance" is "high" (core identity or major goal), "normal" or "temporary".

Format: [{"content": "...", "category": "ONE OF: %s", "importance": "normal",
"sensitive": false, "replaces": null}]
Return [] when there is nothing. Output only the JSON.""" % ", ".join(CATEGORIES)

_MAX_FACTS = 8


def _parse(response: str) -> List[dict]:
    match = re.search(r"\[.*\]", response or "", re.DOTALL)
    if not match:
        return []
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return []
    return [item for item in data if isinstance(item, dict)][:_MAX_FACTS]


def learn_from_chunks(brain: SecondBrain, chunks: List[str], cfg,
                      timeout_sec: float = 45.0) -> List[str]:
    """Learn from ``"User: ..."`` chunks. Returns the facts that were stored."""
    said = [c.split(":", 1)[1].strip() for c in chunks if c.startswith("User:")]
    if not said:
        return []
    text = "\n".join(said)[-4000:]
    # Closest memories first, topped up with recent ones so a change of fact is
    # still seen when word matching is all there is.
    close = [m for m, _ in brain.search(text, limit=20, min_score=0.0)]
    close_ids = {m.id for m in close}
    related = (close + [m for m in brain.list() if m.id not in close_ids])[:30]
    saved = "\n".join(f"{m.id}: {m.content}" for m in related) or "(none)"
    response = get_llm_backend(cfg).direct(
        cfg.llm_chat_model, _PROMPT,
        f"SAVED MEMORIES:\n{saved}\n\nWHAT THE USER SAID:\n{text}",
        timeout_sec=timeout_sec, thinking=False, num_ctx=4096,
        temperature=0.0, max_tokens=None,
    )
    known_ids = {m.id for m in related}
    stored = []
    for item in _parse(response):
        # Only an explicit false passes: when in doubt, don't store.
        if item.get("sensitive") is not False:
            debug_log("second brain: skipped a sensitive fact", "memory")
            continue
        replaces = item.get("replaces")
        old = brain.get(replaces) if isinstance(replaces, int) and replaces in known_ids else None
        # Something learned in passing never silently overrides what the user
        # confirmed; it waits as a suggestion.
        conflict = old is not None and old.confidence == "confirmed"
        memory, outcome = brain.add(
            str(item.get("content") or ""), str(item.get("category") or "PROFILE"),
            source="conversa", confidence="stated",
            importance=str(item.get("importance") or "normal"),
            status="suggested" if conflict else "current",
            replaces_id=old.id if old else None,
        )
        if memory and outcome in ("added", "updated"):
            stored.append(memory.content)
            orb_note("aprendeu" if memory.status == "current" else "sugeriu", memory.content)
    return stored


def learn_after_conversation(db_path: str, chunks: List[str], cfg) -> None:
    """Fail-open entry point used after the diary is saved."""
    try:
        with open_brain(db_path) as brain:
            stored = learn_from_chunks(brain, chunks, cfg)
        if stored:
            print(f"  🧠 Second brain: learned {len(stored)}", flush=True)
            for fact in stored:
                print(f"     · {fact[:90]}", flush=True)
    except Exception as exc:
        debug_log(f"second brain: learning failed: {exc}", "memory")
