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


def _stub_words(texts, lang="en"):
    """Run app.js's own sayOf / gistOf / waitsOnYou (the marker left in the chat for an answer shown on the right) in node."""
    import json
    import re
    import subprocess
    from pathlib import Path

    js = (Path(__file__).resolve().parents[1] / "app" / "static" / "app.js").read_text(encoding="utf-8")
    src = re.search(r"  function sayOf\(box\) \{.*?\n  function stubFor\(", js, re.S).group(0)[:-len("  function stubFor(")]
    prog = (f"const lastLang = {json.dumps(lang)};\n{src}\n"
            "const box = (t) => ({ querySelector: () => ({ textContent: t }), textContent: t });\n"
            f"const out = {json.dumps(texts)}.map((t) => [gistOf(box(t)), waitsOnYou(box(t))]);\n"
            "process.stdout.write(JSON.stringify(out));")
    return json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True, timeout=30).stdout)


def test_the_chat_marker_says_what_the_answer_did_in_plain_words():
    fixed = ("Fixed 1 mistake:\n- users u is listed with a comma but never tied to o\nAlso improved:\n- YEAR() on a column\n"
             "- OFFSET 100000 reads 100,000 rows\n- SELECT * across a join\nNot changed, because:\n- ORDER BY RAND()\n\nCorrected query:")
    out = _stub_words([
        "Here's what I'll do: SQL Query Checker. I just need one thing: the SQL query.",
        "1 to check:\n1. WHERE on p.Status cancels the LEFT JOIN",
        fixed,
        "Here's what I'll do: Excel Report. Shall I start? Tap Start or type \"yes\".",
    ])
    assert out[0] == ["SQL query needed", True]                       # it waits on the person: say for what
    assert out[1] == ["1 thing to check", False]                      # no bare "1 to check:"
    assert out[2] == ["Fixed 1 mistake, improved 3 more", False]
    assert out[3][1] is True and out[3][0].startswith("Excel Report")
    assert all(not g.endswith(":") for g, _w in out)


def test_premium_preview_keeps_actionable_summary_and_readable_details():
    """The richer card preview should keep the original summary without copying SQL code."""
    import json
    import re
    import subprocess
    from pathlib import Path

    js = (Path(__file__).resolve().parents[1] / "app" / "static" / "app.js").read_text(encoding="utf-8")
    src = re.search(r"  function sayOf\(box\) \{.*?\n  function stubFor\(", js, re.S).group(0)[:-len("  function stubFor(")]
    prog = r"""
const lastLang = "en";
""" + src + r"""
const item = (textContent, kind = "p", children = []) => ({
    textContent, children, classList: { contains: (name) => name === kind },
    matches: (name) => name === kind
});
const box = (children, busy = false) => ({
    getAttribute: (name) => name === "aria-busy" && busy ? "true" : null,
    querySelector: () => ({ children, textContent: children.map(n => n.textContent).join("\n") })
});
const out = [
    previewOf(box([item("Here's what I'll do: SQL Query Checker. I just need one thing: the SQL query.")])),
    previewOf(box([item("1 to check:"), item("WHERE cancels the LEFT JOIN")])),
    previewOf(box([item("Fixed 1 mistake:"), item("", "ul", [item("untied join")]),
        item("Also improved:"), item("", "ul", [item("YEAR() on a column"), item("SELECT *")]),
        item("SELECT secret", "code")])),
    previewOf(box([item("A detailed explanation ".repeat(40))])),
    previewOf(box([], true))
];
process.stdout.write(JSON.stringify(out));
"""
    out = json.loads(subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True, timeout=30).stdout)
    assert out[0] == "SQL query needed"
    assert out[1] == "1 thing to check\nWHERE cancels the LEFT JOIN"
    assert out[2].startswith("Fixed 1 mistake, improved 2 more\n• untied join")
    assert "shown in the workspace" in out[2] and "SELECT secret" not in out[2]
    assert len(out[3]) <= 360 and out[3].endswith("…")
    assert out[4] == "Understanding · Checking · Solving"
