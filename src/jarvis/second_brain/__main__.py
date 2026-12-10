"""Command line: list, backup, restore, or serve the page.

    python -m jarvis.second_brain [list | backup | restore FILE | serve]
"""

import sys

from ..config import load_settings
from .store import CATEGORIES, open_brain
from .web import URL, make_server


def main(argv: list) -> int:
    db_path = load_settings().db_path
    command = argv[0] if argv else "list"
    if command == "serve":
        print(f"🧠 {URL}")
        make_server(db_path).serve_forever()
        return 0
    with open_brain(db_path) as brain:
        if command == "list":
            memories = brain.list()
            print(f"🧠 {len(memories)} memórias")
            for category, label in CATEGORIES.items():
                group = [m for m in memories if m.category == category]
                if group:
                    print(f"\n  📂 {label}")
                    for m in group:
                        print(f"     · [{m.id}] {m.content}")
        elif command == "backup":
            print(f"💾 {brain.backup()}")
        elif command == "restore" and len(argv) > 1:
            print(f"♻️ Restaurado. Estado anterior salvo em {brain.restore(argv[1])}")
        else:
            print("❓ Use: list | backup | restore ARQUIVO | serve")
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
