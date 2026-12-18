"""The full database audit on the website (app/products/dbaba/audit.py), on the lab databases.

What is proved here:
* a connector's audit (the report replayed over read-only checks jobs) finds exactly what the same report finds on a
  direct read-only connection: one judge, every path;
* every statement that leaves our server passes both read-only checks (ours and the connector's), and query text is
  shaped inside the database (no values leave it);
* an older connector (50 rows a check) gets "not fully read" for a long list, never a judgement on part of it;
* end to end through the API: kind "audit" on a connector, the connector answering its checks jobs, the report back.
"""

import pytest

from app.products.dbaba import audit
from app.products.dbaba import database as dbagent
from tests.fuzz.db import MYSQL
from tests.test_database import gc, pump
from tests.test_local import _up
from tests.test_ml import say

MY = {"type": "mysql", "host": "127.0.0.1", "port": MYSQL["port"], "database": "shop_db", "user": "shopapp", "password": "app pass"}
PG = {"type": "postgres", "host": "127.0.0.1", "port": 5432, "database": "shop_pg", "user": "shopapp", "password": "app pass"}
needs_my = pytest.mark.skipif(not _up(MYSQL["port"]), reason="lab MySQL/MariaDB not running")
needs_pg = pytest.mark.skipif(not _up(5432), reason="lab PostgreSQL not running")
VARY = {"memory_unseen", "running_unread"}       # differ by path on purpose: what each path can see of the machine
INFO = {"type": "mysql", "name": "shop_db", "user": "shopapp", "host": "connector", "via": "connector"}


@pytest.fixture
def my_tables():
    """Five tables of our own, so every lab has lists longer than a short row cap (one has no primary key)."""
    real = gc.Database(MY).connect()
    names = [f"xl_audit_t{n}" for n in range(5)]
    try:
        for n in names:
            real.conn.cursor().execute(f"DROP TABLE IF EXISTS {n}")
            key = "" if n.endswith("0") else ", PRIMARY KEY (id)"
            real.conn.cursor().execute(f"CREATE TABLE {n} (id INT NOT NULL, tag VARCHAR(20), KEY tag_i (tag){key})")
        yield names
    finally:
        for n in names:
            real.conn.cursor().execute(f"DROP TABLE IF EXISTS {n}")
        real.conn.close()


def item_ids(report):
    return sorted(i["id"] for s in report["sections"] for i in s["items"] if i["id"] not in VARY)


def replay(cfg, engine, cap=audit.NEW_ROWS, old=False):
    """The rounds a connector goes through, answered by a real read-only connection (like the script on their server)."""
    real = gc.Database(cfg).connect()
    cache, sent = {}, []
    try:
        for _ in range(audit.ROUNDS + 2):
            conn = audit.remote(engine, cache)
            try:
                rep = audit.run(conn, {**INFO, "type": engine, "name": cfg["database"]})
            except Exception:  # noqa: BLE001
                rep = None
            if not conn.missing:
                return rep, sent
            for key in conn.missing:
                sent.append(key)
                cache[key] = audit._answer(real.checks([key], cap)[0], key, old)
        raise AssertionError("the replay didn't settle")
    finally:
        real.conn.close()


def direct(cfg, engine):
    real = gc.Database(cfg).connect()
    try:
        return audit.run(real, {**INFO, "type": engine, "name": cfg["database"]})
    finally:
        real.conn.close()


@pytest.mark.parametrize("cfg,engine", [pytest.param(MY, "mysql", marks=needs_my), pytest.param(PG, "postgresql", marks=needs_pg)])
def test_connector_audit_finds_what_a_direct_read_finds(cfg, engine, request):
    if engine == "mysql":
        request.getfixturevalue("my_tables")
    rep, sent = replay(cfg, engine)
    assert rep is not None and rep["sections"], rep
    assert item_ids(rep) == item_ids(direct(cfg, engine))
    for key in sent:                                       # both read-only checks take every statement
        dbagent.read_only_sql(key)
        gc.safe_sql(key)
    import re

    raw = re.compile(r"(?<!\()\b(INFO|rt\.trx_query|bt\.trx_query|a\.query|b\.query)\b(?!\s+IS NOT NULL)|::int, query FROM")
    assert not [k for k in sent if raw.search(k)]                     # query text is shaped before it leaves
    assert any("REGEXP_REPLACE(" in k or "regexp_replace(" in k for k in sent)


@needs_my
def test_shaping_happens_in_the_database():
    real = gc.Database(MY).connect()
    try:
        sql = audit.private("SELECT ID, USER, TIME, INFO FROM information_schema.PROCESSLIST WHERE ID = CONNECTION_ID()", "mysql")
        assert "REGEXP_REPLACE(INFO" in sql
        shaped = real.rows(sql.replace("WHERE ID = CONNECTION_ID()", "WHERE ID = CONNECTION_ID() AND 'xl_secret' <> '42'"))[1]
        assert shaped and "xl_secret" not in str(shaped) and "42" not in str(shaped) and "?" in str(shaped)
    finally:
        real.conn.close()


def test_an_older_connector_gets_not_fully_read_for_a_long_list():
    key = "SELECT TABLE_NAME, INDEX_NAME FROM information_schema.STATISTICS WHERE TABLE_SCHEMA = DATABASE()"
    full = audit._answer({"columns": ["a", "b"], "rows": [[1, 2]] * 50}, key, old=True)
    assert full["cut"]
    with pytest.raises(RuntimeError, match="update the connector"):
        audit.remote("mysql", {key: full}).rows(key)
    top = "SELECT DIGEST_TEXT FROM performance_schema.events_statements_summary_by_digest ORDER BY SUM_TIMER_WAIT DESC LIMIT 60"
    assert "cut" not in audit._answer({"columns": ["a"], "rows": [[1]] * 50}, top, old=True)   # a top list: first 50 is right
    assert "cut" not in audit._answer({"columns": ["a"], "rows": [[1]] * 50}, key, old=False)  # 1.1 reads up to 5000


@needs_my
def test_a_short_row_cap_reports_not_checked_instead_of_judging_part(monkeypatch, my_tables):
    monkeypatch.setattr(audit, "NEW_ROWS", 3)                         # 3 rows a check: every long list is cut short
    rep, _ = replay(MY, "mysql", cap=3)
    text = " ".join(i["title"] + " " + i["what"] for s in rep["sections"] for i in s["items"])
    assert "update the connector" in text


@needs_my
def test_audit_end_to_end_through_a_connector(client, ml_mode):
    agent = say(client, "Run a full audit of our government MySQL database and tell me what is wrong")["agents"][0]
    assert agent["recipe"] == "database" and agent["mode"] == "audit"
    token = client.post("/api/connectors", json={"name": "Gov", "agent_id": agent["id"]}).json()["token"]
    real = gc.Database(MY).connect()
    try:
        client.post("/api/connector/hello", headers={"Authorization": f"Bearer {token}"},
                    json={"db_type": "mysql", "db_name": "shop_db", "version": gc.VERSION, "can_write": False})
        pump(client, token, real)                                       # the first schema read
        cid = client.get("/api/connectors").json()["connectors"][0]["id"]
        job = client.post(f"/api/connectors/{cid}/jobs", json={"kind": "audit"}).json()
        assert job["status"] == "running", job
        for _ in range(40):
            pump(client, token, real)
            job = client.get(f"/api/connector-jobs/{job['id']}").json()
            if job["status"] != "running":
                break
        assert job["status"] == "done", job
        rep = job["result"]
        assert rep["sections"] and isinstance(rep["score"], int)
        assert item_ids(rep) == item_ids(direct(MY, "mysql"))
        assert "memory_unseen" in [i["id"] for s in rep["sections"] for i in s["items"]]
    finally:
        real.conn.close()


@pytest.mark.parametrize("ask", [
    "Please audit my MariaDB database end to end and list every risk",
    "mera poora database check karo, kya gadbad hai",
    "Is our Postgres setup secure? Review everything",
    "health check of the whole mysql server please",
])
def test_whole_database_asks_go_to_the_audit(ask):
    assert dbagent.whole_audit(ask) and dbagent.detect_mode(ask) == "audit"


@pytest.mark.parametrize("ask", [
    "SELECT id FROM xl_tickets WHERE status = NULL",                    # a pasted query is checked, not an audit
    "create a table for issues in my database",                          # building, not auditing
    "check the xl_tickets table for slow reads",                         # one table, not the whole database
    "export the issues list to excel",
])
def test_other_database_asks_dont_go_to_the_audit(ask):
    assert not dbagent.whole_audit(ask)


def test_a_sql_server_audit_gets_an_honest_not_yet(client, ml_mode):
    res = say(client, "audit my SQL Server database and find every problem")
    assert "not yet for SQL Server" in res["reply"]


@pytest.mark.parametrize("ask", ["how do I check which user I am in mariadb", "is it safe to add a column to my postgres database"])
def test_a_how_to_question_is_taught_not_audited(ask):
    assert not dbagent.whole_audit(ask)
