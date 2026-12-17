"""Theory round 2: answers that now carry the facts a DBA would give, three new lessons, long docs-style questions without a
question word up front, and what real MySQL 8 does differently from MariaDB."""

import pytest

from app.products.dbaba.dbknow import concepts as K

C = {c["id"]: c for c in K.concepts()}


def _hit(text):
    m = K.match(text)
    return m and m["concept"] and m["concept"]["id"]


@pytest.mark.parametrize("cid,facts", [
    ("delete_truncate_drop", ["commit at once", "RESTART IDENTITY"]),
    ("rank_functions", ["1, 1, 3", "1, 1, 2"]),
    ("lag_lead", ["NULL"]),
    ("recursive_cte", ["anchor", "UNION ALL"]),
    ("fk_index", ["scan the whole child table"]),
    ("clustered_index", ["ctid", "write amplification"]),
    ("mvcc", ["purge", "VACUUM"]),
    ("isolation_levels", ["phantom", "next-key", "gap lock"]),
    ("uuid_vs_auto_increment", ["split", "UUIDv7"]),
    ("upsert", ["AS new", "8.0.20"]),
    ("quote_names", ["PIPES_AS_CONCAT"]),
    ("composite_index", ["leftmost"]),
    ("btree_vs_hash", ["BRIN", "GIN"]),
    ("group_by_vs_window", ["HAVING, then window"]),
    ("rand_twice", ["NO_MERGE"]),
    ("is_column_nullable", ["capitals"]),
])
def test_answers_carry_the_key_facts(cid, facts):
    for f in facts:
        assert f.lower() in C[cid]["answer"]["en"].lower(), (cid, f)


@pytest.mark.parametrize("text,cid", [
    ("what is the difference between json and jsonb in postgres", "json_vs_jsonb"),
    ("what is the default port of mysql", "default_ports_engines"),
    ("can i use row_number inside a sum over window", "window_nesting"),
    ("In a query containing both GROUP BY and a window function, which one is evaluated first in the logical processing order",
     "group_by_vs_window"),
])
def test_new_lessons_and_long_questions_route(text, cid):
    assert _hit(text) == cid


@pytest.mark.parametrize("text", [
    "check this table design for postgres: CREATE TABLE payments (id INT PRIMARY KEY, amount REAL) and tell me what is wrong",
    "We have an orders table with 20 million rows and our report query takes a minute to run on the dashboard page",
])
def test_long_text_about_their_own_work_is_no_lesson(text):
    assert _hit(text) is None
