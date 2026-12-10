"""Measure response latency of local Ollama models with the same prompts.

Run from the project root:

    .venv/bin/python scripts/bench_llm.py qwen2.5:3b llama3.2:3b gemma4:e4b

For each model it sends every prompt twice: the first run includes loading the
model into memory (cold), the second reuses it (warm). Results are printed and
saved to logs/bench_llm.json.
"""

import json
import sys
import time
from pathlib import Path

import requests

OLLAMA_URL = "http://127.0.0.1:11434"
# The long prompt mimics the real daemon request (system prompt + tool schemas +
# memory), which is where most of the latency comes from.
LONG_CONTEXT = "Notas sobre bancos de dados, Laravel e redes. " * 500
PROMPTS = [
    "Que dia é hoje?",
    "Me explica em uma frase o que é um índice de banco de dados.",
    "Liste três vantagens de usar Laravel para uma API.",
    f"Contexto:\n{LONG_CONTEXT}\nPergunta: resuma o contexto em uma frase.",
]
SYSTEM = "Responda sempre de forma curta e conversacional, em português."
OUT = Path(__file__).resolve().parent.parent / "logs" / "bench_llm.json"


def ask(model: str, prompt: str) -> dict:
    payload = {
        "model": model,
        "stream": False,
        "keep_alive": "30m",
        # Ollama defaults to a 4096-token window, which the long prompt exceeds.
        "options": {"num_ctx": 8192},
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": prompt},
        ],
    }
    started = time.perf_counter()
    resp = requests.post(f"{OLLAMA_URL}/api/chat", json=payload, timeout=600)
    wall = time.perf_counter() - started
    resp.raise_for_status()
    data = resp.json()
    return {
        "wall_s": round(wall, 2),
        "load_s": round(data.get("load_duration", 0) / 1e9, 2),
        "prompt_s": round(data.get("prompt_eval_duration", 0) / 1e9, 2),
        "prompt_tokens": data.get("prompt_eval_count", 0),
        "gen_s": round(data.get("eval_duration", 0) / 1e9, 2),
        "gen_tokens": data.get("eval_count", 0),
        "reply": data.get("message", {}).get("content", "")[:120],
    }


def bench(model: str) -> list:
    rows = []
    for run_kind in ("cold", "warm"):
        for prompt in PROMPTS:
            if run_kind == "cold" and prompt != PROMPTS[0]:
                continue
            row = ask(model, prompt)
            row.update({"model": model, "run": run_kind, "prompt": prompt})
            rows.append(row)
            print(
                f"{model:<18} {run_kind:<5} wall={row['wall_s']:>6}s "
                f"load={row['load_s']:>5}s prompt={row['prompt_s']:>6}s "
                f"({row['prompt_tokens']} tok) gen={row['gen_s']:>5}s "
                f"({row['gen_tokens']} tok)",
                flush=True,
            )
    return rows


def main(models: list) -> int:
    results = []
    for model in models:
        try:
            results.extend(bench(model))
        except Exception as exc:
            print(f"{model}: falhou ({exc})", file=sys.stderr)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nResultados em {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:] or ["qwen2.5:3b"]))
