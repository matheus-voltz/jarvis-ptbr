#!/usr/bin/env python3
"""Assistente de configuração do Jarvis (só biblioteca padrão do Python).

Grava em ~/.config/jarvis/:
  config.json  configurações (nome, voz, IA, palavra de ativação...)
  .env         chave da OpenRouter e pasta do Obsidian
  gemini.env   chave do Google AI Studio (opcional, reserva grátis)
  fish.env     chave e voz da fish.audio (opcional, voz mais natural)

Uso:
  configurar.py          pergunta passo a passo (Enter mantém o valor atual)
  configurar.py --ver    mostra a configuração atual, com as chaves escondidas
"""

from __future__ import annotations

import getpass
import json
import shutil
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CFG_DIR = Path.home() / ".config" / "jarvis"
CFG = CFG_DIR / "config.json"
ENV = CFG_DIR / ".env"
GEMINI_ENV = CFG_DIR / "gemini.env"
FISH_ENV = CFG_DIR / "fish.env"
VOICE = REPO / "voices" / "pt_BR-faber-medium.onnx"

OPENROUTER_URL = "https://openrouter.ai/api/v1"

# Valores que funcionam bem em português; o assistente só pergunta o essencial.
BASE = {
    "_config_version": 3,
    "wake_word": "jarvis",
    "wake_aliases": ["javis", "jarves", "jarbis", "jervis", "chavis", "djarvis", "jarvi", "javes"],
    "whisper_language": "pt",
    "whisper_model": "small",
    "whisper_min_confidence": 0.15,
    "hot_window_enabled": True,
    "hot_window_seconds": 15.0,
    "max_utterance_ms": 8000,
    "endpoint_silence_ms": 600,
    "voice_min_energy": 0.005,
    "voice_collect_seconds": 1.5,
    "planner_enabled": False,
    "intent_judge_enabled": False,
    "tune_enabled": False,
    "tool_selection_strategy": "all",
    "location_enabled": False,
    "tts_piper_length_scale": 0.9,
    "llm_timeout_sec": 30,
    "llm_tools_timeout_sec": 20,
    "planner_timeout_sec": 25,
    "intent_judge_timeout_sec": 20,
    "ollama_base_url": "http://127.0.0.1:11434",
}

SECRET_WORDS = ("key", "token", "senha", "password")


# ---------- arquivos ----------

def read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def read_env(path: Path) -> dict:
    out = {}
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return out


def write_private(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        shutil.copy2(path, path.with_name(path.name + f".bak-{time.strftime('%Y%m%d%H%M%S')}"))
    path.write_text(text, encoding="utf-8")
    path.chmod(0o600)


def write_env(path: Path, header: str, values: dict) -> None:
    current = read_env(path)
    current.update({k: v for k, v in values.items() if v is not None})
    body = "".join(f"{k}={v}\n" for k, v in current.items() if v != "")
    write_private(path, f"# {header}\n# Não compartilhe este arquivo.\n{body}")


# ---------- perguntas ----------

def ask(question: str, current: str = "", hint: str = "") -> str:
    shown = f" [{current}]" if current else ""
    if hint:
        print(f"  \033[2m{hint}\033[0m")
    answer = input(f"{question}{shown}: ").strip()
    return answer or current


def ask_secret(question: str, current: str = "", hint: str = "") -> str:
    if hint:
        print(f"  \033[2m{hint}\033[0m")
    shown = " [Enter mantém a atual]" if current else " [Enter pula]"
    answer = getpass.getpass(f"{question}{shown} (o texto fica escondido): ").strip()
    return answer or current


def ask_choice(question: str, options: list[tuple[str, str]], current: str) -> str:
    print(question)
    keys = [k for k, _ in options]
    for i, (key, label) in enumerate(options, 1):
        mark = "  (atual)" if key == current else ""
        print(f"  {i}. {label}{mark}")
    default = str(keys.index(current) + 1) if current in keys else "1"
    while True:
        answer = input(f"Escolha [{default}]: ").strip() or default
        if answer.isdigit() and 1 <= int(answer) <= len(options):
            return keys[int(answer) - 1]
        print("  Digite o número de uma das opções.")


def yes(question: str, default: bool) -> bool:
    d = "S/n" if default else "s/N"
    answer = input(f"{question} [{d}]: ").strip().lower()
    return default if not answer else answer.startswith("s")


def mask(value) -> str:
    s = str(value or "")
    return "(vazia)" if not s else ("•" * 6 + s[-4:] if len(s) > 8 else "••••")


# ---------- telas ----------

def show() -> int:
    cfg = read_json(CFG)
    if not cfg:
        print(f"Ainda não há configuração em {CFG}. Rode: ./configurar.sh")
        return 1
    env, gem, fish = read_env(ENV), read_env(GEMINI_ENV), read_env(FISH_ENV)
    provider = "OpenRouter (internet)" if cfg.get("llm_provider") == "openai_compatible" else "Ollama (no Mac)"
    voz = {"fish": "fish.audio (internet)", "piper": "Piper (no Mac)"}.get(cfg.get("tts_engine"), cfg.get("tts_engine"))
    stt = "OpenRouter (internet)" if cfg.get("stt_provider") == "openrouter" else "Whisper (no Mac)"
    rows = [
        ("Seu nome", cfg.get("user_name") or "(não definido)"),
        ("Como ele te chama", cfg.get("user_address") or "(pelo nome)"),
        ("Palavra de ativação", cfg.get("wake_word", "jarvis")),
        ("Cérebro (IA)", provider),
        ("Modelo", cfg.get("llm_chat_model") if cfg.get("llm_provider") == "openai_compatible" else cfg.get("ollama_chat_model")),
        ("Reconhecimento de fala", stt),
        ("Voz", voz),
        ("Chave OpenRouter", mask(env.get("OPENROUTER_API_KEY") or cfg.get("llm_api_key"))),
        ("Chave Google (reserva)", mask(gem.get("GEMINI_API_KEY"))),
        ("Chave fish.audio", mask(fish.get("FISH_API_KEY"))),
        ("Pasta do Obsidian", env.get("JARVIS_VAULT_PATH") or "(não usada)"),
    ]
    width = max(len(k) for k, _ in rows)
    print(f"\nConfiguração do Jarvis  ({CFG_DIR})\n")
    for k, v in rows:
        print(f"  {k.ljust(width)}  {v}")
    others = {k: v for k, v in cfg.items() if not any(w in k for w in SECRET_WORDS)}
    print(f"\n  Todas as opções ({len(others)}) estão em {CFG}; as chaves ficam nos arquivos .env.")
    print("  Para mudar: ./configurar.sh\n")
    return 0


def wizard() -> int:
    print("\n\033[1mConfiguração do Jarvis\033[0m")
    print("Aperte Enter para manter o valor entre colchetes. Dá para rodar de novo quando quiser.\n")

    cfg = {**BASE, **read_json(CFG)}
    env = read_env(ENV)

    print("\033[1m1. Sobre você\033[0m")
    cfg["user_name"] = ask("Seu nome", cfg.get("user_name", ""))
    cfg["user_address"] = ask(
        "Como o Jarvis deve te chamar", cfg.get("user_address", ""),
        hint='Ex.: "senhor", "chefe". Deixe vazio para ele usar seu nome.',
    )
    cfg["wake_word"] = ask("Palavra para chamar o assistente", cfg.get("wake_word", "jarvis")).lower()

    print("\n\033[1m2. Cérebro (a IA que pensa as respostas)\033[0m")
    current = "ollama" if cfg.get("llm_provider") == "ollama" else "openrouter"
    brain = ask_choice(
        "Onde a IA roda?",
        [("openrouter", "OpenRouter, pela internet (recomendado: mais esperto, tem modelos gratuitos)"),
         ("ollama", "Ollama, no próprio Mac (privado, precisa de 16 GB de memória ou mais)")],
        current,
    )
    if brain == "openrouter":
        key = ask_secret(
            "Chave da OpenRouter", env.get("OPENROUTER_API_KEY") or cfg.get("llm_api_key", ""),
            hint="Crie grátis em https://openrouter.ai/keys (começa com sk-or-).",
        )
        if not key:
            print("  \033[33mSem a chave o Jarvis não responde. Rode ./configurar.sh de novo quando tiver.\033[0m")
        cfg.update({
            "llm_provider": "openai_compatible",
            "llm_base_url": OPENROUTER_URL,
            "llm_api_key": key,
            "llm_chat_model": cfg.get("llm_chat_model") if cfg.get("llm_base_url") == OPENROUTER_URL and cfg.get("llm_chat_model") else "google/gemma-3-27b-it:free",
            "fast_model": cfg.get("fast_model") or "gemma4:e4b",
        })
        env["OPENROUTER_API_KEY"] = key
        cfg["stt_provider"] = "openrouter" if yes(
            "Usar a OpenRouter também para entender sua voz? (entende melhor; o local é a reserva)", True
        ) else "local"
        gem = read_env(GEMINI_ENV)
        gkey = ask_secret(
            "Chave do Google AI Studio (opcional, reserva quando a cota grátis acaba)",
            gem.get("GEMINI_API_KEY", ""), hint="Crie em https://aistudio.google.com/apikey",
        )
        if gkey:
            write_env(GEMINI_ENV, "Google AI Studio (reserva do Jarvis)", {"GEMINI_API_KEY": gkey})
    else:
        model = ask("Modelo do Ollama", cfg.get("ollama_chat_model") or "gemma4:e4b",
                    hint="Instale o Ollama em https://ollama.com e depois: ollama pull <modelo>")
        cfg.update({"llm_provider": "ollama", "ollama_chat_model": model, "fast_model": model,
                    "stt_provider": "local"})
        cfg.pop("llm_base_url", None)

    print("\n\033[1m3. Voz\033[0m")
    fish = read_env(FISH_ENV)
    engine = ask_choice(
        "Qual voz o Jarvis usa?",
        [("piper", "Piper, no próprio Mac (grátis, mais robótica)"),
         ("fish", "fish.audio, pela internet (mais natural, precisa de chave)")],
        cfg.get("tts_engine", "piper") if cfg.get("tts_engine") in ("piper", "fish") else "piper",
    )
    cfg["tts_engine"] = engine
    cfg["tts_piper_model_path"] = str(VOICE)
    if engine == "fish":
        fkey = ask_secret("Chave da fish.audio", fish.get("FISH_API_KEY", ""),
                          hint="Em https://fish.audio, menu API Keys.")
        voice = ask("ID da voz na fish.audio", fish.get("FISH_VOICE_ID", ""),
                    hint="Abra uma voz no site; o ID é o código no fim do endereço.")
        write_env(FISH_ENV, "fish.audio (voz do Jarvis)", {"FISH_API_KEY": fkey, "FISH_VOICE_ID": voice})
        if not (fkey and voice):
            print("  \033[33mFaltou chave ou voz: ele usa o Piper até você completar.\033[0m")
    if not VOICE.exists():
        print(f"  \033[33mA voz do Piper ainda não foi baixada. Rode ./instalar.sh.\033[0m")

    print("\n\033[1m4. Obsidian (opcional)\033[0m")
    vault = ask(
        "Pasta do seu cofre do Obsidian", env.get("JARVIS_VAULT_PATH", ""),
        hint="O Jarvis busca nas suas notas e cria notas novas na subpasta Jarvis. Vazio = não usar.",
    )
    if vault and not Path(vault).expanduser().is_dir():
        print("  \033[33mEssa pasta não existe; confira o caminho depois.\033[0m")
    env["JARVIS_VAULT_PATH"] = vault

    write_env(ENV, "Chaves do Jarvis", {"OPENROUTER_API_KEY": env.get("OPENROUTER_API_KEY", ""),
                                         "JARVIS_VAULT_PATH": env.get("JARVIS_VAULT_PATH", "")})
    write_private(CFG, json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")

    print("\n\033[32mConfiguração salva.\033[0m")
    show()
    print("Próximo passo: ./iniciar.sh  (o Mac vai pedir permissão de microfone na primeira vez)\n")
    return 0


def main(argv: list[str]) -> int:
    if any(a in ("--ver", "-v", "--show") for a in argv):
        return show()
    if any(a in ("-h", "--help", "--ajuda") for a in argv):
        print(__doc__)
        return 0
    try:
        return wizard()
    except (KeyboardInterrupt, EOFError):
        print("\nCancelado. A configuração principal não foi salva.")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
