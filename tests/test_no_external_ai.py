"""Production runtime (ENGINE_MODE=ml): DBaba and Sheetu answer with no outside AI model, even when an old AI key is
still in .env. Every route to an outside model, and every outbound network connection, fails the test if touched."""

import socket

import pytest

from app.ai import providers
from app.ai.router import AIRouter
from app.core.config import Settings
from app.main import app
from tests.make_docx import build
from tests.test_ml import say, say_sql
from tests.test_office_agent import ROWS, _upload, _xlsx


def test_ml_mode_builds_no_ai_provider_even_with_keys():
    s = Settings(engine_mode="ml", gemini_api_key="old-key", groq_api_key="old-key", ai_provider_order="gemini,groq")
    assert AIRouter.from_settings(s).providers == []


@pytest.fixture()
def no_outside_ai(monkeypatch, ml_mode):
    def refuse(*_a, **_k):
        raise AssertionError("an outside AI model was called")

    for cls in (providers.GeminiProvider, providers.GroqProvider):
        monkeypatch.setattr(cls, "complete_json", refuse)

    def no_network(*_a, **_k):
        raise AssertionError("outbound network connection attempted")

    monkeypatch.setattr(socket, "create_connection", no_network)
    monkeypatch.setattr(socket.socket, "connect", no_network)
    s = Settings(engine_mode="ml", gemini_api_key="old-key", groq_api_key="old-key")
    old = getattr(app.state, "router", None)
    app.state.router = AIRouter.from_settings(s)       # what production builds at start-up
    yield
    app.state.router = old


def _answered(r):
    assert r["reply"].strip()
    assert r.get("provider") not in ("gemini", "groq")


def test_dbaba_answers_without_outside_ai(client, no_outside_ai):
    _answered(say(client, "I get ERROR 1062 Duplicate entry when saving the form, why?"))
    _answered(say_sql(client, "SELECT customer_id, SUM(total) FROM orders WHERE SUM(total) > 100 GROUP BY customer_id",
                      engine="MySQL"))
    _answered(say(client, "mera query bahut slow chal rha hai, index hai phir bhi"))


def test_sheetu_spreadsheet_without_outside_ai(client, no_outside_ai):
    r = say(client, "meri excel sheet mein #REF! aa raha hai row delete karne ke baad")
    _answered(r)
    agent = next(a for a in r["agents"] if a.get("office"))
    f = _upload(client, agent["id"], _xlsx(ROWS, broken=True))
    assert f["status"] == "ready" and f["report"]["summary"]["broken_refs"] == 1


def test_sheetu_word_document_without_outside_ai(client, no_outside_ai, tmp_path):
    r = say(client, "is word document ki tables check karni hai")
    _answered(r)
    agent = next(a for a in r["agents"] if a.get("office"))
    path = tmp_path / "report.docx"
    build(str(path))
    f = _upload(client, agent["id"], path.read_bytes(), "report.docx")
    assert f["status"] == "ready" and f["report"]["kind"] == "docx"
