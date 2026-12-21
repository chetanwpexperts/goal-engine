"""A chat opened again: each answer can show its own check in the side panel while scrolling (app/static/app.js agentsAsOf).
The server gives every message its time and every agent when it was made, plus enough runs to cover earlier answers."""
from tests.test_ml import say


def test_reopened_chat_has_times_for_each_answer(client, ml_mode):
    r = say(client, "SELECT * FROM users WHERE email = NULL", None)
    gid = r["goal"]["id"]
    say(client, "MySQL", gid)
    say(client, "SELECT name FROM orders o, users u", gid)
    g = client.get(f"/api/goals/{gid}").json()
    answers = [m for m in g["messages"] if m["role"] == "assistant"]
    assert all(m["at"] for m in answers)
    agent = g["agents"][0]
    assert agent["born"] <= answers[0]["at"]
    runs = agent["runs"]
    assert len(runs) == 2
    # each answer's own check is the newest run started before it
    first = [x for x in runs if x["started_at"] <= answers[1]["at"]]
    second = [x for x in runs if x["started_at"] <= answers[2]["at"]]
    assert len(first) == 1 and "NULL" in first[0]["summary"]
    assert len(second) == 2 and "users u" in second[0]["summary"]
    # Original SQL is bound to the review, not the agent's later mutable input.
    assert first[0]["result"]["reviewed_query"] == "SELECT * FROM users WHERE email = NULL"
    assert second[0]["result"]["reviewed_query"] == "SELECT name FROM orders o, users u"
    state = client.get("/api/state").json()
    assert all("at" in m for m in state["messages"])


def test_messages_left_answers_right():
    """Wide screens: the person's messages stay on the left, each answer moves to the right panel with its own cards,
    and a card never repeats a query the answer (or the person's message) already shows."""
    from pathlib import Path
    static = Path(__file__).resolve().parents[1] / "app" / "static"
    html = (static / "index.html").read_text(encoding="utf-8")
    js = (static / "app.js").read_text(encoding="utf-8")
    css = (static / "app.css").read_text(encoding="utf-8")
    assert 'id="answers"' in html and html.index('id="answers"') < html.index('id="agents"')
    for part in ("function place(", "function showAnswer(", "function dropRepeats(", "turn-stub"):
        assert part in js
    assert ".answers > .turn-machine.on" in css and ".agent .code.dup" in css
