"""Qerycel workspace, ownership, onboarding and lifetime guest allowance."""
import pytest
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient

from app.api.routes.pages import greeting, safe_next
from app.core.config import get_settings
from app.core.db import get_engine
from app.domain.models import Message, User
from app.main import app
from sqlalchemy import select
from sqlalchemy.orm import Session
from tests.test_accounts import mail, new_user, signup  # noqa: F401
from tests.test_ml import say


@pytest.mark.parametrize("hour,expected", [(0,"morning"), (11,"morning"), (12,"afternoon"), (16,"afternoon"), (17,"evening"), (23,"evening")])
def test_greeting(hour, expected):
    assert greeting("  Chetan Sharma ", hour) == f"Good {expected}, Chetan."
    assert greeting("chetan Sharma", hour) == f"Good {expected}, Chetan."
    assert greeting("", hour) == f"Good {expected}."
    assert greeting(None, hour) == f"Good {expected}."


def test_workspace_only_for_account_and_empty_examples(client, mail):
    guest = BeautifulSoup(client.get("/").text, "html.parser")
    assert guest.body["data-account"] == "guest" and guest.select_one(".h-works")
    assert not guest.select_one("#workspace-greeting")
    assert signup(client, n=81).status_code == 200
    member = BeautifulSoup(client.get("/").text, "html.parser")
    assert member.body["data-account"] == "member"
    assert member.select_one("#workspace-greeting")["data-first-name"] == "Asha"
    assert not member.select_one(".h-works") and not member.select_one(".cta-band")
    assert len(member.select("[data-example-prompt]")) == 3
    assert member.select_one(".composer-shell #composer")
    assert member.select_one(".composer-shell #brains")
    assert member.select_one(".workspace-brand").get_text(strip=True) == "QerycelQuery and cell intelligence"
    assert not member.select("[data-chat-id]")
    with Session(get_engine()) as db:
        u = db.scalar(select(User).where(User.email == "asha81@example.com"))
        u.full_name = ""
        db.commit()
    assert "Good " in BeautifulSoup(client.get("/").text, "html.parser").select_one("#workspace-greeting").text
    assert "Asha" not in client.get("/").text
    client.post("/api/account/logout")
    assert 'data-account="guest"' in client.get("/").text


def test_guest_limit_finishes_eighth_answer_and_survives_new_chat(client, mail, ml_mode, monkeypatch):
    monkeypatch.setattr(get_settings(), "guest_message_limit", 8)
    first = client.post("/api/message", json={"text":"ERROR 1062 Duplicate entry when saving the form"})
    assert first.status_code == 200
    assert first.json()["guest_remaining"] == 7
    for i in range(2,9):
        result = client.post("/api/message", json={"text":"Why is my Excel total wrong?"})
        assert result.status_code == 200 and result.json()["reply"]
        assert result.json()["guest_remaining"] == 8-i
    before = client.get("/api/state").json()
    assert before["guest_remaining"] == 0 and len(before["messages"]) == 16
    client.post("/api/new-chat")
    denied = client.post("/api/message", json={"text":"Another question"})
    assert denied.status_code == 429 and denied.json()["guest_remaining"] == 0
    assert signup(client, n=82).status_code == 200
    assert client.get("/api/state").json()["guest_remaining"] is None
    assert client.post("/api/message", json={"text":"What is a LEFT JOIN?"}).status_code == 200


def test_login_adopts_guest_and_other_account_cannot_read_it(client, mail, ml_mode):
    assert signup(client, n=83).status_code == 200
    client.post("/api/account/logout")
    first = say(client, "My Excel total is wrong")["goal"]["id"]
    guest_id = client.cookies.get("ge_vid")
    assert client.get("/api/state").json()["guest_problem"] == "My Excel total is wrong"
    assert client.post("/api/account/login", json={"login":"asha83", "password":"pink-river-42x"}).status_code == 200
    assert client.get(f"/api/goals/{first}").status_code == 200
    with TestClient(app) as other:
        other.cookies.set("ge_vid", guest_id)
        assert other.get(f"/api/goals/{first}").status_code == 404
        assert signup(other, n=84).status_code == 200
        assert other.get(f"/api/goals/{first}").status_code == 404
        assert not BeautifulSoup(other.get("/").text, "html.parser").select("[data-chat-id]")


def test_recent_chats_are_newest_first_and_own(client, mail, ml_mode):
    assert signup(client, n=85).status_code == 200
    ids = []
    for prompt in ("ERROR 1062 Duplicate entry when saving the form", "My Excel total is wrong", "What is a LEFT JOIN?", "VLOOKUP shows #N/A for some rows"):
        client.post("/api/new-chat")
        ids.append(say(client, prompt)["goal"]["id"])
    page = BeautifulSoup(client.get("/").text, "html.parser")
    assert [int(a["data-chat-id"]) for a in page.select("[data-chat-id]")] == list(reversed(ids[-3:]))
    assert [a.select_one(".recent-label").get_text(strip=True) for a in page.select("[data-chat-id]")] == ["VLOOKUP shows #N/A for some rows", "What is a LEFT JOIN?", "My Excel total is wrong"]
    client.cookies.clear()
    assert signup(client, n=86).status_code == 200
    assert not BeautifulSoup(client.get("/").text, "html.parser").select("[data-chat-id]")


@pytest.mark.parametrize("value", ["https://evil.example", "//evil.example", "/\\evil.example", "/%2Fevil.example", "javascript:alert(1)", "/admin"])
def test_unsafe_next_is_rejected(client, value):
    assert safe_next(value) == "/"
    page = BeautifulSoup(client.get("/login", params={"next": value}).text, "html.parser")
    assert page.body["data-next"] == "/"


@pytest.mark.parametrize("path", ["/login", "/signup"])
def test_auth_page_seeds_only_own_guest_problem(client, path):
    # Authentication forms no longer need to fetch the full chat state before opening.
    initial = client.get(path)
    assert initial.status_code == 200
    assert BeautifulSoup(initial.text, "html.parser").body["data-guest-problem"] == ""
    visitor = client.cookies.get("ge_vid")
    problem = 'Why does the query contain "quotes" and <script> tags?'
    with Session(get_engine()) as db:
        db.add_all([Message(visitor_id=visitor, role="user", text=problem),
                    Message(visitor_id="different-visitor", role="user", text="Private other chat")])
        db.commit()
    response = client.get(path, params={"next": "/?resume=1"})
    page = BeautifulSoup(response.text, "html.parser")
    assert page.body["data-auth-view"] == path[1:]
    assert page.body["data-guest-problem"] == problem
    assert page.body["data-next"] == "/?resume=1"
    assert page.select_one(".auth-loading[role=status]")
    assert "Private other chat" not in response.text
    assert "no-store" in response.headers["cache-control"]
    with TestClient(app) as other:
        assert BeautifulSoup(other.get(path).text, "html.parser").body["data-guest-problem"] == ""


def test_terms_validation_csrf_and_real_links(client, mail):
    assert client.get("/terms").status_code == client.get("/privacy").status_code == 200
    r = signup(client, n=87, terms_accepted=False)
    assert r.status_code == 400 and r.json()["field"] == "terms_accepted"
    r = client.post("/api/account/signup", json=new_user(n=87), headers={"Origin":"https://unrelated.example"})
    assert r.status_code == 403
    assert signup(client, n=87).status_code == 200
    assert client.post("/api/account/verify", json={"code":mail.last_code("asha87@example.com")}).json()["user"]["email_verified"]


def test_real_classification_not_fake(client, ml_mode, monkeypatch):
    monkeypatch.setenv("EXPOSE_INTERNALS", "0")
    result = say(client, "ERROR 1062 Duplicate entry when saving the form")
    assert result["reply"]
    c = result.get("classification")
    assert c and 0 <= c["confidence"] <= 1 and c["label"]
    from app.domain.models import Message
    with Session(get_engine()) as db:
        m = db.scalar(select(Message).where(Message.role == "user").order_by(Message.id.desc()).limit(1))
        assert m.intent and m.confidence is not None
        assert c == {"label": m.intent.replace("_"," "), "confidence": m.confidence}


def test_solution_workspace_reuses_the_existing_chat_and_agent_controls(client, mail):
    for signed_in in (False, True):
        if signed_in:
            assert signup(client, n=89).status_code == 200
        page = BeautifulSoup(client.get("/").text, "html.parser")
        assert page.select_one('.stage[data-pane="conversation"]')
        assert page.select_one("#conversation-panel #thread")
        assert page.select_one("#conversation-panel #conversation-dock")
        assert [b["data-workspace-view"] for b in page.select("[data-workspace-view]")] == [
            "solution", "logic"
        ]
        assert page.select_one('#machine[data-view="solution"] #answer-details #answers')
        assert page.select_one("#answer-details-label").has_attr("hidden")
        assert page.select_one("#machine #agents")
        assert page.select_one("#machine #workspace-logic").has_attr("hidden")
        assert len(page.select("#composer")) == len(page.select("#options")) == 1
        assert {b["aria-controls"] for b in page.select("[data-pane-button]")} == {
            "conversation-panel", "machine"
        }
        assert bool(page.select_one(".h-works")) != signed_in
