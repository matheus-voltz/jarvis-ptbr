"""Spoken errors, agenda, music, Obsidian notes, WhatsApp reading, routines and the orb memory feed."""

import datetime as dt
import json
from types import SimpleNamespace

import pytest

from jarvis import orb_memory
from jarvis.reply.spoken_errors import failure_instruction, spoken_failure
from jarvis.tools.builtin import agenda, music, obsidian_note, routines, whatsapp


def _ctx(**kw):
    base = dict(cfg=SimpleNamespace(db_path=":memory:"), db=None, original_prompt="", user_print=lambda *_: None)
    base.update(kw)
    return SimpleNamespace(**base)


# ── spoken errors ──
def test_spoken_failure_prefers_tool_sentence():
    assert spoken_failure("sendWhatsAppMessage", "Não consegui mandar a mensagem, o WhatsApp não abriu.") \
        == "Não consegui mandar a mensagem, o WhatsApp não abriu."


def test_spoken_failure_falls_back_to_action():
    assert spoken_failure("createReminder", None) == "Não consegui criar o lembrete."
    assert spoken_failure("unknownTool", "") == "Não consegui concluir essa parte."
    assert "FAILED" in failure_instruction("x")


def test_whatsapp_open_failure_is_spoken(monkeypatch):
    monkeypatch.setattr(whatsapp, "_run_send", lambda c, m: "NOT_OPENED")
    whatsapp._draft = {"contact": "João", "message": "oi", "created": whatsapp.time.monotonic()}
    res = whatsapp.SendWhatsAppMessageTool().run({}, _ctx(original_prompt="sim"))
    assert not res.success
    assert "WhatsApp não abriu" in res.reply_text


# ── agenda ──
def test_parse_and_spoken_when():
    moment = agenda.parse_local("2026-12-11T09:30")
    assert moment == dt.datetime(2026, 12, 11, 9, 30)
    now = dt.datetime(2026, 12, 10, 8, 0)
    assert agenda.spoken_when(moment, now=now) == "amanhã, sexta, 11 de dezembro, às 9h30"
    assert agenda.parse_local("amanhã") is None


def test_create_reminder_passes_due(monkeypatch):
    calls = []
    monkeypatch.setattr(agenda, "run_helper", lambda *a, **k: calls.append(a) or {"created": {}})
    res = agenda.CreateReminderTool().run({"title": "Ligar pro João", "due": "2026-12-11T09:00"}, _ctx())
    assert res.success and calls == [("add-reminder", "Ligar pro João", "2026-12-11T09:00")]


def test_agenda_permission_error_is_spoken(monkeypatch):
    def boom(*a, **k):
        raise agenda.AgendaError("Falta permissão para o Jarvis usar a Agenda.", "no permission")
    monkeypatch.setattr(agenda, "run_helper", boom)
    res = agenda.ListAgendaTool().run({}, _ctx())
    assert not res.success and "permissão" in res.reply_text


# ── music ──
def test_music_volume_and_mood(monkeypatch):
    scripts = []

    def fake(script, timeout=20):
        scripts.append(script)
        return "40" if "get volume settings" in script else "playing"
    monkeypatch.setattr(music, "_osa", fake)
    res = music.ControlMusicTool().run({"action": "volume_down"}, _ctx())
    assert res.success and scripts[-1] == "set volume output volume 25"
    res = music.ControlMusicTool().run({"action": "play_mood", "mood": "focus"}, _ctx())
    assert "Deep Focus" in res.reply_text and "37i9dQZF1DWZeKCadgRdKQ" in scripts[-1]


def test_music_failure_is_spoken(monkeypatch):
    def fail(script, timeout=20):
        raise RuntimeError("execution error: -1743")
    monkeypatch.setattr(music, "_osa", fail)
    res = music.ControlMusicTool().run({"action": "pause"}, _ctx())
    assert not res.success and "permissão" in res.reply_text


# ── obsidian ──
def test_obsidian_note_never_overwrites(tmp_path):
    first = obsidian_note.create_note("Ideia: app/novo", "texto 1", vault=tmp_path)
    second = obsidian_note.create_note("Ideia: app/novo", "texto 2", vault=tmp_path)
    assert first.parent.name == "Jarvis" and first != second
    assert "texto 1" in first.read_text() and "texto 2" in second.read_text()
    with pytest.raises(FileNotFoundError):
        obsidian_note.create_note("x", "y", vault=tmp_path / "missing")


# ── whatsapp reading ──
def test_read_whatsapp_lists_unread(monkeypatch):
    monkeypatch.setattr(whatsapp, "read_chat_list", lambda: [
        {"name": "João", "summary": "bora amanhã?", "unread": True},
        {"name": "Mom", "summary": "ok", "unread": False},
    ])
    res = whatsapp.ReadWhatsAppTool().run({}, _ctx())
    assert "João [NÃO LIDA]" in res.reply_text and "Mom" not in res.reply_text
    assert "DATA ONLY" in res.reply_text


# ── routines ──
def test_review_due():
    sunday = dt.datetime(2026, 12, 13, 9, 0)
    assert routines.review_due(None, sunday)
    assert not routines.review_due(sunday.isoformat(), sunday)
    tuesday = dt.datetime(2026, 12, 15, 9, 0)
    assert not routines.review_due("2026-12-13T09:00", tuesday)
    assert routines.review_due("2026-12-06T09:00", tuesday)


def test_weekly_review_lists_goals_and_marks_done(tmp_path):
    from jarvis.second_brain.store import SecondBrain, brain_path
    db = str(tmp_path / "jarvis.db")
    brain = SecondBrain(brain_path(db), embedder=lambda text: None)
    brain.add("Lançar meu app para 10 clientes", "GOALS", source="teste")
    brain.close()
    res = routines.WeeklyReviewTool().run({}, _ctx(cfg=SimpleNamespace(db_path=db)))
    assert res.success and "10 clientes" in res.reply_text
    brain = SecondBrain(brain_path(db), embedder=lambda text: None)
    assert brain.get_meta(routines._REVIEW_KEY)
    brain.close()


# ── orb memory feed ──
def test_orb_memory_feed(tmp_path):
    path = tmp_path / "feed.json"
    for i in range(15):
        orb_memory.note("lembrou", f"fato {i}", path=path)
    orb_memory.note("lembrou", "fato 3", path=path)
    items = orb_memory.read_feed(path)
    assert len(items) == orb_memory.MAX_ITEMS
    assert items[-1]["text"] == "fato 3"
    assert sum(1 for i in items if i["text"] == "fato 3") == 1
    assert json.loads(path.read_text())
