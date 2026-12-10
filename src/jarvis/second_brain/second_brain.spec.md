# Second brain (JARVIS_MEMORY)

A categorised, searchable, editable memory about the user, independent of the
diary (what happened) and the knowledge graph (what was learned).

## Storage

One SQLite file, `jarvis_memory.db`, beside the main database, readable only by
its owner. Each record has: content, category, status, confidence, importance,
source, creation date, last update date and the record it replaced.

- Categories: PROFILE, PERSONALITY, INTERESTS, PROFESSIONAL, PROJECTS, GOALS,
  KNOWLEDGE, PREFERENCES, HISTORY.
- Status: `current`, `historical` (replaced, kept), `outdated`, `suggested`
  (waiting for the user).
- Confidence: `confirmed` (the user asked or typed it), `stated` (heard in
  conversation), `imported` (from the older graph).
- Importance: `high` (always in context), `normal`, `temporary` (left out of
  context after 14 days without update).

At the first daemon start, User and Directives facts from the knowledge graph are\ncopied once. An imported copy is dropped when its original is edited or deleted\nin the graph.

## Rules

- Guesses are never stored as facts.
- Text that looks like a secret (key, token, e-mail, password) is never stored.
- Automatic learning stores nothing the model does not mark `sensitive: false`.
- A newer fact replaces the old one, which becomes `historical`. Something heard
  in passing cannot replace a `confirmed` record; it becomes `suggested`.
- Same wording, or near-identical meaning with the same numbers, is one record.
- Deleting removes the record, the versions it replaced, and matching lines in
  the knowledge graph. By voice it needs a yes in a later utterance.

## Retrieval

Every reply that reaches the chat model gets a block with `high` records plus up
to 8 records relevant to the request, skipping those already in the warm
profile. The block is framed as data and tells the model to say it does not know
rather than guess. Backups are not covered by deletion.

Search uses `embeddinggemma` on the local Ollama server. Without it, search
matches shared words. No embedding is sent to a remote service. The retrieved
text is part of the prompt, so it reaches whichever chat model is configured.

## Learning

After each diary save in the daemon, one LLM call reads only the user's own messages and the
related saved records, and returns new facts (`learn.py`). Failure is non-fatal.

## Access

- Voice tools: `rememberFact`, `recallMemory`, `forgetMemory`, `openSecondBrain`.
- Page: `http://127.0.0.1:8791/`, started by the daemon. Loopback only, Host
  check, and a custom header on writes.
- Command line: `python -m jarvis.second_brain list|backup|restore FILE|serve`.
- Code: `SecondBrain` in `store.py` (add, search, list, edit, confirm, remove,
  export, backup, restore).
