"""Calendar and Reminders tools (macOS EventKit through the ``tools/agenda`` helper).

- ``listAgenda`` reads events and open reminders for a day or a range.
- ``createReminder`` adds a reminder (optionally with a due time and alarm).
- ``createCalendarEvent`` adds an event to the default calendar.

Everything stays on the Mac: the helper talks to the local Calendar and
Reminders databases (iCloud sync is Apple's own). Dates in and out are local
time in ``YYYY-MM-DDTHH:MM``.
"""

from __future__ import annotations

import datetime as _dt
import json
import subprocess
from pathlib import Path
from typing import Optional

from ...debug import debug_log
from ..base import Tool, ToolContext
from ..types import ToolExecutionResult

_HELPER = Path(__file__).resolve().parents[4] / "tools" / "agenda"
_FMT = "%Y-%m-%dT%H:%M"

_WEEKDAYS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
_MONTHS = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
           "agosto", "setembro", "outubro", "novembro", "dezembro"]


class AgendaError(Exception):
    """Helper failed; ``spoken`` is a user-facing sentence."""

    def __init__(self, spoken: str, detail: str = ""):
        super().__init__(detail or spoken)
        self.spoken = spoken


def run_helper(*args: str, timeout: int = 60) -> dict:
    """Run the EventKit helper and return its JSON. Raises AgendaError."""
    if not _HELPER.exists():
        raise AgendaError("O ajudante da agenda não está instalado.", "tools/agenda missing")
    try:
        proc = subprocess.run([str(_HELPER), *args], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise AgendaError("A agenda do Mac demorou demais para responder.", "timeout")
    try:
        data = json.loads((proc.stdout or "").strip().splitlines()[-1])
    except Exception:
        raise AgendaError("Não consegui ler a agenda do Mac.", (proc.stderr or proc.stdout or "")[:200])
    if "error" in data:
        if proc.returncode == 2:
            raise AgendaError(
                "Falta permissão para o Jarvis usar a Agenda e os Lembretes. "
                "Libere em Ajustes do Sistema, Privacidade e Segurança.",
                data["error"],
            )
        raise AgendaError("A agenda do Mac recusou o pedido.", data["error"])
    return data


def parse_local(text: str) -> Optional[_dt.datetime]:
    """Parse ``YYYY-MM-DDTHH:MM`` (or a bare date) as local time."""
    text = (text or "").strip().replace(" ", "T")
    if not text:
        return None
    for fmt, size in ((_FMT, 16), ("%Y-%m-%d", 10)):
        try:
            return _dt.datetime.strptime(text[:size], fmt)
        except ValueError:
            continue
    return None


def spoken_when(moment: _dt.datetime, with_time: bool = True, now: Optional[_dt.datetime] = None) -> str:
    """Portuguese date for read-back: "amanhã, quinta, 11 de dezembro, às 9h"."""
    now = now or _dt.datetime.now()
    delta = (moment.date() - now.date()).days
    day = f"{_WEEKDAYS[moment.weekday()]}, {moment.day} de {_MONTHS[moment.month - 1]}"
    if delta == 0:
        day = f"hoje, {day}"
    elif delta == 1:
        day = f"amanhã, {day}"
    if not with_time:
        return day
    hour = f"{moment.hour}h" + (f"{moment.minute:02d}" if moment.minute else "")
    return f"{day}, às {hour}"


def read_agenda(start: _dt.datetime, end: _dt.datetime) -> dict:
    """Events in [start, end) and open reminders due before end (plus undated)."""
    events = run_helper("events", start.strftime(_FMT), end.strftime(_FMT)).get("events", [])
    reminders = run_helper("reminders", end.strftime(_FMT)).get("reminders", [])
    return {"events": events, "reminders": reminders}


def format_agenda(data: dict, start: _dt.datetime, end: _dt.datetime) -> str:
    """Plain data lines for the model."""
    lines = [f"Agenda de {start.strftime('%Y-%m-%d')} até {(end - _dt.timedelta(minutes=1)).strftime('%Y-%m-%d')}:"]
    events = data.get("events") or []
    if not events:
        lines.append("Eventos: nenhum.")
    for ev in events:
        when = "dia todo" if ev.get("all_day") else ev.get("start", "")
        place = f" ({ev['location']})" if ev.get("location") else ""
        lines.append(f"- Evento: {ev.get('title', '')} | {when} | agenda {ev.get('calendar', '')}{place}")
    reminders = data.get("reminders") or []
    if not reminders:
        lines.append("Lembretes pendentes: nenhum.")
    for rem in reminders[:20]:
        due = rem.get("due") or "sem data"
        lines.append(f"- Lembrete: {rem.get('title', '')} | {due}")
    return "\n".join(lines)


class ListAgendaTool(Tool):
    @property
    def name(self) -> str:
        return "listAgenda"

    @property
    def description(self) -> str:
        return (
            "Read the user's calendar events and pending reminders (macOS Calendar and Reminders). "
            "Use for questions like what do I have today, tomorrow, this week, any appointments. "
            "day is the first day as YYYY-MM-DD (default today); days is how many days to cover (default 1)."
        )

    @property
    def inputSchema(self):
        return {
            "type": "object",
            "properties": {
                "day": {"type": "string", "description": "First day, YYYY-MM-DD. Default today."},
                "days": {"type": "integer", "description": "Number of days, 1 to 14. Default 1."},
            },
        }

    def run(self, args, context: ToolContext) -> ToolExecutionResult:
        args = args or {}
        first = parse_local(args.get("day") or "") or _dt.datetime.now()
        start = first.replace(hour=0, minute=0, second=0, microsecond=0)
        try:
            days = max(1, min(14, int(args.get("days") or 1)))
        except (TypeError, ValueError):
            days = 1
        end = start + _dt.timedelta(days=days)
        try:
            data = read_agenda(start, end)
        except AgendaError as e:
            debug_log(f"agenda read failed: {e}", "tools")
            return ToolExecutionResult(success=False, reply_text=e.spoken, error_message=str(e))
        return ToolExecutionResult(success=True, reply_text=format_agenda(data, start, end))


class CreateReminderTool(Tool):
    @property
    def name(self) -> str:
        return "createReminder"

    @property
    def description(self) -> str:
        return (
            "Create a reminder in macOS Reminders, with an alert at the due time. Use when the user "
            "says remind me, me lembra, não me deixa esquecer. title is what to do (short, in the "
            "user's words); due is local date-time YYYY-MM-DDTHH:MM computed from the current date "
            "and time (omit only if no time was given)."
        )

    @property
    def inputSchema(self):
        return {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "What to remember, e.g. 'Ligar pro João'."},
                "due": {"type": "string", "description": "Local date-time YYYY-MM-DDTHH:MM."},
            },
            "required": ["title"],
        }

    def run(self, args, context: ToolContext) -> ToolExecutionResult:
        args = args or {}
        title = (args.get("title") or "").strip()
        if not title:
            return ToolExecutionResult(success=False, reply_text="Preciso saber do que lembrar.",
                                       error_message="missing title")
        due_text = (args.get("due") or "").strip()
        due = parse_local(due_text) if due_text else None
        if due_text and due is None:
            return ToolExecutionResult(success=False, reply_text="Não entendi a data do lembrete.",
                                       error_message=f"bad due {due_text!r}")
        if due is not None and "T" not in due_text.replace(" ", "T"):
            due = due.replace(hour=9, minute=0)
        try:
            run_helper("add-reminder", title, due.strftime(_FMT) if due else "")
        except AgendaError as e:
            return ToolExecutionResult(success=False, reply_text=f"Não consegui criar o lembrete. {e.spoken}",
                                       error_message=str(e))
        when = spoken_when(due) if due else "sem horário"
        return ToolExecutionResult(success=True, reply_text=f"Lembrete criado: \"{title}\", {when}.")


class CreateCalendarEventTool(Tool):
    @property
    def name(self) -> str:
        return "createCalendarEvent"

    @property
    def description(self) -> str:
        return (
            "Add an event to the user's macOS Calendar (meeting, appointment, compromisso). "
            "start is local date-time YYYY-MM-DDTHH:MM computed from the current date and time; "
            "duration_minutes defaults to 60."
        )

    @property
    def inputSchema(self):
        return {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Event title."},
                "start": {"type": "string", "description": "Local date-time YYYY-MM-DDTHH:MM."},
                "duration_minutes": {"type": "integer", "description": "Length in minutes. Default 60."},
            },
            "required": ["title", "start"],
        }

    def run(self, args, context: ToolContext) -> ToolExecutionResult:
        args = args or {}
        title = (args.get("title") or "").strip()
        start = parse_local(args.get("start") or "")
        if not title or start is None:
            return ToolExecutionResult(success=False, reply_text="Preciso do nome e do horário do evento.",
                                       error_message="missing title or start")
        try:
            minutes = max(5, min(24 * 60, int(args.get("duration_minutes") or 60)))
        except (TypeError, ValueError):
            minutes = 60
        end = start + _dt.timedelta(minutes=minutes)
        try:
            data = run_helper("add-event", title, start.strftime(_FMT), end.strftime(_FMT))
        except AgendaError as e:
            return ToolExecutionResult(success=False, reply_text=f"Não consegui criar o evento. {e.spoken}",
                                       error_message=str(e))
        cal = (data.get("created") or {}).get("calendar", "")
        return ToolExecutionResult(
            success=True,
            reply_text=f"Evento criado: \"{title}\", {spoken_when(start)}, {minutes} minutos, agenda {cal}.",
        )
