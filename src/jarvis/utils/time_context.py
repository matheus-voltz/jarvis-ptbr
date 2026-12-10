"""Format the current time for injection into the LLM system context.

Prefers the user's local timezone (derived from location) so the assistant can
answer "what time is it?" in the form the user expects, instead of UTC.
"""

from datetime import datetime, timedelta, timezone
from typing import Optional

try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
except ImportError:  # pragma: no cover - Python < 3.9
    ZoneInfo = None  # type: ignore[assignment]
    ZoneInfoNotFoundError = Exception  # type: ignore[assignment,misc]


_UTC_FORMAT = "%A, %B %d, %Y at %H:%M UTC"
_LOCAL_FORMAT = "%A, %B %d, %Y at %H:%M %Z"


def _format_local_clock(local: datetime, pattern: str) -> str:
    """Describe the selected clock with unambiguous local calendar dates."""
    today = local.date()
    tomorrow = today + timedelta(days=1)
    return (f"{local.strftime(pattern)}; Today: {today.isoformat()}; "
            f"Tomorrow: {tomorrow.isoformat()}")


_WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_MONTHS = ("January", "February", "March", "April", "May", "June", "July",
           "August", "September", "October", "November", "December")


def format_today_spoken(tz_name: Optional[str] = None, *, now_utc: Optional[datetime] = None) -> str:
    """Return today's date in words, e.g. "Saturday, October 17, 2026".

    Small models often misread ISO dates, so the reply prompt states the date
    this way as well. Uses the same timezone resolution as format_time_context.
    """
    now = now_utc if now_utc is not None else datetime.now(timezone.utc)
    local = None
    if tz_name and ZoneInfo is not None:
        try:
            local = now.astimezone(ZoneInfo(tz_name))
        except (ZoneInfoNotFoundError, KeyError, ValueError):
            local = None
    if local is None:
        local = now.astimezone()
    return f"{_WEEKDAYS[local.weekday()]}, {_MONTHS[local.month - 1]} {local.day}, {local.year}"


_WEEKDAYS_PT = ("segunda-feira", "terça-feira", "quarta-feira", "quinta-feira",
                "sexta-feira", "sábado", "domingo")
_MONTHS_PT = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
              "agosto", "setembro", "outubro", "novembro", "dezembro")


def _local_now(tz_name: Optional[str], now_utc: Optional[datetime]) -> datetime:
    now = now_utc if now_utc is not None else datetime.now(timezone.utc)
    if tz_name and ZoneInfo is not None:
        try:
            return now.astimezone(ZoneInfo(tz_name))
        except (ZoneInfoNotFoundError, KeyError, ValueError):
            pass
    return now.astimezone()


_DAY_LEADS_PT = {-2: "Anteontem foi", -1: "Ontem foi", 0: "Hoje é",
                  1: "Amanhã será", 2: "Depois de amanhã será"}


def spoken_date_pt(tz_name: Optional[str] = None, *, days_offset: int = 0,
                   now_utc: Optional[datetime] = None) -> str:
    """Return a spoken Portuguese date, e.g. "Hoje é sábado, 17 de outubro de 2026."."""
    local = _local_now(tz_name, now_utc) + timedelta(days=days_offset)
    lead = _DAY_LEADS_PT.get(days_offset, "Será")
    return (f"{lead} {_WEEKDAYS_PT[local.weekday()]}, {local.day} de "
            f"{_MONTHS_PT[local.month - 1]} de {local.year}.")


def spoken_time_pt(tz_name: Optional[str] = None, *, now_utc: Optional[datetime] = None) -> str:
    """Return a spoken Portuguese time, e.g. "Agora são 11:20."."""
    local = _local_now(tz_name, now_utc)
    return f"Agora são {local.strftime('%H:%M')}."


def format_time_context(
    tz_name: Optional[str] = None,
    *,
    now_utc: Optional[datetime] = None,
) -> str:
    """Return the local clock with human-readable and ISO calendar dates.

    Resolution order:
    1. ``tz_name`` via ``zoneinfo`` (when GeoIP exposes an IANA zone).
    2. The OS local timezone (``datetime.astimezone()``).
    3. UTC, as a last resort when neither zone can be named.
    """
    now = now_utc if now_utc is not None else datetime.now(timezone.utc)

    if tz_name and ZoneInfo is not None:
        try:
            local = now.astimezone(ZoneInfo(tz_name))
            if local.tzname():
                return _format_local_clock(local, _LOCAL_FORMAT)
        except (ZoneInfoNotFoundError, KeyError, ValueError):
            pass

    try:
        system_local = now.astimezone()
        if system_local.tzname():
            return _format_local_clock(system_local, _LOCAL_FORMAT)
    except (ValueError, OSError):
        pass

    return _format_local_clock(now, _UTC_FORMAT)
