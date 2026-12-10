"""Morning briefing and weekly review.

Both tools only gather data; the model turns it into a short spoken answer.

- ``morningBriefing``: weather, today's agenda and reminders, unread WhatsApp
  chats and one current goal from the second brain. On Sundays (or when the
  last review is older than 7 days) it also says the weekly review is due.
- ``weeklyReview``: lists the user's current goals and projects so Jarvis can
  ask how each one went; updates go through ``rememberFact`` (with
  ``replaces``). Calling it marks the review as done for the week.

Each part fails on its own: a missing permission or an offline service only
drops that part and is reported in the data.
"""

from __future__ import annotations

import datetime as _dt
import random
from typing import Callable, List

from ...debug import debug_log
from ..base import Tool, ToolContext
from ..types import ToolExecutionResult

_REVIEW_KEY = "weekly_review_last"
_REVIEW_DAYS = 7


def _db_path(context: ToolContext) -> str:
    return str(getattr(context.cfg, "db_path", "") or getattr(context.db, "db_path", ""))


def review_due(last_iso: str | None, now: _dt.datetime) -> bool:
    """Due on Sundays unless already done today, or when the last review is a week old."""
    last = None
    if last_iso:
        try:
            last = _dt.datetime.fromisoformat(last_iso)
        except ValueError:
            last = None
    if last is not None and last.date() == now.date():
        return False
    if now.weekday() == 6:
        return True
    return last is not None and (now - last).days >= _REVIEW_DAYS


def _part(label: str, fn: Callable[[], str]) -> str:
    try:
        return fn()
    except Exception as e:  # each part is optional
        debug_log(f"briefing part {label} failed: {e}", "tools")
        return f"{label}: indisponível agora."


class MorningBriefingTool(Tool):
    @property
    def name(self) -> str:
        return "morningBriefing"

    @property
    def description(self) -> str:
        return (
            "Daily briefing: weather, today's calendar and reminders, unread WhatsApp chats and one "
            "of the user's goals. Use when the user greets with good morning / bom dia, or asks for "
            "the day's summary or what the day looks like. Pass location = the user's home city when "
            "you know it (from memory). Speak it as a short, natural summary."
        )

    @property
    def inputSchema(self):
        return {
            "type": "object",
            "properties": {"location": {"type": "string", "description": "User's home city, if known."}},
        }

    def run(self, args, context: ToolContext) -> ToolExecutionResult:
        args = args or {}
        now = _dt.datetime.now()
        parts: List[str] = [f"Resumo do dia {now.strftime('%Y-%m-%d %H:%M')}."]

        def weather() -> str:
            from .weather import WeatherTool
            place = (args.get("location") or "").strip()
            res = WeatherTool().run({"location": place} if place else {}, context)
            if not res.success:
                return "Clima: indisponível (cidade desconhecida)."
            return "Clima: " + (res.reply_text or "indisponível agora.")

        def agenda() -> str:
            from .agenda import format_agenda, read_agenda
            start = now.replace(hour=0, minute=0, second=0, microsecond=0)
            end = start + _dt.timedelta(days=1)
            return format_agenda(read_agenda(start, end), start, end)

        def whatsapp() -> str:
            from .whatsapp import read_chat_list
            unread = [c for c in read_chat_list() if c["unread"]]
            if not unread:
                return "WhatsApp: nenhuma conversa não lida."
            names = ", ".join(c["name"] for c in unread[:8])
            return f"WhatsApp: {len(unread)} conversa(s) não lida(s): {names}."

        def goal() -> str:
            from ...second_brain import open_brain
            with open_brain(_db_path(context)) as brain:
                goals = brain.list("GOALS") or brain.list("PROJECTS")
                last = brain.get_meta(_REVIEW_KEY)
            text = ""
            if goals:
                text = f"Um objetivo do usuário para lembrar: {random.choice(goals).content}"
            if review_due(last, now):
                text += ("\nRevisão semanal pendente: no fim, pergunte se ele quer fazer a revisão "
                         "semanal dos objetivos agora (ferramenta weeklyReview).")
            return text or "Objetivos: nenhum guardado ainda."

        parts.append(_part("Clima", weather))
        parts.append(_part("Agenda", agenda))
        parts.append(_part("WhatsApp", whatsapp))
        parts.append(_part("Objetivos", goal))
        parts.append("Fale em até 5 frases curtas, sem listas, começando pelo mais importante.")
        return ToolExecutionResult(success=True, reply_text="\n".join(p for p in parts if p))


class WeeklyReviewTool(Tool):
    @property
    def name(self) -> str:
        return "weeklyReview"

    @property
    def description(self) -> str:
        return (
            "Start the weekly review of the user's goals and projects. Returns the goals and projects "
            "stored in the second brain. Then ask about them ONE at a time (how it went this week, "
            "what's next); save changes with rememberFact (category GOALS or PROJECTS, using "
            "replaces for an updated goal). Use when the user wants the weekly review or agrees to it."
        )

    @property
    def inputSchema(self):
        return {"type": "object", "properties": {}}

    def run(self, args, context: ToolContext) -> ToolExecutionResult:
        from ...second_brain import open_brain
        try:
            with open_brain(_db_path(context)) as brain:
                goals = brain.list("GOALS")
                projects = brain.list("PROJECTS")
                brain.set_meta(_REVIEW_KEY, _dt.datetime.now().isoformat(timespec="minutes"))
        except Exception as e:
            debug_log(f"weekly review failed: {e}", "tools")
            return ToolExecutionResult(success=False, reply_text="Não consegui abrir a memória para a revisão.",
                                       error_message=str(e))
        lines = ["Revisão semanal. Objetivos e projetos guardados (id: texto):"]
        for m in goals + projects:
            lines.append(f"- [{m.category}] {m.id}: {m.content}")
        if not goals and not projects:
            lines.append("Nenhum ainda. Pergunte quais são os objetivos principais dele para as próximas semanas e guarde com rememberFact.")
        else:
            lines.append("Pergunte sobre um item por vez, começando pelo primeiro.")
        return ToolExecutionResult(success=True, reply_text="\n".join(lines))
