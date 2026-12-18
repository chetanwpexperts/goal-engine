"""Batch 3 lab: every answer DBaba gives for the MariaDB topics (built from the fresh questions in questions.py) is run on a
real database, and what it says happens is what happens: rows, errors, history, plans and row counts read. Topics that
exist elsewhere too are also run on those databases."""

import re
import time

import pytest

from tests.practice.expert import questions as Q
from tests.practice.expert.test_expert_lab import Lab, built, statements


def _open(which):
    try:
        return Lab(which)
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"database not running here: {exc}")


@pytest.fixture()
def maria():
    lb = _open("my")
    if lb.label != "mariadb":
        lb.close()
        pytest.skip("MariaDB feature; this MySQL-family server is MySQL")
    yield lb
    lb.close()


@pytest.fixture()
def myfam():
    lb = _open("my")
    yield lb
    lb.close()


@pytest.fixture(params=["my", "pg", "ms"])
def any4(request):
    lb = _open(request.param)
    yield lb
    lb.close()


def answer(topic, label="mariadb", question=None):
    return built(question or Q.MD_TOPICS[topic], topic, label)


def error_no(fn):
    try:
        fn()
    except Exception as exc:  # noqa: BLE001
        a = getattr(exc, "args", ())
        return a[0] if a and isinstance(a[0], int) else (getattr(exc, "sqlstate", None) or str(exc))
    return "ok"


def ints(rows):
    return [tuple(int(v) if v is not None else None for v in r) for r in rows]


# ---------------------------------------------------------------- 21
def test_versioned_table_keeps_history_and_answers_as_of(maria):
    out = answer("system_versioning_asof")
    create, as_of, history = statements(out["sql"])
    maria.e.drop(["xl_plans"])
    maria.tables.append("xl_plans")
    maria.e.run(create)
    e = maria.e
    e.run("INSERT INTO xl_plans VALUES (1, 100), (2, 200)")
    time.sleep(1.1)
    moment = e.run("SELECT NOW(6)")[0][0]
    time.sleep(1.1)
    e.run("UPDATE xl_plans SET monthly_fee = 150 WHERE plan_id = 1")
    e.run("DELETE FROM xl_plans WHERE plan_id = 2")
    e.run("INSERT INTO xl_plans VALUES (3, 300)")
    then = as_of.replace("'2025-03-01 12:30:00'", f"'{moment}'")
    assert ints(e.run(then)) == [(1, 100), (2, 200)]                  # the old fee, the deleted plan, not the new one
    assert ints(e.run(as_of)) == []                                    # before the table existed: no history yet
    assert [(int(r[0]), int(r[1])) for r in e.run(history)] == [(1, 100), (1, 150)]   # every version, oldest first
    cur = e.conn.cursor()
    cur.execute("SELECT * FROM xl_plans")
    assert [d[0] for d in cur.description] == ["plan_id", "monthly_fee"]   # ROW_START/ROW_END stay hidden
    assert error_no(lambda: e.run("TRUNCATE TABLE xl_plans")) == 4137
    e.run("ALTER TABLE xl_plans DROP SYSTEM VERSIONING")
    pts = " ".join(out["points"]["en"])
    assert "4137" in pts and "AS OF" in pts


# ---------------------------------------------------------------- 22
def _folders(e):
    e.run("CREATE TABLE xl_folders (folder_id INT PRIMARY KEY, up_id INT, label VARCHAR(40))")
    e.run("INSERT INTO xl_folders VALUES (1, NULL, 'Home'), (2, 1, 'Docs'), (3, 2, 'Tax'), (4, 1, 'Pics'), "
          "(5, NULL, 'Work'), (7, 8, 'LoopA'), (8, 7, 'LoopB')")


def test_connect_by_is_refused_and_the_cte_gives_paths_and_leaves(maria):
    e = maria.e
    e.drop(["xl_folders"])
    maria.tables.append("xl_folders")
    _folders(e)
    native = ("SELECT folder_id, SYS_CONNECT_BY_PATH(label, ' / ') FROM xl_folders START WITH up_id IS NULL "
              "CONNECT BY NOCYCLE PRIOR folder_id = up_id")
    assert error_no(lambda: e.run(native)) == 1064
    e.run("SET SESSION sql_mode = 'ORACLE'")
    assert error_no(lambda: e.run(native)) == 1064
    e.run("SET SESSION sql_mode = DEFAULT")
    out = answer("connect_by_breadcrumb")
    (sql,) = statements(out["sql"])
    rows = [(int(a), int(b), c, int(d)) for a, b, c, d in e.run(sql)]
    assert rows == [(1, 1, "Home", 0), (2, 2, "Home / Docs", 0), (3, 3, "Home / Docs / Tax", 1),
                    (4, 2, "Home / Pics", 1), (5, 1, "Work", 1)]           # the loop rows have no top row: not listed
    inside = sql.replace("WHERE up_id IS NULL", "WHERE folder_id = 7")   # start inside the loop
    assert sorted(int(r[0]) for r in e.run(inside)) == [7, 8]           # one round, then the seen list stops it
    no_seen = re.sub(r"\n\s*WHERE LOCATE\([^\n]*", "", inside)
    assert error_no(lambda: e.run(no_seen)) == 1406                    # round and round until the path overflows
    assert "1064" in " ".join(out["points"]["en"]) and "1406" in out["mistake"]["en"]


# ---------------------------------------------------------------- 23
def _logins(e, pg=False):
    ts = "timestamp" if pg else "DATETIME"
    e.run(f"CREATE TABLE xl_logins (login_id INT PRIMARY KEY, member_id INT, ends_at {ts})")
    past, fut = ("now() - interval '1 day'", "now() + interval '1 day'") if pg else ("NOW() - INTERVAL 1 DAY",
                                                                                     "NOW() + INTERVAL 1 DAY")
    e.run(f"INSERT INTO xl_logins VALUES (1, 7, {past}), (2, 8, {fut}), (3, 9, {past}), (4, 9, {fut})")


def test_delete_returning_gives_back_exactly_the_removed_rows(maria):
    e = maria.e
    e.drop(["xl_logins"])
    maria.tables.append("xl_logins")
    _logins(e)
    out = answer("delete_returning")
    one, batch = statements(out["sql"])
    assert sorted(ints(e.run(one))) == [(7, 1), (9, 3)]                 # member_id, login_id as asked
    assert sorted(int(r[0]) for r in e.run("SELECT login_id FROM xl_logins")) == [2, 4]
    e.run("UPDATE xl_logins SET ends_at = NOW() - INTERVAL 1 DAY")
    assert len(e.run(batch)) == 2 and e.run("SELECT COUNT(*) FROM xl_logins")[0][0] == 0
    assert error_no(lambda: e.run("UPDATE xl_logins SET member_id = 1 RETURNING login_id")) == 1064
    assert "1064" in " ".join(out["points"]["en"])


def test_delete_returning_on_postgresql():
    pg = _open("pg")
    try:
        e = pg.e
        e.drop(["xl_logins"])
        pg.tables.append("xl_logins")
        _logins(e, pg=True)
        out = answer("delete_returning", "postgresql", Q.DELRET_PG)
        one, batch = statements(out["sql"])
        assert sorted(ints(e.run(one))) == [(7, 1), (9, 3)]
        e.run("UPDATE xl_logins SET ends_at = now() - interval '1 day'")
        assert len(e.run(batch)) == 2 and e.run("SELECT count(*) FROM xl_logins")[0][0] == 0
    finally:
        pg.close()


# ---------------------------------------------------------------- 24
def test_sequence_previous_value_is_per_session_and_rollback_burns(maria):
    e = maria.e
    e.run("DROP SEQUENCE IF EXISTS xl_inv_seq")
    e.drop(["xl_invoices", "xl_invoice_log"])
    maria.tables += ["xl_invoices", "xl_invoice_log"]
    e.run("CREATE TABLE xl_invoices (invoice_id INT PRIMARY KEY)")
    e.run("CREATE TABLE xl_invoice_log (id INT AUTO_INCREMENT PRIMARY KEY, invoice_id INT)")
    out = answer("sequence_prev_value")
    create, *tx = statements(out["sql"])
    e.run(create)
    try:
        other = maria.conn()
        assert other.run("SELECT PREVIOUS VALUE FOR xl_inv_seq")[0][0] is None   # nothing taken in that session yet
        for s in tx:
            e.run(s)
        other.run("SELECT NEXT VALUE FOR xl_inv_seq")                               # another session takes 510
        assert e.run("SELECT PREVIOUS VALUE FOR xl_inv_seq")[0][0] == 500           # this session still sees its own
        for s in tx:
            e.run(s)
        assert [r[0] for r in e.run("SELECT invoice_id FROM xl_invoices ORDER BY 1")] == [500, 520]
        assert [r[0] for r in e.run("SELECT invoice_id FROM xl_invoice_log ORDER BY id")] == [500, 520]
        e.begin()
        e.run("INSERT INTO xl_invoices VALUES (NEXT VALUE FOR xl_inv_seq)")
        e.rollback()
        assert e.run("SELECT NEXT VALUE FOR xl_inv_seq")[0][0] == 540               # 530 was used up by the rollback
    finally:
        e.run("DROP SEQUENCE IF EXISTS xl_inv_seq")


# ---------------------------------------------------------------- 25
def test_json_generated_column_index_use_differs_by_engine(myfam):
    e, lab = myfam.e, myfam.label
    myfam.table("xl_gadgets", "id INT PRIMARY KEY, spec JSON")
    e.run("INSERT INTO xl_gadgets (id, spec) "
          "SELECT n, JSON_OBJECT('maker', IF(n % 50 = 0, 'Acme', CONCAT('M', n % 50)), 'ports', 4) FROM ("
          "SELECT a.d + 10 * b.d + 100 * c.d + 1000 * f.d + 10000 * g.d + 1 AS n FROM "
          + " CROSS JOIN ".join(f"(SELECT 0 d UNION ALL SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL SELECT 4 "
                                f"UNION ALL SELECT 5 UNION ALL SELECT 6 UNION ALL SELECT 7 UNION ALL SELECT 8 UNION ALL "
                                f"SELECT 9) {x}" for x in "abcfg") + ") s WHERE n <= 20000")
    out = answer("json_generated_index", lab)
    alter, query = statements(out["sql"])
    e.run(alter)
    e.run("ANALYZE TABLE xl_gadgets")
    app_q = "SELECT id FROM xl_gadgets WHERE JSON_VALUE(spec, '$.maker') = 'Acme'"
    def plan(q):
        cur = e.conn.cursor()
        cur.execute("EXPLAIN " + q)
        row = dict(zip([d[0].lower() for d in cur.description], cur.fetchall()[0]))
        return {3: row["type"], 5: row["key"] or ""}
    col = lambda q: [r[0] for r in e.run(q)]  # noqa: E731
    assert plan(query)[3] == "ref" and "maker" in plan(query)[5]           # the answer's query uses the index
    if lab == "mariadb":
        assert query != app_q and plan(app_q)[3] == "ALL"                   # 10.11: the unchanged query reads every row
    else:
        assert query == app_q                                              # MySQL: the app's query stays as it is
    assert sorted(col(query)) == sorted(col(app_q)) and len(col(query)) == 400
    if lab == "mysql":                                                     # written with ->> instead, no match
        e.run("ALTER TABLE xl_gadgets DROP COLUMN maker")
        e.run("ALTER TABLE xl_gadgets ADD COLUMN maker VARCHAR(100) AS (spec->>'$.maker') VIRTUAL, ADD INDEX ix_m (maker)")
        e.run("ANALYZE TABLE xl_gadgets")
        assert plan(app_q)[3] == "ALL"
        assert plan("SELECT id FROM xl_gadgets WHERE spec->>'$.maker' = 'Acme'")[3] == "ref"


# ---------------------------------------------------------------- 27
def _calls(e, kind):
    txt = "text" if kind == "postgresql" else "VARCHAR(20)"
    e.run(f"CREATE TABLE xl_calls (route {txt}, wait_ms INT)")
    e.run("INSERT INTO xl_calls VALUES ('r1', 10), ('r1', 20), ('r1', 30), ('r1', 40), ('r1', 100), ('r2', 5), ('r2', 6)")


def test_percentile_and_mean_per_group_on_three_engines(any4):
    lab, e = any4.label, any4.e
    if lab == "mysql":
        pytest.skip("MySQL has no PERCENTILE_CONT; the answer says so")
    e.drop(["xl_calls"])
    any4.tables.append("xl_calls")
    _calls(e, lab)
    out = answer("percentile_window", lab)
    (sql,) = statements(out["sql"])
    got = {r[0]: (round(float(r[1]), 6), round(float(r[2]), 6)) for r in e.run(sql)}
    assert got == {"r1": (76.0, 40.0), "r2": (5.9, 5.5)}                  # P90 interpolated; mean keeps .5
    p95 = (lambda f: f"PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY wait_ms) {f}")
    if lab == "postgresql":
        assert "OVER" not in sql and "GROUP BY" in sql
        assert error_no(lambda: e.run(f"SELECT {p95('OVER (PARTITION BY route)')} FROM xl_calls")) == "0A000"
        e.rollback()
        v = e.run(f"SELECT {p95('')} FROM xl_calls WHERE route = 'r1'")[0][0]
    else:
        v = e.run(f"SELECT DISTINCT {p95('OVER (PARTITION BY route)')} FROM xl_calls WHERE route = 'r1'")[0][0]
        d = e.run("SELECT DISTINCT PERCENTILE_DISC(0.95) WITHIN GROUP (ORDER BY wait_ms) OVER (PARTITION BY route) "
                  "FROM xl_calls WHERE route = 'r1'")[0][0]
        assert int(d) == 100
    assert round(float(v), 6) == 88.0
    if lab == "sqlserver":
        assert e.run("SELECT AVG(wait_ms) FROM xl_calls WHERE route = 'r2'")[0][0] == 5   # INT average drops the .5
    if lab == "mariadb":
        assert error_no(lambda: e.run(f"SELECT route, {p95('')} FROM xl_calls GROUP BY route")) == 1064


# ---------------------------------------------------------------- 28
def _reads(e):
    return sum(int(v) for k, v in e.run("SHOW SESSION STATUS LIKE 'Handler_read%'"))


def test_semi_join_strategies_and_when_each_wins(maria):
    e = maria.e
    maria.table("xl_people", "id INT PRIMARY KEY, name VARCHAR(20)")
    maria.table("xl_visits", "id INT PRIMARY KEY, person_id INT, mins INT")
    e.run("INSERT INTO xl_people SELECT seq, CONCAT('p', seq) FROM seq_1_to_20000")
    e.run("INSERT INTO xl_visits SELECT seq, 1 + (seq % 200), seq % 60 FROM seq_1_to_100000")
    e.run("ANALYZE TABLE xl_people, xl_visits")
    out = answer("semijoin_strategies")
    explain, *switches, create_idx = statements(out["sql"])
    q = explain[len("EXPLAIN "):]
    assert "xl_people AS c" in q and "o.person_id" in q and "o.mins > 30" in q
    sw = lambda v: e.run(f"SET SESSION optimizer_switch = '{v}'")  # noqa: E731
    extra = lambda: " | ".join(f"{r[1]}:{r[2]}:{r[9] or ''}" for r in e.run("EXPLAIN " + q))  # noqa: E731
    e.run("SET SESSION max_statement_time = 5")
    v11 = int(e.run("SELECT VERSION()")[0][0].split(".")[0]) >= 11            # the answer gives both 10.11 and 11.8
    try:
        sw("default")
        assert "MATERIALIZED" in extra()                                     # no index: materialize, on both
        t0 = time.time()
        assert len(e.run(q)) == 200 and time.time() - t0 < 2
        sw("materialization=off")
        if v11:
            assert "Start temporary" in extra() and "FirstMatch" not in extra()   # 11.8: DuplicateWeedout, quick
            t0 = time.time()
            assert len(e.run(q)) == 200 and time.time() - t0 < 2
        else:
            assert "FirstMatch(c)" in extra()
            assert error_no(lambda: e.run(q)) == 1969                        # 10.11: FirstMatch without an index, stopped at 5 s
        e.run(create_idx)
        e.run("ANALYZE TABLE xl_visits")
        few = q.replace("WHERE c.id IN", "WHERE c.id < 50 AND c.id IN")
        plan = lambda: " ".join(str(r) for r in e.run("EXPLAIN " + few))  # noqa: E731
        sw("default")
        picked = plan()                                                     # 10.11: Materialization; 11.8 releases differ
        assert "MATERIALIZED" in picked or (v11 and "FirstMatch(c)" in picked)
        sw("firstmatch=off")
        assert "MATERIALIZED" in plan()
        r0 = _reads(e)
        e.run(few)
        mat = _reads(e) - r0
        sw("default")
        sw("materialization=off")
        assert "FirstMatch(c)" in plan()
        r0 = _reads(e)
        assert len(e.run(few)) == 49
        first = _reads(e) - r0
        assert first * 20 < mat                                              # few outer rows + index: FirstMatch reads far less
        sw("materialization=off,firstmatch=off")
        assert "Start temporary" in plan()
    finally:
        sw("default")
        e.run("SET SESSION max_statement_time = 0")


# ---------------------------------------------------------------- 29
def test_without_overlaps_and_for_portion_of_split_rows(maria):
    e = maria.e
    e.drop(["xl_leases"])
    maria.tables.append("xl_leases")
    out = answer("period_without_overlaps")
    create, insert, update = statements(out["sql"])
    e.run(create)
    e.run(insert)
    assert error_no(lambda: e.run("INSERT INTO xl_leases VALUES (1, 11, '2025-06-01', '2025-07-01')")) == 1062
    assert error_no(lambda: e.run("INSERT INTO xl_leases VALUES (1, 12, '2026-01-01', '2026-03-01')")) == "ok"
    e.run(update)
    rows = [(int(t), str(a), str(b)) for _, t, a, b in e.run("SELECT * FROM xl_leases ORDER BY start_on")]
    assert rows == [(10, "2025-01-01", "2025-04-01"), (99, "2025-04-01", "2025-05-01"), (10, "2025-05-01", "2026-01-01"),
                    (12, "2026-01-01", "2026-03-01")]
    e.run("DELETE FROM xl_leases FOR PORTION OF lease_time FROM '2025-08-01' TO '2025-09-01' WHERE lease_id = 1")
    rows = [(str(a), str(b)) for _, t, a, b in e.run("SELECT * FROM xl_leases WHERE tenant_id = 10 ORDER BY start_on")]
    assert rows == [("2025-01-01", "2025-04-01"), ("2025-05-01", "2025-08-01"), ("2025-09-01", "2026-01-01")]


# ---------------------------------------------------------------- 30
def test_intersect_binds_first_on_all_four(any4):
    e = any4.e
    for name, vals in (("xl_a", "1,2,3,4"), ("xl_b", "2,3,5"), ("xl_c", "3,5,6")):
        any4.table(name, "code INT")
        e.run(f"INSERT INTO {name} VALUES " + ",".join(f"({v})" for v in vals.split(",")))
    out = answer("intersect_precedence", any4.label)
    first, second = statements(out["sql"])
    assert sorted(r[0] for r in e.run(first)) == [1, 2, 3, 4, 5]
    assert [r[0] for r in e.run(second)] == [2]
    plain = re.sub(r"[()]", "", second)
    assert [r[0] for r in e.run(plain)] == [2]                               # same without the brackets
    for name in ("xl_a", "xl_b", "xl_c"):
        e.run(f"INSERT INTO {name} VALUES (NULL)")
    assert [r[0] for r in e.run(second)] == [2]                              # NULL in b and c: EXCEPT removes it
    assert len(e.run("SELECT code FROM xl_a WHERE code NOT IN (SELECT code FROM xl_c)")) == 0   # the NOT IN trap
    assert "Checked on MySQL 8, MariaDB, PostgreSQL, SQL Server." in __import__(
        "app.products.dbaba.sqlexpert", fromlist=["x"]).reply({"topic": "intersect_precedence", "engine": None},
                                                              Q.SETOPS)[0]
