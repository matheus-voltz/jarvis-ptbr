"""Short spoken reactions while Jarvis works, so a slow reply does not feel dead.

The reply engine announces each step here and the voice listener registers a
speaker that says the line without opening the hot window. Text chat, evals and
tests register no speaker, so announcements are silent there.

The first reaction is matched to what was asked (a task, an explanation, a
question about Jarvis himself, or a follow-up in an ongoing conversation) and is
only spoken when the reply is not ready within ``ACK_DELAY_SEC`` — a person who
already knows the answer just answers.
"""

import os
import random
import re
import threading
import time
from typing import Callable, Optional, Sequence

from ..debug import debug_log

ACK_DELAY_SEC = 1.2

_speaker: Optional[Callable[[str], None]] = None
_pending: Optional[threading.Timer] = None
_lock = threading.Lock()
_last_line = ""

# A task is an actual request: an imperative at the start ("abre o Chrome",
# "pesquisa o dólar") or "você pode/consegue + verb". Questions that merely use
# a verb ("você abriu o Chrome?", "o que você pode fazer?") are not tasks.
_IMPERATIVES = (r"abre|abra|pesquisa|pesquise|procura|procure|busca|busque|verifica|verifique|"
                r"checa|confere|confira|encontra|manda|mande|envia|envie|toca|toque|coloca|"
                r"coloque|liga|ligue|desliga|desligue|marca|marque|agenda|agende|anota|anote|"
                r"salva|salve|cria|crie|faz|faça|tira|tire|fecha|feche|escreve|escreva|"
                r"sobrescreve|sobrescreva|apaga|apague|deleta|delete|grava|grave|renomeia|"
                r"renomeie|move|mova|copia|copie|guarda|guarde")
_LEADING_FILLER = r"^\W*(?:jarvis|jervis|jerviz)?\W*(?:e\s+|então\s+|agora\s+|por\s+favor\s+)*"
_TASK_RE = re.compile(
    rf"{_LEADING_FILLER}(?:{_IMPERATIVES})\b"
    rf"|\b(?:pode|consegue|poderia|dá\s+pra|da\s+pra)\s+(?:me\s+)?(?:{_IMPERATIVES}|abrir|pesquisar|"
    rf"procurar|buscar|verificar|tocar|colocar|ligar|desligar|mandar|enviar|marcar|agendar|anotar|"
    rf"salvar|criar|fazer|tirar|fechar|escrever|sobrescrever|apagar|deletar|gravar|renomear|"
    rf"mover|copiar|guardar)\b",
    re.IGNORECASE,
)
_EXPLAIN_RE = re.compile(r"\bpor\s*qu[eê]\b|\bcomo\s+(é|funciona|faz|se)\b|\bexplic|\bo\s+que\s+é\b",
                         re.IGNORECASE)
_ABOUT_JARVIS_RE = re.compile(r"\bvoc[eê]\b|\bseu\b|\bsua\b|\bte\b", re.IGNORECASE)

_TASK = ("Claro, já vejo isso.", "Pode deixar.", "Certo, já faço.", "Tá, deixa comigo.")
_EXPLAIN = ("Boa pergunta.", "Ah, isso é interessante.", "Vamos lá.")
_ABOUT_JARVIS = ("Boa pergunta.", "Interessante você perguntar.")
_GENERAL = ("Vamos ver.", "Certo.")
_FOLLOW_UP = ("Certo.", "Vamos lá.")

# Said when only the name is called: they invite the request.
_CALL_GREETINGS = ("Diga, {name}.", "Pois não, {name}?", "Às ordens, {name}.", "Sim, {name}?",
                   "Estou ouvindo, {name}.", "Em que posso ajudar, {name}?")
# Said when the name comes with a request: a quick hello, then the answer.
_HELLO_GREETINGS = ("Opa, {name}!", "Fala, {name}!", "Oi, {name}!", "E aí, {name}!", "Olá, {name}!")
# A greeting this recent (e.g. "Jarvis" ... "Diga, senhor." ... request) is not repeated.
_GREETING_COOLDOWN_SEC = 30.0
_last_greeting_at = 0.0

_MEMORY_LINES = ("Deixa eu lembrar...", "Vou puxar pela memória.")
_TOOL_LINES = {
    "runShell": ("Já faço isso no seu Mac.",),
    "webSearch": ("Vou dar uma olhada na internet.", "Deixa eu pesquisar isso."),
    "fetchWebPage": ("Deixa eu ler essa página.",),
    "searchVault": ("Deixa eu ver nas suas anotações.", "Vou procurar nas suas notas."),
    "localFiles": ("Vou olhar nos seus arquivos.",),
    "getWeather": ("Vou ver a previsão.",),
    "screenshot": ("Deixa eu ver a sua tela.",),
    "logMeal": ("Vou anotar a refeição.",),
    "fetchMeals": ("Deixa eu ver suas refeições.",),
    "rememberFact": ("Vou guardar isso.",),
    "recallMemory": ("Deixa eu lembrar...", "Vou puxar pela memória."),
}


def set_speaker(speaker: Optional[Callable[[str], None]]) -> None:
    global _speaker
    _speaker = speaker
    if speaker is None:
        cancel_pending()


def is_voice() -> bool:
    """True while a voice reply is being prepared (a speaker is registered)."""
    return _speaker is not None


def cancel_pending() -> None:
    """Drop a reaction that has not been spoken yet (the reply is ready)."""
    global _pending
    with _lock:
        if _pending is not None:
            _pending.cancel()
            _pending = None


def _pick(lines: Sequence[str]) -> str:
    global _last_line
    choices = [line for line in lines if line != _last_line] or list(lines)
    _last_line = random.choice(choices)
    return _last_line


def announce(text: str) -> None:
    if _speaker is None or not text:
        return
    try:
        _speaker(text)
    except Exception as exc:  # narration must never break a reply
        debug_log(f"narration failed: {exc}", "voice")


_QUESTION_START_RE = re.compile(
    rf"{_LEADING_FILLER}(?:de\s+)?(?:o\s+que|que|qual|quais|quando|onde|quem|será|como)\b",
    re.IGNORECASE,
)


def is_task_request(query: str) -> bool:
    """True for an actual request to do something, not a question about it."""
    return bool(_TASK_RE.search(query)) and not _QUESTION_START_RE.search(query)


def _reaction_for(query: str, is_follow_up: bool) -> str:
    if is_task_request(query):
        return _pick(_TASK)
    if _EXPLAIN_RE.search(query):
        return _pick(_EXPLAIN)
    if is_follow_up:
        return _pick(_FOLLOW_UP)
    if _ABOUT_JARVIS_RE.search(query):
        return _pick(_ABOUT_JARVIS)
    return _pick(_GENERAL)


def announce_ack(query: str = "", is_follow_up: bool = False) -> None:
    """Schedule a reaction to ``query``; it is skipped if the reply comes first."""
    global _pending
    # The user asked for no filler before replies ("Vamos lá.", "Certo.", "Hum").
    # Set JARVIS_ACK=1 to bring the reactions back.
    if _speaker is None or os.environ.get("JARVIS_ACK") != "1":
        return
    line = _reaction_for(query, is_follow_up)

    def _fire() -> None:
        global _pending
        with _lock:
            if _pending is not timer:
                return
            _pending = None
        announce(line)

    with _lock:
        if _pending is not None:
            _pending.cancel()
        timer = threading.Timer(ACK_DELAY_SEC, _fire)
        timer.daemon = True
        _pending = timer
    timer.start()


def call_greeting(name: str = "") -> str:
    """Pick the reply to the name alone ("Jarvis?" -> "Diga, senhor.")."""
    global _last_greeting_at
    _last_greeting_at = time.monotonic()
    return _format_greeting(_pick(_CALL_GREETINGS), name)


def address_for(cfg) -> str:
    """How to address the user: the chosen form ("senhor"), else the name."""
    return (str(getattr(cfg, "user_address", "") or "").strip()
            or str(getattr(cfg, "user_name", "") or "").strip())


def hello_greeting(name: str = "") -> Optional[str]:
    """A quick hello before answering a request, or None if greeted just now.

    Off unless JARVIS_HELLO=1: the user asked for answers without "Opa, fulano!".
    """
    global _last_greeting_at
    if os.environ.get("JARVIS_HELLO") != "1":
        return None
    if time.monotonic() - _last_greeting_at < _GREETING_COOLDOWN_SEC:
        return None
    _last_greeting_at = time.monotonic()
    return _format_greeting(_pick(_HELLO_GREETINGS), name)


def _format_greeting(template: str, name: str) -> str:
    if name:
        return template.format(name=name)
    # No configured name: drop it along with the comma or space before it.
    return re.sub(r",?\s*\{name\}", "", template)


def _announcements_on() -> bool:
    # The user asked for no "Deixa eu lembrar..." style lines before replies.
    # Set JARVIS_ACK=1 to bring them back.
    return os.environ.get("JARVIS_ACK") == "1"


def announce_memory() -> None:
    if not _announcements_on():
        return
    cancel_pending()
    announce(_pick(_MEMORY_LINES))


def announce_tool(tool_name: str) -> None:
    lines = _TOOL_LINES.get(tool_name)
    if lines and _announcements_on():
        cancel_pending()
        announce(_pick(lines))
