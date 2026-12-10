"""Second brain: persistence, dedup, history, deletion, privacy, local page."""

import json
import threading
import urllib.error
import urllib.request
from types import SimpleNamespace

import pytest

from jarvis.second_brain import learn
from jarvis.second_brain.store import SecondBrain, context_for
from jarvis.second_brain.web import make_server
from jarvis.tools.builtin import memory_tools


@pytest.fixture(autouse=True)
def _no_ollama(monkeypatch):
    """Keyword search only: tests never depend on a running model server."""
    monkeypatch.setattr("jarvis.second_brain.store.ollama_embed", lambda text: None)
    monkeypatch.setattr(SecondBrain.__init__, "__defaults__", (lambda text: None,))


@pytest.fixture
def brain(tmp_path):
    b = SecondBrain(str(tmp_path / "jarvis_memory.db"))
    yield b
    b.close()


def test_memory_persists_after_reopening(tmp_path):
    path = str(tmp_path / "m.db")
    first = SecondBrain(path)
    first.add("Gosta de ficção científica", "INTERESTS", source="teste")
    first.close()
    again = SecondBrain(path)
    assert [m.content for m in again.list("INTERESTS")] == ["Gosta de ficção científica"]
    again.close()


def test_same_fact_is_stored_once(brain):
    brain.add("Mora em Recife", source="teste")
    _, outcome = brain.add("mora em recife.", source="teste")
    assert outcome == "duplicate"
    assert len(brain.list()) == 1


def test_replacing_keeps_history(brain):
    old, _ = brain.add("Mora em Recife", source="teste")
    new, outcome = brain.add("Mora em Lisboa", source="teste", replaces_id=old.id)
    assert outcome == "updated"
    assert [m.content for m in brain.list()] == [new.content]
    assert brain.get(old.id).status == "historical"


def test_delete_removes_old_versions_too(brain):
    old, _ = brain.add("Mora em Recife", source="teste")
    new, _ = brain.add("Mora em Lisboa", source="teste", replaces_id=old.id)
    brain.remove(new.id)
    assert brain.export() == []


def test_secrets_are_refused(brain):
    memory, outcome = brain.add("meu email é alguem@example.com", source="teste")
    assert memory is None and outcome == "secret"


def test_context_has_relevant_and_important_only(brain):
    brain.add("Quer morar fora do Brasil", "GOALS", source="teste", importance="high")
    brain.add("Programa em Python", "PROFESSIONAL", source="teste")
    brain.add("Gosta de pizza", "INTERESTS", source="teste")
    block = context_for(brain, "me ajuda com Python")
    assert "Python" in block and "morar fora" in block and "pizza" not in block


def test_backup_and_restore(brain):
    brain.add("Gosta de café", source="teste")
    saved = brain.backup()
    brain.remove(brain.list()[0].id)
    brain.restore(saved)
    assert [m.content for m in brain.list()] == ["Gosta de café"]


def test_learning_skips_sensitive_and_does_not_override_confirmed(brain, monkeypatch):
    old, _ = brain.add("Trabalha como programador", "PROFESSIONAL", source="teste")
    answer = json.dumps([
        {"content": "Tem uma doença", "category": "PROFILE", "sensitive": True},
        {"content": "Sem marcação", "category": "PROFILE"},
        {"content": "Trabalha como designer", "category": "PROFESSIONAL",
         "sensitive": False, "replaces": old.id},
        {"content": "Gosta de anime", "category": "INTERESTS", "sensitive": False},
    ])
    monkeypatch.setattr(learn, "get_llm_backend",
                        lambda cfg: SimpleNamespace(direct=lambda *a, **k: answer))
    stored = learn.learn_from_chunks(
        brain, ["User: eu gosto de anime"], SimpleNamespace(llm_chat_model="x"))
    assert stored == ["Trabalha como designer", "Gosta de anime"]
    assert brain.get(old.id).status == "current"
    assert [m.content for m in brain.list(statuses=("suggested",))] == ["Trabalha como designer"]


def test_voice_delete_needs_a_later_yes(tmp_path):
    cfg = SimpleNamespace(db_path=str(tmp_path / "jarvis.db"))

    def run(tool, args, said):
        return tool.run(args, SimpleNamespace(cfg=cfg, original_prompt=said, db=None,
                                              user_print=lambda *_: None))

    run(memory_tools.RememberFactTool(), {"fact": "Gosta de jazz", "category": "INTERESTS"}, "x")
    forget = memory_tools.ForgetMemoryTool()
    run(forget, {"query": "jazz"}, "esquece que eu gosto de jazz")
    assert not run(forget, {"confirm": True}, "esquece que eu gosto de jazz").success
    assert not run(forget, {"confirm": True}, "não").success
    assert run(forget, {"confirm": True}, "sim, pode apagar").success
    recalled = run(memory_tools.RecallMemoryTool(), {"query": "jazz"}, "o que sabe?")
    assert "Nothing in memory" in recalled.reply_text


def test_page_blocks_other_sites(tmp_path):
    server = make_server(str(tmp_path / "jarvis.db"), port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    def status(path, data=None, headers=None):
        request = urllib.request.Request(base + path, data=data, headers=headers or {})
        try:
            with urllib.request.urlopen(request) as response:
                return response.status
        except urllib.error.HTTPError as error:
            return error.code

    body = json.dumps({"content": "Gosta de chá"}).encode()
    try:
        assert status("/") == 200
        assert status("/api/memories", headers={"Host": "evil.example"}) == 403
        assert status("/api/add", body) == 403
        assert status("/api/add", body, {"X-Jarvis-Brain": "1"}) == 200
    finally:
        server.shutdown()
        server.server_close()
