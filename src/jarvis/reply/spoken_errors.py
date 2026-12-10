"""Turn a failed tool call into one short sentence Jarvis says out loud.

Before this, a failed tool only turned the orb red: the model sometimes
skipped the failure, or the turn ended with a generic error. Tools that know
why they failed put a user-facing sentence in ``reply_text``; this module
falls back to "Não consegui <ação>." for the rest.
"""

from __future__ import annotations

from typing import Optional

# Action phrase per tool, used when the tool gave no user-facing sentence.
_ACTIONS = {
    "sendWhatsAppMessage": "mandar a mensagem",
    "prepareWhatsAppMessage": "preparar a mensagem",
    "readWhatsAppMessages": "ler o WhatsApp",
    "createReminder": "criar o lembrete",
    "listReminders": "ler os lembretes",
    "createCalendarEvent": "criar o evento na agenda",
    "listCalendarEvents": "ler a agenda",
    "morningBriefing": "montar o resumo",
    "controlMusic": "controlar a música",
    "createObsidianNote": "criar a nota no Obsidian",
    "openApp": "abrir o aplicativo",
    "webSearch": "pesquisar na internet",
    "fetchWebPage": "abrir a página",
    "getWeather": "ver o clima",
    "rememberFact": "guardar isso na memória",
    "forgetMemory": "apagar essa memória",
    "runShellCommand": "rodar o comando",
}

_GENERIC = "Não consegui concluir essa parte."


def spoken_failure(tool_name: str, reply_text: Optional[str]) -> str:
    """Sentence to say for a failed tool. Prefers the tool's own explanation."""
    text = " ".join((reply_text or "").split())
    if text:
        return text
    action = _ACTIONS.get(tool_name or "")
    return f"Não consegui {action}." if action else _GENERIC


def failure_instruction(sentence: str) -> str:
    """Model-facing note appended to a failed tool result."""
    return (
        "\n\n[This action FAILED. Your reply must tell the user, in one short sentence "
        f"in their language, what did not work and why: \"{sentence}\". "
        "Do not claim it worked.]"
    )
