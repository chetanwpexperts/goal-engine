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
    state = client.get("/api/state").json()
    assert all("at" in m for m in state["messages"])
