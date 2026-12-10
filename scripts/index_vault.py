"""Build or refresh the embedding index of the Obsidian vault used by searchVault.

Run from the project root:

    PYTHONPATH=src .venv/bin/python scripts/index_vault.py

Only notes that changed since the last run are re-embedded. The vault itself is
read-only for this script. Ollama must be running with ``nomic-embed-text``.
"""

import sys

from jarvis.tools.builtin.vault_search import INDEX_PATH, VAULT_PATH, build_index


def main() -> int:
    if not VAULT_PATH.is_dir():
        print(f"Vault not found: {VAULT_PATH}", file=sys.stderr)
        print("Set JARVIS_VAULT_PATH to the vault folder.", file=sys.stderr)
        return 1

    print(f"Indexing {VAULT_PATH}")
    stats = build_index(VAULT_PATH, INDEX_PATH)
    print(
        f"notes={stats['notes']} reused={stats['reused']} "
        f"embedded={stats['embedded']} failed={stats['failed']}"
    )
    print(f"Index: {INDEX_PATH}")
    return 1 if stats["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
