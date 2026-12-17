"""New chat keeps earlier chats: they stay in Your goals, the screen starts empty, the next message starts a new goal."""

from tests.test_ml import say


def test_new_chat_keeps_earlier_goals_and_starts_a_new_one(client, ml_mode):
    first = say(client, "ERROR 1062 Duplicate entry when saving the form")["goal"]
    vid = client.cookies.get("ge_vid")

    assert client.post("/api/new-chat").status_code == 200
    assert client.cookies.get("ge_vid") == vid                # same browser identity: nothing is thrown away

    state = client.get("/api/state").json()
    assert state["messages"] == [] and state["current"] is None        # the screen starts empty
    assert [g["id"] for g in state["goals"]] == [first["id"]]           # the earlier chat is still in Your goals

    second = say(client, "VLOOKUP shows #N/A for some rows")["goal"]
    assert second["id"] != first["id"]                                  # a new chat is a new goal

    state = client.get("/api/state").json()
    assert {g["id"] for g in state["goals"]} == {first["id"], second["id"]}
    assert state["messages"] and not any(m["goal_id"] == first["id"] for m in state["messages"])  # only the new chat is on screen
    assert client.get(f"/api/goals/{first['id']}").status_code == 200   # and the old one still opens


def test_a_forged_marker_is_ignored(client, ml_mode):
    say(client, "ERROR 1062 Duplicate entry when saving the form")
    client.cookies.set("ge_since", "999999.bad")
    state = client.get("/api/state").json()
    assert state["messages"] and state["current"] is not None


def test_small_talk_first_still_starts_a_new_goal(client, ml_mode):
    first = say(client, "ERROR 1062 Duplicate entry when saving the form")["goal"]
    client.post("/api/new-chat")
    say(client, "hi")
    r = say(client, "VLOOKUP shows #N/A for some rows")
    assert r["goal"] and r["goal"]["id"] != first["id"]
