"""A pasted query with several problems gets all of them dealt with in one corrected query (app/products/dbaba/sqlwhole.py):
a comma-joined table with only an unrelated IN (SELECT ...) beside it is still a cartesian product and is joined; an IN
(SELECT key FROM t ...) on a table already joined on that key becomes a condition on the joined row; an OFFSET after a
random order is dropped; SELECT * across a join lists columns; and what a query alone can't fix (a random sort, a
pattern that starts with %) is said, never silently kept. Queries are my own, on xl_ tables; the lab part runs the
rewrite and the original on real databases and compares the rows."""

import pytest

from app.products.dbaba import sqlcorrect
from app.products.shared import core


def _topics(res, applied=None):
    return {f["topic"] for f in res["findings"] if applied is None or f.get("applied") is applied}


MESSY = """SELECT *
FROM xl_tickets t, xl_agents a
WHERE t.opened_on >= '2026-03-01'
  AND a.team = 'night'
  AND t.agent_id IN (SELECT id FROM xl_agents WHERE active = 1)
ORDER BY RAND()
LIMIT 5000, 10;"""


def test_every_problem_is_dealt_with_in_one_query():
    res = sqlcorrect.check(MESSY, engine="mysql")
    q = res["corrected"]
    assert "cartesian" in _topics(res, True)
    assert "JOIN xl_agents a ON t.agent_id = a.id" in q
    assert "IN (SELECT" not in q and "a.active = 1" in q            # the second read of xl_agents is gone
    assert "LIMIT 10" in q and "5000" not in q                       # the offset after a random order is dropped
    assert q.startswith("SELECT t.*, a.team")                        # no SELECT * across the join
    assert "random_sort" in _topics(res, False)                      # said, with how, not hidden


def test_the_reply_names_what_it_left_and_why():
    text = core.correctness_text({"correct": sqlcorrect.check(MESSY, engine="mysql")}, False)
    assert "Not changed, because the query alone can't fix these" in text
    assert "ORDER BY RAND()" in text


def test_a_correlated_sub_select_may_be_the_link_so_no_cartesian_is_claimed():
    q = """SELECT t.id, a.name FROM xl_tickets t, xl_agents a
WHERE EXISTS (SELECT 1 FROM xl_shifts s WHERE s.agent_id = a.id AND s.ticket_id = t.id);"""
    assert "cartesian" not in _topics(sqlcorrect.check(q, engine="mysql"))


def test_a_bare_column_in_the_sub_select_may_be_the_outer_one():
    q = """SELECT t.id, a.name FROM xl_tickets t, xl_agents a
WHERE t.agent_id IN (SELECT id FROM xl_agents WHERE id = agent_id);"""
    assert "cartesian" not in _topics(sqlcorrect.check(q, engine="mysql"))


def test_random_offset_in_postgres_words():
    q = "SELECT id, title FROM xl_tickets ORDER BY random() LIMIT 25 OFFSET 900;"
    res = sqlcorrect.check(q, engine="postgresql")
    assert "OFFSET" not in res["corrected"].upper() and "LIMIT 25" in res["corrected"]


def test_a_random_sort_alone_is_said_and_kept():
    q = "SELECT id, title FROM xl_tickets WHERE status = 'open' ORDER BY RAND() LIMIT 3;"
    res = sqlcorrect.check(q, engine="mysql")
    assert "random_sort" in _topics(res, False)
    assert "RAND()" in (res.get("corrected") or q)


@pytest.mark.parametrize("engine, said", [("mysql", "SUBSTRING_INDEX(mail, '@', -1)"), ("postgresql", "split_part(mail, '@', 2)")])
def test_a_suffix_match_gets_the_index_that_serves_it(engine, said):
    q = "SELECT id FROM xl_agents WHERE mail LIKE '%@example.org';"
    res = sqlcorrect.check(q, engine=engine)
    f = next(f for f in res["findings"] if f["topic"] == "leading_wildcard")
    assert f["applied"] is False and said in f["fix_en"]


def test_a_contains_match_gets_full_text_or_trigram():
    q = "SELECT id FROM xl_tickets WHERE title LIKE '%printer%';"
    f = next(f for f in sqlcorrect.check(q, engine="postgresql")["findings"] if f["topic"] == "leading_wildcard")
    assert "pg_trgm" in f["fix_en"]


def test_the_in_on_a_joined_table_is_left_alone_when_the_key_differs():
    q = """SELECT t.id, a.name FROM xl_tickets t JOIN xl_agents a ON a.id = t.agent_id
WHERE t.reviewer_id IN (SELECT id FROM xl_agents WHERE active = 1);"""
    res = sqlcorrect.check(q, engine="mysql")
    assert "IN (SELECT" in (res.get("corrected") or q)


def test_not_in_is_never_folded():
    q = """SELECT t.id, a.name FROM xl_tickets t JOIN xl_agents a ON t.agent_id = a.id
WHERE t.agent_id NOT IN (SELECT id FROM xl_agents WHERE active = 0);"""
    res = sqlcorrect.check(q, engine="mysql")
    assert "a.active" not in (res.get("corrected") or q)          # never moved onto the joined row


# ---------------------------------------------------------------- the lab: the rewrite returns the same rows
@pytest.fixture(params=["my", "pg"])
def lab(request):
    from tests.practice.expert.test_expert_lab import Lab

    try:
        lb = Lab(request.param)
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"database not running here: {exc}")
    yield lb
    lb.close()


def test_the_rewrite_returns_the_same_rows_on_the_lab(lab):
    lab.table("xl_agents", "id INT PRIMARY KEY, team VARCHAR(10), active INT, mail VARCHAR(40)")
    lab.table("xl_tickets", "id INT PRIMARY KEY, agent_id INT, opened_on DATE, title VARCHAR(30)")
    for i, (team, act) in enumerate([("night", 1), ("night", 0), ("day", 1), ("night", None)], 1):
        lab.e.run(f"INSERT INTO xl_agents VALUES ({i}, '{team}', {'NULL' if act is None else act}, 'a{i}@x.org')")
    for i in range(1, 13):
        lab.e.run(f"INSERT INTO xl_tickets VALUES ({i}, {(i % 5) or 'NULL'}, '2026-0{1 + i % 6}-10', 't{i}')")
    lab.e.commit()
    plain = MESSY.replace("ORDER BY RAND()\nLIMIT 5000, 10;", "")      # the same rows, before the random pick
    linked = plain.replace("WHERE t.opened_on", "WHERE t.agent_id = a.id AND t.opened_on")
    fixed = sqlcorrect.check(plain, engine="postgresql" if lab.label == "postgresql" else "mysql")["corrected"]
    assert "IN (SELECT" not in fixed

    def ids(sql):
        return sorted(tuple(r[:2]) for r in lab.e.run(sql.rstrip().rstrip(";")))
    assert ids(fixed) == ids(linked) and ids(fixed)


def test_a_like_in_the_select_list_is_not_a_slow_filter():
    q = """SELECT t.id, MAX(CASE WHEN t.title LIKE '%urgent%' THEN 1 END) AS hot
FROM xl_tickets t WHERE t.opened_on >= '2026-03-01' GROUP BY t.id;"""
    assert "leading_wildcard" not in _topics(sqlcorrect.check(q, engine="mysql"))


def test_a_join_that_only_gets_faster_keeps_its_columns():
    q = """SELECT * FROM xl_tickets t JOIN xl_agents a ON a.id = t.agent_id
WHERE t.opened_on >= '2026-03-01' AND t.agent_id IN (SELECT id FROM xl_agents WHERE active = 1);"""
    res = sqlcorrect.check(q, engine="mysql")
    assert (res.get("corrected") or q).lstrip().upper().startswith("SELECT *")   # same rows, same columns
