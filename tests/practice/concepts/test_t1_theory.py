"""Night T1: theory lessons (database internals, locking, replication, JSON and dialect functions) and how a lesson question
is routed.

- the 22 new lessons are complete: three languages, an example run in the lab on MariaDB and PostgreSQL, an official source,
  and SQL Server / Oracle / SQLite notes labelled 'Notes only';
- every phrasing of a new lesson reaches that lesson, and so do paraphrases written apart from them (never exam questions);
- a long, docs-style question ('In PostgreSQL, explain why ...') reaches the lesson named by its most telling words, not the
  one whose everyday words it shares, and one that only names databases gets an honest 'not a lesson I know yet';
- a person's own work (their query, their error) still goes to the checker, not a lesson.
"""

import pytest

from app.products.dbaba.dbknow import concepts as K

T1 = ["acid", "txid_wraparound", "visibility_map", "hot_updates", "doublewrite_buffer", "page_split",
      "index_condition_pushdown", "create_index_concurrently", "binlog_format", "system_versioning", "replication_types",
      "split_brain", "connection_model", "three_valued_logic", "json_access", "returning_clause", "version_functions",
      "partition_pruning", "partition_indexes", "count_star_speed", "serialization_failure", "lock_on_plain_select"]


def _hit(text):
    m = K.match(text)
    return m and m["concept"] and m["concept"]["id"]


@pytest.mark.parametrize("cid", T1)
def test_the_lesson_is_complete(cid):
    c = K.by_id(cid)
    assert c, cid
    for k in ("en", "hinglish", "hindi"):
        assert c["title"][k] and c["phrasings"][k] and c["answer"][k] and c["mistake"][k], (cid, k)
    assert set(c["proven"]) >= {"mariadb", "postgresql"}
    assert c["examples"] and all(ex.get("result") is not None or ex.get("changed") is not None for ex in c["examples"])
    assert c["source"].startswith(("https://dev.mysql.com/", "https://www.postgresql.org/docs/", "https://mariadb.com/kb/"))
    for eng in ("oracle", "sqlite"):
        assert c["engines"][eng].startswith("Notes only: "), (cid, eng)
    assert c["engines"]["sqlserver"] and not c["engines"]["sqlserver"].startswith("Notes only"), cid   # own T-SQL note since S1
    assert all(K.by_id(r) for r in c["related"]), cid


@pytest.mark.parametrize("cid,text", [(cid, p) for cid in T1 for ph in K.by_id(cid)["phrasings"].values() for p in ph])
def test_every_phrasing_reaches_its_lesson(cid, text):
    assert _hit(text) == cid


@pytest.mark.parametrize("text,cid", [
    ("explain the four acid properties of a database", "acid"),
    ("why must postgres freeze old transaction ids", "txid_wraparound"),
    ("what is the visibility map in postgresql", "visibility_map"),
    ("what is a heap only tuple update in postgres", "hot_updates"),
    ("what is the innodb doublewrite buffer", "doublewrite_buffer"),
    ("what is a page split in a b-tree index", "page_split"),
    ("what is index condition pushdown in mysql", "index_condition_pushdown"),
    ("can create index concurrently run inside a transaction", "create_index_concurrently"),
    ("what is the difference between row and statement binlog format", "binlog_format"),
    ("what are system versioned tables in mariadb", "system_versioning"),
    ("what kinds of replication does postgres have", "replication_types"),
    ("what is split brain in a database cluster", "split_brain"),
    ("what does is distinct from do", "three_valued_logic"),
    ("how to read a json key as text in postgres", "json_access"),
    ("what does the returning clause do in postgres", "returning_clause"),
    ("which function returns the current database in postgres", "version_functions"),
    ("what is partition pruning", "partition_pruning"),
    ("do partitioned tables have global indexes in postgres", "partition_indexes"),
    ("why is select count(*) slow in postgres", "count_star_speed"),
    ("what is a serialization failure in postgres", "serialization_failure"),
    ("does a normal select wait for a select for update", "lock_on_plain_select"),
    ("does postgres use a process per connection", "connection_model"),
])
def test_paraphrases_reach_the_lesson(text, cid):
    assert _hit(text) == cid


@pytest.mark.parametrize("text,cid", [
    ("In PostgreSQL, explain why an index-only scan may still visit the heap, and which structure lets it skip pages that "
     "are known to be all-visible.", "visibility_map"),
    ("Describe how MySQL binary logging differs between ROW and STATEMENT format, and why non-deterministic functions make "
     "statement-based logging unsafe.", "binlog_format"),
    ("Explain what happens to rows that a plain SELECT reads while another session holds a lock on them with SELECT ... "
     "FOR UPDATE in InnoDB and PostgreSQL.", "lock_on_plain_select"),
    ("Compare how MySQL and PostgreSQL handle client connections, and explain why a pooler such as PgBouncer is commonly "
     "placed in front of PostgreSQL.", "connection_model"),
])
def test_a_long_docs_style_question_reaches_its_lesson(text, cid):
    assert _hit(text) == cid


def test_a_long_question_that_only_names_databases_is_not_a_lesson_yet():
    # (storage engines are a lesson now, default_ports_engines; licensing and support contracts aren't)
    m = K.match("Explain the main differences between MySQL and PostgreSQL licensing models and commercial support contracts "
                "for a large company.")
    assert m is None or m["concept"] is None


@pytest.mark.parametrize("text", [
    "why does my query scan every partition: SELECT * FROM orders WHERE YEAR(order_date) = 2024",
    "my create index concurrently failed with ERROR: deadlock detected",
    "UPDATE orders SET status = 'x' RETURNING id fails on mysql",
])
def test_their_own_work_still_goes_to_the_checker(text):
    assert K._is_work(text) and _hit(text) is None
