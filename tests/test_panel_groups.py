"""Your goals and Your agents group what shares a name: one SQL Query Checker working on two problems shows once, and
each problem carries a line that tells it apart (what the person pasted)."""

from app.data import goals as goal_data
from tests.test_ml import say

Q1 = "SELECT m.id, COUNT(*) FROM xl_members m JOIN xl_bills b ON b.member_id = m.id GROUP BY m.id"
Q2 = "SELECT * FROM xl_parcels WHERE YEAR(sent_at) = 2025 AND fee > 800"


def test_same_titled_goals_and_agents_carry_what_each_was_about(client, ml_mode):
    say(client, "I have a query I need to fix this can you help me?")
    say(client, Q1)
    client.post("/api/new-chat")
    say(client, Q2)

    goals = client.get("/api/state").json()["goals"]
    assert len(goals) == 2 and goals[0]["title"] == goals[1]["title"]       # the case the panel groups
    assert sorted(g["hint"][:30] for g in goals) == sorted([Q1[:30], Q2[:30]])   # each says which query, the first line
    agents = client.get("/api/agents").json()["agents"]
    assert len(agents) == 2 and agents[0]["name"] == agents[1]["name"]
    assert sorted(a["goal_hint"][:30] for a in agents) == sorted([Q1[:30], Q2[:30]])
    assert all(len(a["goal_hint"]) <= 90 for a in agents)


def test_the_hint_prefers_the_message_with_the_query_and_fits_one_line(fresh_db):
    from sqlalchemy.orm import Session

    from app.core.db import get_engine
    from app.domain.models import Goal, Message

    with Session(get_engine()) as db_session:
        g = Goal(visitor_id="v1", title="Fix or speed up a SQL query", original_request="help", status="active")
        db_session.add(g)
        db_session.flush()
        for text in ("I have a query I need to fix this can you help me?", "SELECT *\n  FROM orders o,\n users u" + " x" * 60,
                     "thanks"):
            db_session.add(Message(visitor_id="v1", goal_id=g.id, role="user", text=text))
        db_session.add(Message(visitor_id="v2", goal_id=g.id, role="user", text="SELECT secret FROM other"))
        db_session.flush()
        hint = goal_data.goal_hints(db_session, "v1", [g.id])[g.id]
        assert hint.startswith("SELECT * FROM orders o, users u") and "\n" not in hint and len(hint) <= 90
        assert goal_data.goal_hints(db_session, "v1", []) == {}
        db_session.rollback()
