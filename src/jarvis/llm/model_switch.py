"""Voice commands that switch the chat model at runtime.

"usa o deepseek", "volta pro qwen", "troca para o deepseek" change the model
used for the following replies. The switch lasts until Jarvis restarts.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Optional, Tuple

# Spoken name -> (Ollama model name, label to say back)
MODEL_ALIASES = {
    "qwen": ("qwen2.5-14b", "Qwen"),
    "deepseek": ("deepseek-r1-14b", "DeepSeek"),
}

_SWITCH_VERBS = {"usa", "usar", "use", "troca", "trocar", "muda", "mudar", "volta", "voltar", "pra", "para"}
_MAX_WORDS = 7  # longer sentences are questions or requests, not commands


def _normalise(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9 ]+", " ", text).strip()


def parse_model_switch(text: str) -> Optional[Tuple[str, str]]:
    """Return (model, label) when the utterance is a model-switch command, else None."""
    if "?" in text:
        return None
    words = _normalise(text).split()
    if not words or len(words) > _MAX_WORDS:
        return None
    if not _SWITCH_VERBS.intersection(words):
        return None
    for word in words:
        if word in MODEL_ALIASES:
            return MODEL_ALIASES[word]
    return None


def apply_model_switch(cfg, model: str) -> None:
    """Point every reader of cfg.llm_chat_model at the new model.

    Settings is a frozen dataclass shared by the listener, memory and tools, so
    the value is replaced in place rather than passed around.
    """
    object.__setattr__(cfg, "llm_chat_model", model)
