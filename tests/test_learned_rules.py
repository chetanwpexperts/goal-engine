"""Rules the local model drafted and the engines proved (tools/knowledge/harvest.py): each one must find its own broken
query, not its fixed one, and never fire on hundreds of valid generated queries. A bad rule fails here, before deploy."""

import json
import random
import re
import sqlite3

import pytest
from pathlib import Path

from app.products.dbaba import sqlcorrect
from tests.fuzz import db as dbfuzz

RULES = json.loads((Path(__file__).parents[1] / "app" / "knowledge" / "sql_rules" / "learned.json").read_text())


def _valid():
    out = []
    for seed in range(1, 300):
        schema, rnd = dbfuzz.make_schema(seed), random.Random(seed)
        out += [dbfuzz.make_query(schema, rnd)[0] for _ in range(3)]
    return out


def test_every_learned_rule_is_proved_and_its_pattern_is_safe():
    valid = _valid()
    for r in RULES:
        assert r["engines"] and r["bad_sql"] and r["fixed_sql"], r.get("id")
        assert all(k in ("mysql", "mariadb", "postgres") for k in r["engines"]), r["id"]
        if r.get("detect"):
            rx = re.compile(r["detect"], re.I | re.S)
            assert rx.search(r["bad_sql"]) and not rx.search(r["fixed_sql"]), r["id"]
            hits = [v for v in valid if rx.search(v)]
            assert not hits, (r["id"], r["title"], hits[:2])


def test_a_learned_rule_shows_up_in_the_check(monkeypatch):
    rule = {"title": "Aggregate in WHERE", "why": "WHERE runs before grouping.", "fix": "Put it in HAVING.",
            "detect": r"where[^;]*\b(sum|count|avg|min|max)\s*\(", "fixed_sql": "SELECT 1",
            "engines": {"mysql": {"code": 1111, "message": "Invalid use of group function"}, "mariadb": {"code": 1111, "message": "Invalid use of group function"},
                        "postgres": {"code": "42803", "message": "aggregate functions are not allowed in WHERE"}}}
    monkeypatch.setattr(sqlcorrect, "_LEARNED", [{**rule, "_rx": re.compile(rule["detect"], re.I | re.S)}])
    r = sqlcorrect.check("SELECT o.customer_id FROM orders o WHERE SUM(o.total) > 100 GROUP BY o.customer_id")
    f = next(x for x in r["findings"] if x["topic"] == "learned")
    assert f["kind"] == "error" and "Invalid use of group function" in f["title_en"] and "PostgreSQL error 42803" in f["fix_en"]


# Every previously eligible rule was audited. An ordinary commented SQL statement
# is valid even when the comment contains a broken example; the raw matcher fired
# on every one of these patterns. Preserve the evidence and the exact 57 IDs.
AUDITED = (
    'cdcf4084e4e2', '150a23fd8847', '53581cfe5839', '698070449b14', '705ef3dbcba8',
    'e5b0a034a9f8', '95c3bc04bff3', 'b6541e5b790d', 'aa252b4f7e21', 'edfee9aede71',
    '4db0612317db', '7ed5a4f66ac7', 'fd345bcdf438', '649e92ce4d5f', '0c31ffb8e3f9',
    '860539b7ed3a', '6f796decdd60', '2fb347cd804d', 'b0af91f58cf0', '2b693e4d2dab',
    '8f3d729e7d01', '14d8eccfa6d8', 'eb1e647d26dc', '0629c774c86a', 'f3c75fe1767a',
    '52073ac3967b', '0a94fe7a0dbd', '9fd22eb4aa7f', 'f91ed3848dd9', '544b7d1efe58',
    '68f4ac91cfd0', '3a86192d0233', '0f9422454baa', 'a7a023bfbe43', '54dbde75cc5a',
    '5cae605c97bd', '9e843f62ca21', '3d204e5dd311', '64dfb9f95446', '57384a8697c3',
    '12a3e817717c', 'a6a971756607', 'c70e91abf48f', '1474e505855b', 'fea8835c7937',
    '1e0962f85eff', '1f582638f32f', 'd6eb6c2ea0f3', 'bd2f9cdbe55b', 'd67a34956c80',
    'babf9217119f', 'aeda4bd3074e', '605356d73916', '7954eafacdb1', 'ccdeaa8d6b95',
    '7164fe90731d', '17d29d578125',
)


@pytest.mark.parametrize("rule_id", AUDITED)
def test_audited_rule_does_not_flag_valid_commented_sql(rule_id, monkeypatch):
    rule = next(r for r in RULES if r["id"] == rule_id)
    query = "SELECT id FROM customers\n/* " + rule["bad_sql"] + " */"
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE customers (id integer)")
        db.execute("INSERT INTO customers VALUES (1)")
        assert db.execute(query).fetchall() == [(1,)]
    assert re.search(rule["detect"], query, re.I | re.S), rule_id
    assert rule["disabled"] is True and rule["disabled_reason"]
    assert rule_id not in {r["id"] for r in sqlcorrect.learned_rules()}
    assert not any(f["topic"] == "learned" for f in sqlcorrect.check(query)["findings"])
    # Prove this was a real false finding, not just a regex match that never reached the checker.
    monkeypatch.setattr(sqlcorrect, "_LEARNED", [{**rule, "_rx": re.compile(rule["detect"], re.I | re.S)}])
    assert any(f["topic"] == "learned" for f in sqlcorrect.check(query)["findings"])


@pytest.mark.parametrize("rule_id,engine,query", [
    ("64dfb9f95446", "mysql", "SELECT address FROM customers"),
    ("a6a971756607", "mysql", "SELECT DISTINCT city FROM customers LIMIT 10"),
    ("fd345bcdf438", "mysql", "SELECT (id) FROM customers"),
    ("150a23fd8847", "postgresql", "SELECT * FROM ROWS FROM (generate_series(1,3),generate_series(1,2))"),
    ("bd2f9cdbe55b", "postgresql", "SELECT id FROM users WHERE active IS TRUE"),
])
def test_specific_valid_sql_counterexamples(rule_id, engine, query):
    rule = next(r for r in RULES if r["id"] == rule_id)
    assert re.search(rule["detect"], query, re.I | re.S)
    assert rule["disabled"]
    assert not any(f["topic"] == "learned" for f in sqlcorrect.check(query, engine=engine)["findings"])
