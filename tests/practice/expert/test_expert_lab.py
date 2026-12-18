"""The expert lab: every taught advanced topic (app/products/dbaba/sqlexpert.py) is asked a fresh question
(tests/practice/expert/questions.py), and the SQL DBaba writes is run on the real databases with demo data. The rows have
to be the right ones, and the facts its explanation states (who a deadlock rolls back, what REPEATABLE READ shows, which
ids an upsert burns, ...) are played out with two connections and have to come out as it says.

Engines: MySQL or MariaDB on TEST_MYSQL_PORT (whichever answers there), PostgreSQL, and SQL Server where TEST_MSSQL_PORT
is set. An engine that isn't running is skipped. Tables are xl_-prefixed and dropped afterwards."""

import datetime as dt
import re
import threading
import time
from decimal import Decimal

import pytest

from app.products.dbaba import sqlexpert as X
from tests.fuzz.db import MSSQL, MYSQL, PG, Engine
from tests.practice.expert import questions as Q
from tests.practice.schema import norm, real_mysql

MSSQL_DB = "expert_lab"
TS = {"mysql": "DATETIME", "mariadb": "DATETIME", "postgresql": "TIMESTAMP", "sqlserver": "DATETIME2"}
JSONT = {"mysql": "JSON", "mariadb": "JSON", "postgresql": "JSONB", "sqlserver": "NVARCHAR(MAX)"}
AUTO = {"mysql": "BIGINT AUTO_INCREMENT PRIMARY KEY", "mariadb": "BIGINT AUTO_INCREMENT PRIMARY KEY",
        "postgresql": "BIGSERIAL PRIMARY KEY", "sqlserver": "BIGINT IDENTITY PRIMARY KEY"}


# ---------------------------------------------------------------- the engines
def _mssql_cfg():
    import pymssql

    if not MSSQL["port"]:
        raise RuntimeError("no SQL Server here (set TEST_MSSQL_PORT)")
    c = pymssql.connect(server=MSSQL["host"], port=MSSQL["port"], user=MSSQL["user"], password=MSSQL["password"],
                        autocommit=True, login_timeout=3)
    c.cursor().execute(f"IF DB_ID('{MSSQL_DB}') IS NULL CREATE DATABASE {MSSQL_DB}")
    c.close()
    return dict(MSSQL, database=MSSQL_DB)


class Lab:
    """Opens as many connections to one engine as a check needs; .label is mysql / mariadb / postgresql / sqlserver."""

    def __init__(self, which):
        self.cfg = {"my": lambda: MYSQL, "pg": lambda: PG, "ms": _mssql_cfg}[which]()
        self.conns = []
        first = self.conn()
        self.label = ({"postgres": "postgresql", "sqlserver": "sqlserver"}.get(first.kind)
                      or ("mysql" if real_mysql(first) else "mariadb"))
        self.e = first
        self.tables = []

    def conn(self):
        e = Engine(self.cfg).open()
        self.conns.append(e)
        return e

    def table(self, name, ddl):
        self.e.drop([name])
        self.e.run(f"CREATE TABLE {name} ({ddl})")
        self.tables.append(name)

    def close(self):
        for c in self.conns:
            c.rollback()
        self.e.drop(self.tables)
        for c in self.conns:
            try:
                c.conn.close()
            except Exception:  # noqa: BLE001
                pass


@pytest.fixture(params=["my", "pg", "ms"])
def lab(request):
    try:
        lb = Lab(request.param)
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"{request.param} not running here: {exc}")
    yield lb
    lb.close()


def built(question, topic, label):
    m = X.match(question)
    assert m and m["topic"] == topic, (topic, m)
    tp = next(t for t in X.TOPICS if t["id"] == topic)
    tabs, idx = X.tables(question)
    return tp["build"](question, tabs, idx, label)


def statements(sql):
    """The statements of the SQL DBaba wrote, comments dropped."""
    body = "\n".join(re.sub(r"--.*$", "", ln) for ln in sql.splitlines())
    return [s.strip() for s in body.split(";") if s.strip()]


def tidy(rows):
    return [tuple(norm(v) for v in r) for r in rows]


def _bg(fn):
    """Runs fn in a thread; .err is what it raised, .out what it returned."""
    box = {"err": None, "out": None}

    def go():
        try:
            box["out"] = fn()
        except Exception as exc:  # noqa: BLE001
            box["err"] = exc

    t = threading.Thread(target=go, daemon=True)
    t.start()
    return t, box


# ---------------------------------------------------------------- 1. sessions from gaps
def test_sessions_from_gaps(lab):
    lab.table("xl_clicks", f"member_id INT, clicked_at {TS[lab.label]}")
    data = [(1, "2025-05-01 10:00:00"), (1, "2025-05-01 10:20:00"), (1, "2025-05-01 11:00:00"),      # 40 min: new
            (1, "2025-05-01 11:29:59"), (1, "2025-05-01 12:00:30"),                                    # 30 min 31 s: new
            (1, "2025-05-01 12:30:30"),                                                                # exactly 30 min: same
            (2, "2025-05-01 09:00:00"), (2, "2025-05-01 09:30:00"), (2, "2025-05-02 09:00:00")]
    for m, t in data:
        lab.e.run(f"INSERT INTO xl_clicks VALUES ({m}, '{t}')")
    out = built(Q.SESSIONS, "sessions_from_gaps", lab.label)
    got = [(int(r[0]), int(r[2])) for r in lab.e.run(statements(out["sql"])[0])]
    assert got == [(1, 1), (1, 1), (1, 2), (1, 2), (1, 3), (1, 3), (2, 1), (2, 1), (2, 2)], (lab.label, got)


# ---------------------------------------------------------------- 2. deadlocks
def _tx_blocks(sql):
    blocks = re.split(r"^--\s*(Tx\s*\d+)\s*$", sql, flags=re.M)
    return [statements(blocks[i + 1]) for i in range(1, len(blocks), 2)]


def _is_deadlock(exc, label):
    s = str(exc).lower()
    return {"postgresql": "deadlock detected" in s, "sqlserver": "1205" in s}.get(label, "1213" in s)


def test_deadlock_lock_in_order_queues_instead(lab):
    lab.table("xl_wallets", "wallet_id INT PRIMARY KEY, amount INT")
    lab.e.run("INSERT INTO xl_wallets VALUES (1, 1000), (2, 1000)")
    out = built(Q.DEADLOCK, "deadlock_order", lab.label)
    tx1, tx2 = _tx_blocks(out["sql"])
    assert re.search(r"FOR UPDATE|UPDLOCK", tx1[1]), tx1
    a, b = lab.conn(), lab.conn()
    for s in tx1[:2]:                      # Tx1 begins and locks both rows
        a.run(s)
    t, box = _bg(lambda: [b.run(s) for s in tx2])
    time.sleep(1.0)
    assert t.is_alive(), "Tx2 should wait for Tx1's locks, not cross them"
    for s in tx1[2:]:
        a.run(s)
    t.join(30)
    assert box["err"] is None, (lab.label, box["err"])
    assert tidy(lab.e.run("SELECT wallet_id, amount FROM xl_wallets ORDER BY wallet_id")) == [("1", "960"), ("2", "1040")]


def test_deadlock_without_the_fix_and_who_is_rolled_back(lab):
    """The crossing order deadlocks: exactly one transaction gets the deadlock error. On InnoDB (MySQL 8.4, MariaDB) it is
    Tx2, the one whose request closed the cycle, as DBaba's answer says."""
    lab.table("xl_wallets", "wallet_id INT PRIMARY KEY, amount INT")
    lab.e.run("INSERT INTO xl_wallets VALUES (1, 1000), (2, 1000)")
    a, b = lab.conn(), lab.conn()
    a.begin()
    b.begin()
    a.run("UPDATE xl_wallets SET amount = amount - 70 WHERE wallet_id = 1")
    b.run("UPDATE xl_wallets SET amount = amount - 30 WHERE wallet_id = 2")
    t, box = _bg(lambda: a.run("UPDATE xl_wallets SET amount = amount + 70 WHERE wallet_id = 2"))
    time.sleep(0.5)
    err_b = None
    try:
        b.run("UPDATE xl_wallets SET amount = amount + 30 WHERE wallet_id = 1")
    except Exception as exc:  # noqa: BLE001
        err_b = exc
    if err_b is not None:
        b.rollback()
    t.join(30)
    errors = [e for e in (box["err"], err_b) if e is not None]
    assert len(errors) == 1 and _is_deadlock(errors[0], lab.label), (lab.label, errors)
    if lab.label in ("mysql", "mariadb"):
        assert err_b is not None, "InnoDB rolled back Tx1, not Tx2"
    a.rollback()
    b.rollback()


# ---------------------------------------------------------------- 3. sargable rewrite
def _sales(lab):
    lab.table("xl_sales", f"id INT PRIMARY KEY, shop_id INT, status VARCHAR(10), sold_at {TS[lab.label]}, total DECIMAL(10,2)")
    lab.e.run("CREATE INDEX idx_sale ON xl_sales (status, sold_at, shop_id)")
    rows = [(1, 1, "PAID", "2024-12-31 23:59:59", "10.00"), (2, 1, "PAID", "2025-01-01 00:00:00", "20.00"),
            (3, 2, "SHIPPED", "2025-06-15 12:00:00", "30.00"), (4, 2, "NEW", "2025-06-15 12:00:00", "40.00"),
            (5, 1, "SHIPPED", "2025-12-31 23:30:00", "50.00"), (6, 2, "PAID", "2026-01-01 00:00:00", "60.00")]
    for r in rows:
        lab.e.run(f"INSERT INTO xl_sales VALUES ({r[0]}, {r[1]}, '{r[2]}', '{r[3]}', {r[4]})")


def test_sargable_rewrite_same_rows_and_seeks(lab):
    _sales(lab)
    out = built(Q.SARGABLE, "sargable_index", lab.label)
    sel, *rest = statements(out["sql"])
    assert "YEAR(" not in sel.upper()
    assert sorted(tidy(lab.e.run(sel))) == [("1", "70"), ("2", "30")], lab.label
    for s in rest:                         # the covering index it suggests is valid DDL
        lab.e.run(s)
    if lab.label in ("mysql", "mariadb"):  # and the rewrite is a range seek on an index that starts with status
        many = [(i, i % 50, ("PAID", "SHIPPED", "NEW", "VOID")[i % 4], f"20{23 + i % 4}-0{1 + i % 9}-1{i % 10} 10:00:00", i)
                for i in range(100, 4100)]
        lab.e.run("INSERT INTO xl_sales VALUES (%s, %s, %s, %s, %s)", many=many)
        lab.e.run("ANALYZE TABLE xl_sales")
        cur = lab.e.conn.cursor(__import__("pymysql").cursors.DictCursor)
        cur.execute("EXPLAIN " + sel)
        plan = cur.fetchall()[0]
        assert plan["type"] == "range" and plan["key"] in ("idx_sale", "idx_status_sold_at_shop_id"), plan
    else:                                  # PostgreSQL / SQL Server: the plan seeks on status and the sold_at range
        many = [(i, i % 50, ("PAID", "SHIPPED", "NEW", "VOID")[i % 4], f"20{23 + i % 4}-0{1 + i % 9}-1{i % 10} 10:00:00", i)
                for i in range(100, 4100)]
        lab.e.run("INSERT INTO xl_sales VALUES (%s, %s, %s, %s, %s)", many=many)
        cur = lab.e.conn.cursor()
        if lab.label == "postgresql":
            lab.e.run("ANALYZE xl_sales")
            cur.execute("SET enable_seqscan = off")   # proves the index CAN serve the filter, not the cost choice
            cur.execute("EXPLAIN " + sel)
            plan = "\n".join(r[0] for r in cur.fetchall())
            cur.execute("RESET enable_seqscan")
            assert "Index" in plan and re.search(r"Index Cond:.*sold_at", plan), plan
        else:
            lab.e.run("UPDATE STATISTICS xl_sales")
            cur.execute("SET SHOWPLAN_XML ON")
            cur.execute(sel)
            plan = cur.fetchall()[0][0]
            cur.execute("SET SHOWPLAN_XML OFF")
            assert 'PhysicalOp="Index Seek"' in plan and re.search(r"SeekPredicate[\s\S]*sold_at", plan), plan[:2000]


# ---------------------------------------------------------------- 4. JSON array as rows
def test_json_array_rows(lab):
    lab.table("xl_baskets", f"basket_id INT PRIMARY KEY, doc {JSONT[lab.label]}")
    docs = ['{"lines": [{"code": "A1", "units": 2, "cost": 15.5}, {"code": "B2", "units": 1, "cost": 40.0}]}',
            '{"lines": [{"code": "A1", "units": 3, "cost": 15.5}, {"code": "B2", "units": 2, "cost": 40.0}, '
            '{"code": "C3", "units": 5, "cost": 1.1}]}',
            '{"lines": []}']
    for i, d in enumerate(docs, 1):
        lab.e.run(f"INSERT INTO xl_baskets VALUES ({i}, '{d}')")
    out = built(Q.JSON_ROWS, "json_array_rows", lab.label)
    got = tidy(lab.e.run(statements(out["sql"])[0]))
    assert got == [("A1", norm(Decimal("77.5"))), ("B2", norm(Decimal("80"))), ("C3", norm(Decimal("5.5")))], (lab.label, got)


# ---------------------------------------------------------------- 5. hierarchy with a cycle
def test_hierarchy_depth_totals_and_cycles(lab):
    lab.table("xl_staff", "staff_id INT PRIMARY KEY, manager_id INT, pay INT")
    for r in [(1, "NULL", 100), (2, 1, 50), (3, 2, 30), (4, 2, 20), (5, 6, 10), (6, 5, 10), (7, 99, 5)]:
        lab.e.run(f"INSERT INTO xl_staff VALUES ({r[0]}, {r[1]}, {r[2]})")
    out = built(Q.HIERARCHY, "hierarchy_cycles", lab.label)
    got = tidy(lab.e.run(statements(out["sql"])[0]))
    want = [("1", "0", "0", "100"), ("2", "1", "0", "50"), ("3", "2", "0", "0"), ("4", "2", "0", "0"),
            ("5", "1", "1", "10"), ("6", "1", "1", "10"), ("7", "0", "0", "0")]
    assert got == want, (lab.label, got)


# ---------------------------------------------------------------- 6. job queue with SKIP LOCKED
def _tasks(lab, index_sql=None):
    lab.table("xl_tasks", f"id INT PRIMARY KEY, status VARCHAR(12), prio INT, due_at {TS[lab.label]}")
    rows = [(i, "pending", i % 7, "2020-01-01 00:00:00") for i in range(1, 201)]
    rows += [(i, "pending", 99, "2099-01-01 00:00:00") for i in range(201, 206)]     # not due yet
    rows += [(i, "done", 50, "2020-01-01 00:00:00") for i in range(206, 211)]
    ph = "%s" if lab.label != "postgresql" else "%s"
    lab.e.run(f"INSERT INTO xl_tasks VALUES ({ph}, {ph}, {ph}, {ph})", many=rows)
    if index_sql:
        lab.e.run(index_sql)
    due = sorted([r for r in rows if r[1] == "pending" and r[3] < "2030"], key=lambda r: (-r[2], -r[0]))
    return [r[0] for r in due]


def _pick(lab, conn, sql):
    """One worker's pick, left open (its transaction holds the rows): the ids it got."""
    parts = statements(sql)
    if parts[0].upper().startswith("SET TRANSACTION"):
        conn.run(parts[0])
    conn.begin()
    if lab.label in ("mysql", "mariadb"):
        sel = next(s for s in parts if s.upper().startswith("SELECT"))
        return [int(r[0]) for r in conn.run(sel)]
    pick = next(s for s in parts if not s.upper().startswith("CREATE"))
    return [int(r[0]) for r in conn.run(pick)]


def _wait_short(lab, conn):
    conn.run({"postgresql": "SET lock_timeout = '2s'", "sqlserver": "SET LOCK_TIMEOUT 2000"}.get(
        lab.label, "SET SESSION innodb_lock_wait_timeout = 2"))


def test_queue_workers_get_disjoint_jobs_without_waiting(lab):
    out = built(Q.QUEUE, "skip_locked_queue", lab.label)
    idx = next(s for s in statements(out["sql"]) if s.upper().startswith("CREATE INDEX"))
    order = _tasks(lab, idx)
    a, b = lab.conn(), lab.conn()
    _wait_short(lab, b)
    ids_a = _pick(lab, a, out["sql"])
    t0 = time.time()
    ids_b = _pick(lab, b, out["sql"])
    assert time.time() - t0 < 1.5, "the second worker waited"
    assert ids_a == order[:5] or sorted(ids_a) == sorted(order[:5]), (lab.label, ids_a, order[:5])
    assert len(ids_b) == 5 and not set(ids_a) & set(ids_b), (lab.label, ids_a, ids_b)
    if lab.label in ("mysql", "mariadb"):
        for c, ids in ((a, ids_a), (b, ids_b)):
            c.run(f"UPDATE xl_tasks SET status = 'processing' WHERE id IN ({', '.join(map(str, ids))})")
    a.commit()
    b.commit()
    assert int(lab.e.run("SELECT COUNT(*) FROM xl_tasks WHERE status = 'processing'")[0][0]) == 10


def test_queue_with_a_mismatched_index_locks_everything_on_innodb(lab):
    """What DBaba's answer warns about: on MySQL/MariaDB, an index that doesn't match the ORDER BY makes the first worker
    sort, and lock, every pending job, so the next worker gets none."""
    if lab.label not in ("mysql", "mariadb"):
        pytest.skip("an InnoDB fact")
    out = built(Q.QUEUE, "skip_locked_queue", lab.label)
    _tasks(lab, "CREATE INDEX idx_xl_tasks_due ON xl_tasks (status, due_at)")
    a, b = lab.conn(), lab.conn()
    _wait_short(lab, b)
    ids_a = _pick(lab, a, out["sql"])
    ids_b = _pick(lab, b, out["sql"])
    assert len(ids_a) == 5 and ids_b == [], (ids_a, ids_b)


# ---------------------------------------------------------------- 7. REPEATABLE READ
def _rr_lab(lab, action):
    lab.table("xl_stock", f"id {AUTO[lab.label]}, kind VARCHAR(5), qty INT")
    for _ in range(4):
        lab.e.run("INSERT INTO xl_stock (kind, qty) VALUES ('X', 1)")
    lab.e.run("INSERT INTO xl_stock (kind, qty) VALUES ('Y', 1)")
    a, b = lab.conn(), lab.conn()
    _wait_short(lab, b)
    if lab.label == "postgresql":
        a.run("BEGIN ISOLATION LEVEL REPEATABLE READ")
    else:
        a.run("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        a.begin()
    first = int(a.run("SELECT COUNT(*) FROM xl_stock WHERE kind = 'X'")[0][0])
    b.run("INSERT INTO xl_stock (kind, qty) VALUES ('X', 1)")
    b.run("INSERT INTO xl_stock (kind, qty) VALUES ('X', 1)")
    if action == "UPDATE":
        a.run("UPDATE xl_stock SET qty = qty + 1 WHERE kind = 'X'")
    elif action == "DELETE":
        a.run("DELETE FROM xl_stock WHERE kind = 'X'")
    last = int(a.run("SELECT COUNT(*) FROM xl_stock WHERE kind = 'X'")[0][0])
    a.rollback()
    return first, last


@pytest.mark.parametrize("action", ["UPDATE", "DELETE", ""])
def test_repeatable_read_count_is_what_dbaba_says(lab, action):
    out = built(Q.rr(action), "rr_snapshot_reads", lab.label)
    said = int(re.search(r"(?:sees|PostgreSQL:)\s*(\d+)", out["points"]["en"][0]).group(1))
    if lab.label == "mariadb" and action and int(lab.e.run("SELECT @@innodb_snapshot_isolation")[0][0]):
        with pytest.raises(Exception) as err:                                # MariaDB 11.8: snapshot isolation is on
            _rr_lab(lab, action)
        assert err.value.args[0] == 1020 and "error 1020" in out["points"]["en"][-1]
        return
    first, last = _rr_lab(lab, action)
    assert first == 4 and last == said, (lab.label, action, first, last, said)


# ---------------------------------------------------------------- 8. rolling distinct
def test_rolling_distinct_counts(lab):
    lab.table("xl_visits", "visit_day DATE, member_id INT")
    rows = [("2025-03-01", 1), ("2025-03-01", 2), ("2025-03-02", 1), ("2025-03-03", 3), ("2025-03-05", 4), ("2025-03-05", 1),
            ("2025-03-06", 5), ("2025-03-07", 2), ("2025-03-10", 6), ("2025-03-10", 6)]
    for d, m in rows:
        lab.e.run(f"INSERT INTO xl_visits VALUES ('{d}', {m})")
    out = built(Q.ROLLING, "rolling_distinct", lab.label)
    sel, *rest = statements(out["sql"])
    days = sorted({dt.date.fromisoformat(d) for d, _m in rows})
    want = [(d.isoformat(), str(len({m for dd, m in rows if d - dt.timedelta(days=4) <= dt.date.fromisoformat(dd) <= d})))
            for d in days]
    got = [(str(r[0])[:10], norm(r[1])) for r in lab.e.run(sel)]
    assert got == want, (lab.label, got, want)
    for s in rest:
        lab.e.run(s)


def test_count_distinct_is_not_a_window_function_anywhere(lab):
    """DBaba's answer says none of the four engines allows COUNT(DISTINCT ...) OVER (...)."""
    lab.table("xl_visits", "visit_day DATE, member_id INT")
    with pytest.raises(Exception):
        lab.e.run("SELECT COUNT(DISTINCT member_id) OVER (ORDER BY visit_day) FROM xl_visits")


# ---------------------------------------------------------------- 9. upserts and burnt ids
def _counters(lab):
    lab.table("xl_counters", f"id {AUTO[lab.label]}, page VARCHAR(64) UNIQUE, views INT")


def _ids(lab):
    return tidy(lab.e.run("SELECT id, page, views FROM xl_counters ORDER BY id"))


def test_upsert_burns_ids_as_dbaba_says(lab):
    _counters(lab)
    plain = {"postgresql": "INSERT INTO xl_counters (page, views) VALUES ('home', 1) ON CONFLICT (page) DO UPDATE "
                           "SET views = xl_counters.views + EXCLUDED.views",
             "mariadb": "INSERT INTO xl_counters (page, views) VALUES ('home', 1) ON DUPLICATE KEY UPDATE views = views + 1",
             "mysql": "INSERT INTO xl_counters (page, views) VALUES ('home', 1) AS new ON DUPLICATE KEY UPDATE "
                      "views = xl_counters.views + new.views"}
    for _ in range(5):
        if lab.label == "sqlserver":       # no upsert statement: a duplicate INSERT fails, and still uses an id
            try:
                lab.e.run("INSERT INTO xl_counters (page, views) VALUES ('home', 1)")
            except Exception:  # noqa: BLE001
                lab.e.rollback()
        else:
            lab.e.run(plain[lab.label])
    lab.e.run("INSERT INTO xl_counters (page, views) VALUES ('about', 1)")
    got = _ids(lab)
    assert got[-1] == ("6", "about", "1"), (lab.label, got)
    out = built(Q.UPSERT, "upsert_autoinc_gaps", lab.label)
    assert "6" in " ".join(out["points"]["en"]) or lab.label == "mariadb"


def test_dbaba_upsert_pattern_leaves_no_gaps(lab):
    _counters(lab)
    out = built(Q.UPSERT, "upsert_autoinc_gaps", lab.label)
    sql = out["sql"]

    def hit(page):
        if lab.label == "sqlserver":       # one batch: BEGIN TRAN; UPDATE ...; IF @@ROWCOUNT = 0 INSERT ...; COMMIT
            lab.e.run(sql.replace("'home'", f"'{page}'"))
            return
        part = sql.split("-- no burnt ids for keys that exist")[-1] if "-- no burnt ids" in sql else sql
        upd, ins = [s.replace("'home'", f"'{page}'") for s in statements(part)][:2]
        if lab.e.run(upd) == 0:
            lab.e.run(ins)

    for _ in range(5):
        hit("home")
    hit("about")
    assert _ids(lab) == [("1", "home", "5"), ("2", "about", "1")], (lab.label, _ids(lab))


def test_alias_syntax_runs_where_dbaba_gives_it(lab):
    if lab.label not in ("mysql", "mariadb"):
        pytest.skip("MySQL-family syntax")
    _counters(lab)
    alias = ("INSERT INTO xl_counters (page, views) VALUES ('home', 1) AS new "
             "ON DUPLICATE KEY UPDATE views = xl_counters.views + new.views")
    out = built(Q.UPSERT, "upsert_autoinc_gaps", lab.label)
    if lab.label == "mysql":
        lab.e.run(alias)
        assert " AS new" in out["sql"]
    else:
        with pytest.raises(Exception):     # MariaDB has no row alias: DBaba must not give it
            lab.e.run(alias)
        assert " AS new" not in out["sql"]


# ---------------------------------------------------------------- 10. top N per group, empty groups kept
def test_top_n_per_group_keeps_empty_groups(lab):
    lab.table("xl_teams", "team_id INT PRIMARY KEY, team_name VARCHAR(20)")
    lab.table("xl_players", "player_id INT PRIMARY KEY, team_id INT, score INT")
    lab.e.run("INSERT INTO xl_teams VALUES (1, 'Lions'), (2, 'Hawks'), (3, 'Bears')")
    lab.e.run("INSERT INTO xl_players VALUES (1, 1, 90), (2, 1, 80), (3, 1, 80), (4, 1, 70), (5, 2, 50)")
    out = built(Q.TOPN, "top_n_per_group", lab.label)
    got = sorted(tidy(lab.e.run(statements(out["sql"])[0])))
    assert got == [("1", "Lions", "1", "90"), ("1", "Lions", "2", "80"), ("2", "Hawks", "5", "50"),
                   ("3", "Bears", "NULL", "NULL")], (lab.label, got)


# ---------------------------------------------------------------- the claims match the lab
def test_checked_on_names_only_engines_this_lab_runs():
    for tid, engines in X.LAB_PROVEN.items():
        assert set(engines) <= {"mysql", "mariadb", "postgresql", "sqlserver"}, tid
        assert tid in {t["id"] for t in X.TOPICS}, tid
