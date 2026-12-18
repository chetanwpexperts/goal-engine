"""E2 (SQL Server), night 5: every query rule MySQL and PostgreSQL have, re-checked on SQL Server 2022.

Three parts, like SQLite's night 3 (test_e1_sqlite3):
- the dialect file's query_rules for SQL Server (app/products/dbaba/dbknow/dialects/sqlserver.json): one entry for every rule MySQL
  and PostgreSQL have, plus SQL Server's own (TOP, OFFSET ... ROWS, 'text' + number, MAXRECURSION 100 ...), each with its lab lines.
  test_every_query_rule_lab_line_holds runs every line again on SQL Server (plan lines: SET SHOWPLAN_ALL ON, the operator and the
  table/index it reads) and compares with what is stored;
- the practice bank: a requirement, the query a person wrote, and the correct SQL Server query. With SQL Server named (rule A),
  DBaba must find the mistake under its topic, and what it offers must return the correct query's rows on the practice tables.
  LAB is what the person's query really does on SQL Server;
- the changes (UPDATE / DELETE / upserts): DBaba's rewrite run inside a transaction that is rolled back, its effect compared with the
  correct statement's.
Valid T-SQL (+ for text, TOP, OFFSET ... ROWS, UPDATE ... FROM, MERGE ...) gets no error/wrong finding, and no finding speaks of
MySQL's or PostgreSQL's error numbers once SQL Server is the database. Needs TEST_MSSQL_PORT for the lab parts.
"""
import re

import pytest

from app.products.dbaba import sqlcorrect
from app.products.dbaba.dbknow import engines as E
from tests.fuzz.db import MSSQL, Engine
from tests.practice import schema as S

ERR = "error"
LAB_DB = "query_bank_lab"          # its own database: the other SQL Server nights keep theirs
RULE_DB = "query_lab"
SP = "SET SHOWPLAN_ALL ON;\n"

# (id, requirement, the person's query, topic DBaba must find, the correct SQL Server query (None: finding it is enough), keep order?,
#  LAB: what the person's query does on SQL Server: 'error', 'same' (the right rows by luck) or 'differs')
P = [
    ("count_share", "share of orders that are paid", "SELECT COUNT(CASE WHEN status = 'paid' THEN 1 END) / COUNT(*) AS share FROM orders",
     "division", "SELECT 1.0 * COUNT(CASE WHEN status = 'paid' THEN 1 END) / COUNT(*) AS share FROM orders", False, "differs"),
    ("sum_count_avg", "average stock of a product", "SELECT SUM(stock) / COUNT(*) AS avg_stock FROM products",
     "division", "SELECT 1.0 * SUM(stock) / COUNT(*) AS avg_stock FROM products", False, "differs"),
    ("nulls_smallest", "the 3 orders with the smallest discount", "SELECT TOP (3) id, discount FROM orders ORDER BY discount",
     "nulls_order", "SELECT TOP (3) id, discount FROM orders ORDER BY CASE WHEN discount IS NULL THEN 1 ELSE 0 END, discount", True,
     "differs"),
    ("having_alias", "customers whose orders add up to more than 1000",
     "SELECT customer_id, SUM(amount) AS total FROM orders GROUP BY customer_id HAVING total > 1000", "having_alias",
     "SELECT customer_id, SUM(amount) AS total FROM orders GROUP BY customer_id HAVING SUM(amount) > 1000", False, ERR),
    ("where_alias", "orders whose doubled amount is over 100000", "SELECT id, amount * 2 AS doubled FROM orders WHERE doubled > 100000",
     "alias", "SELECT id, amount * 2 AS doubled FROM orders WHERE amount * 2 > 100000", False, ERR),
    ("derived_no_name", "how many paid orders", "SELECT COUNT(*) FROM (SELECT id FROM orders WHERE status = 'paid')",
     "derived_alias", "SELECT COUNT(*) FROM (SELECT id FROM orders WHERE status = 'paid') AS t", False, ERR),
    ("sum_bool", "how many orders are paid", "SELECT SUM(status = 'paid') AS paid FROM orders",
     "sum_bool", "SELECT SUM(CASE WHEN status = 'paid' THEN 1 ELSE 0 END) AS paid FROM orders", False, ERR),
    ("bare_sum", "total of every customer's orders, with the status",
     "SELECT customer_id, status, SUM(amount) FROM orders GROUP BY customer_id", "group", None, False, ERR),
    ("total_no_group", "number of orders of each customer", "SELECT customer_id, COUNT(*) FROM orders", "group", None, False, ERR),
    ("count_two", "how many different customer and status pairs", "SELECT COUNT(DISTINCT customer_id, status) FROM orders",
     "count_multi", "SELECT COUNT(*) FROM (SELECT DISTINCT customer_id, status FROM orders WHERE customer_id IS NOT NULL AND status IS NOT NULL) AS t",
     False, ERR),
    ("win_ungrouped", "each status's total and the grand total",
     "SELECT status, SUM(amount) AS s, SUM(amount) OVER () AS grand FROM orders GROUP BY status", "window_agg",
     "SELECT status, SUM(amount) AS s, SUM(SUM(amount)) OVER () AS grand FROM orders GROUP BY status", False, ERR),
    ("join_no_on", "each order with its customer's first name", "SELECT o.id, c.first_name FROM orders o JOIN customers c", "join",
     "SELECT o.id, c.first_name FROM orders o JOIN customers c ON o.customer_id = c.id", False, ERR),
    ("lag_no_order", "each order with the amount of the order before it", "SELECT id, LAG(amount) OVER () AS prev FROM orders",
     "win_no_order", None, False, ERR),
    ("rank_no_order", "rank the products", "SELECT id, RANK() OVER () AS r FROM products", "win_no_order", None, False, ERR),
    ("case_mixed", "each order's discount, or the word none",
     "SELECT id, CASE WHEN discount IS NULL THEN 'none' ELSE discount END AS d FROM orders", "case_types",
     "SELECT id, CASE WHEN discount IS NULL THEN 'none' ELSE CAST(discount AS VARCHAR(40)) END AS d FROM orders", False, ERR),
    ("eq_null", "orders with no discount", "SELECT id FROM orders WHERE discount = NULL", "null",
     "SELECT id FROM orders WHERE discount IS NULL", False, "differs"),
    ("like_no_wildcard", "customers whose city contains 'un'", "SELECT id FROM customers WHERE city LIKE 'un'", "like",
     "SELECT id FROM customers WHERE city LIKE '%un%'", False, "differs"),
    ("agg_in_where", "customers whose orders add up to more than 20000",
     "SELECT customer_id FROM orders WHERE SUM(amount) > 20000 GROUP BY customer_id", "where",
     "SELECT customer_id FROM orders GROUP BY customer_id HAVING SUM(amount) > 20000", False, ERR),
    ("or_value", "orders that are paid or shipped", "SELECT id FROM orders WHERE status = 'paid' OR 'shipped'", "or",
     "SELECT id FROM orders WHERE status IN ('paid', 'shipped')", False, ERR),
    ("last_value", "every order with the last order's amount", "SELECT id, LAST_VALUE(amount) OVER (ORDER BY id) AS last_amount FROM orders",
     "win_last_value",
     "SELECT id, LAST_VALUE(amount) OVER (ORDER BY id ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING) AS last_amount FROM orders",
     False, "differs"),
    ("dq_value", "orders that are paid", "SELECT id FROM orders WHERE status = \"paid\"", "quotes",
     "SELECT id FROM orders WHERE status = 'paid'", False, ERR),
    ("plus_label", "a label like 'Order #1' for every order", "SELECT id, 'Order #' + id AS label FROM orders", "concat",
     "SELECT id, CONCAT('Order #', id) AS label FROM orders", False, ERR),
    ("pipes_names", "full name of every customer", "SELECT id, first_name || ' ' || last_name AS full_name FROM customers", "dialect",
     "SELECT id, first_name + ' ' + last_name AS full_name FROM customers", False, ERR),
    ("recursion_deep", "the numbers 1 to 500", "WITH n(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM n WHERE x < 500) SELECT x FROM n",
     "cte_depth", "WITH n(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM n WHERE x < 500) SELECT x FROM n OPTION (MAXRECURSION 1000)",
     False, ERR),
    ("union_inner_order", "customer ids and ordering customer ids",
     "SELECT id FROM customers ORDER BY id UNION SELECT customer_id FROM orders", "order",
     "SELECT id FROM customers UNION SELECT customer_id FROM orders", False, ERR),
    ("offset_alone", "every order after the first five", "SELECT id FROM orders ORDER BY id OFFSET 5", "dialect",
     "SELECT id FROM orders ORDER BY id OFFSET 5 ROWS", True, ERR),
    ("star_dup", "orders with their customers",
     "SELECT * FROM (SELECT * FROM orders o JOIN customers c ON c.id = o.customer_id WHERE o.id > 2) AS x", "star_dup", None, False, ERR),
    ("limit_in_sub", "the two biggest orders", "SELECT id FROM orders WHERE id IN (SELECT id FROM orders ORDER BY amount DESC LIMIT 2)",
     "in_limit", "SELECT id FROM orders WHERE id IN (SELECT TOP (2) id FROM orders ORDER BY amount DESC)", False, ERR),
    ("rec_text", "a growing line of x",
     "WITH p(n, s) AS (SELECT 1, CAST('x' AS VARCHAR(1)) UNION ALL SELECT n + 1, s + 'yy' FROM p WHERE n < 5) SELECT s FROM p",
     "cte_width",
     "WITH p(n, s) AS (SELECT 1, CAST('x' AS VARCHAR(1000)) UNION ALL SELECT n + 1, CAST(s + 'yy' AS VARCHAR(1000)) FROM p WHERE n < 5) "
     "SELECT s FROM p", False, ERR),
]

# (id, requirement, the person's statement, topic, the correct T-SQL statement, the query that shows its effect, DBaba rewrites it?)
CHANGES = [
    ("update_limit", "mark the two oldest paid orders archived",
     "UPDATE orders SET status = 'archived' WHERE status = 'paid' ORDER BY order_date LIMIT 2", "change_limit",
     "WITH x AS (SELECT TOP (2) * FROM orders WHERE status = 'paid' ORDER BY order_date) UPDATE x SET status = 'archived'",
     "SELECT id, status FROM orders ORDER BY id", True),
    ("delete_limit", "delete one of the returns", "DELETE FROM returns WHERE quantity = 1 LIMIT 1", "change_limit",
     "DELETE TOP (1) FROM returns WHERE quantity = 1", "SELECT COUNT(*) FROM returns WHERE quantity = 1", True),
    ("delete_using", "delete the payments of shipped orders",
     "DELETE FROM payments USING orders WHERE orders.id = payments.order_id AND orders.status = 'shipped'", "delete_join_syntax",
     "DELETE p FROM payments p JOIN orders o ON o.id = p.order_id WHERE o.status = 'shipped'", "SELECT id FROM payments ORDER BY id", True),
    ("update_join", "set each order's status to its customer's city",
     "UPDATE orders o JOIN customers c ON c.id = o.customer_id SET o.status = c.city", "update_join_syntax",
     "UPDATE o SET o.status = c.city FROM orders o JOIN customers c ON c.id = o.customer_id", "SELECT id, status FROM orders ORDER BY id",
     True),
    ("on_dup", "add or rename category 9",
     "INSERT INTO categories (id, name) VALUES (9, 'Games') ON DUPLICATE KEY UPDATE name = 'Games'", "dialect",
     "MERGE categories AS c USING (SELECT 9 AS id, 'Games' AS name) AS s ON c.id = s.id WHEN MATCHED THEN UPDATE SET name = s.name "
     "WHEN NOT MATCHED THEN INSERT (id, name) VALUES (s.id, s.name);", "SELECT id, name FROM categories ORDER BY id", False),
    ("insert_ignore", "add category 9 unless it is there", "INSERT IGNORE INTO categories (id, name) VALUES (9, 'Games')", "dialect",
     "INSERT INTO categories (id, name) SELECT 9, 'Games' WHERE NOT EXISTS (SELECT 1 FROM categories WHERE id = 9)",
     "SELECT id, name FROM categories ORDER BY id", False),
    ("replace_keeps", "rename product 7", "REPLACE INTO products (id, name) VALUES (7, 'Pager Two')", "dialect",
     "UPDATE products SET name = 'Pager Two' WHERE id = 7", "SELECT id, name, price FROM products ORDER BY id", False),
]

# T-SQL people write that is already right: no error or wrong finding
VALID = [
    "SELECT id, first_name + ' ' + last_name AS full_name FROM customers",
    "SELECT id, CONCAT(first_name, ' ', last_name) AS full_name FROM customers",
    "SELECT SUM(CASE WHEN status = 'paid' THEN 1 ELSE 0 END) AS paid FROM orders",
    "SELECT customer_id, SUM(amount) AS total FROM orders GROUP BY customer_id HAVING SUM(amount) > 1000",
    "SELECT COUNT(*) FROM (SELECT id FROM orders WHERE status = 'paid') AS x",
    "SELECT id FROM orders WHERE id IN (SELECT TOP (2) id FROM orders ORDER BY amount DESC)",
    "SELECT id, ISNULL(discount, 0) AS discount FROM orders",
    "SELECT id FROM orders ORDER BY id OFFSET 2 ROWS FETCH NEXT 3 ROWS ONLY",
    "SELECT id FROM orders ORDER BY id OFFSET 5 ROWS",
    "SELECT id FROM customers EXCEPT SELECT customer_id FROM orders",
    "WITH n(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM n WHERE x < 3) SELECT x FROM n",
    "WITH n(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM n WHERE x < 500) SELECT x FROM n OPTION (MAXRECURSION 1000)",
    "UPDATE o SET status = c.city FROM orders o JOIN customers c ON c.id = o.customer_id WHERE c.id = 1",
    "UPDATE orders SET orders.status = 'closed' WHERE id = 1",
    "DELETE p FROM payments p JOIN orders o ON o.id = p.order_id WHERE o.status = 'cancelled'",
    "SELECT id FROM customers WHERE id IN (SELECT customer_id FROM orders) ORDER BY id",
    "SELECT id FROM orders WHERE amount > ANY (SELECT amount FROM orders WHERE status = 'paid')",
    "SELECT TOP (3) id, discount FROM orders ORDER BY CASE WHEN discount IS NULL THEN 1 ELSE 0 END, discount",
    "SELECT status, SUM(amount) AS s, SUM(SUM(amount)) OVER () AS grand FROM orders GROUP BY status",
    "SELECT id, 1.0 * amount / NULLIF(shipping, 0) AS ratio FROM orders",
    "SELECT id, TRY_CAST(sku AS INT) AS n FROM products",
    "SELECT id, LAG(amount) OVER (ORDER BY id) AS prev FROM orders",
    "UPDATE TOP (1) returns SET reason = 'x' WHERE quantity = 1",
    "SELECT id, CAST(discount AS VARCHAR(20)) FROM orders",
    "SELECT id FROM orders WITH (NOLOCK) WHERE status = 'paid'",
    "MERGE categories AS c USING (SELECT 9 AS id, 'Games' AS name) AS s ON c.id = s.id WHEN MATCHED THEN UPDATE SET name = s.name "
    "WHEN NOT MATCHED THEN INSERT (id, name) VALUES (s.id, s.name);",
]

# refused in the lab, said as a check: "paid" may really be a column there (a quoted name is valid T-SQL), so DBaba asks
SAID_AS_CHECK = {"dq_value"}

OTHER_ENGINES = re.compile(r"\berror (1\d{3}|[2-4]\d{3})\b|\b42[0-9A-Z]\d\d\b|MySQL stops|PostgreSQL refuses|MySQL refuses|"
                           r"PostgreSQL stops|MariaDB stops|MySQL error|MariaDB error|on PostgreSQL, not text|doesn't exist on PostgreSQL")


@pytest.fixture(scope="module")
def ms():
    if not MSSQL["port"]:
        pytest.skip("needs SQL Server (TEST_MSSQL_PORT)")
    eng = Engine(MSSQL).open()
    S.build(eng, LAB_DB)
    yield eng
    eng.conn.close()


def _rows(eng, sql, ordered):
    return S.rows(eng, sql, ordered=ordered)


def _try(eng, sql, ordered):
    try:
        return _rows(eng, sql, ordered)
    except Exception:  # noqa: BLE001 - any refusal from the server
        return ERR


# ---- the rule lab: fresh tables t, u, g in their own database, the lines run the way they were stored
def _val(v):
    from decimal import Decimal

    if isinstance(v, Decimal):
        return float(v) if v != v.to_integral() or "." in str(v) else int(v)
    if isinstance(v, bytes):
        return v.hex()
    if hasattr(v, "isoformat"):
        return v.isoformat()
    return v


def _msg(exc):
    m = exc.args[1] if len(exc.args) > 1 else exc.args[0] if exc.args else exc
    if isinstance(m, bytes):
        m = m.decode("utf-8", "replace")
    return re.split(r"DB-Lib error message", str(m))[0].replace("\n", " ").strip()


def _rule_cursor(eng, setup):
    cur = eng.conn.cursor()
    cur.execute(f"IF DB_ID('{RULE_DB}') IS NULL CREATE DATABASE {RULE_DB}")
    cur.execute(f"USE {RULE_DB}")
    for x in ("u", "t", "g", "t2"):
        cur.execute(f"DROP TABLE IF EXISTS {x}")
    for s in setup:
        cur.execute(s)
    return cur


def _plan(cur, last):
    cur.execute("SET SHOWPLAN_ALL ON")
    try:
        cur.execute(last)
        rows = cur.fetchall()
    finally:
        cur.execute("SET SHOWPLAN_ALL OFF")
    out = []
    for r in rows:
        if r[4]:                                           # PhysicalOp, and the table.index it reads (a primary key's name left out)
            m = re.search(r"OBJECT:\(\[[^\]]+\]\.\[[^\]]+\]\.\[(\w+)\](?:\.\[(\w+)\])?", r[6] or "")
            ix = m.group(2) if m and m.group(2) and not m.group(2).startswith("PK__") else None
            out.append(r[4] + (" " + m.group(1) + ("." + ix if ix else "") if m else ""))
    return out


def _run_line(eng, setup, sql):
    cur = _rule_cursor(eng, setup)
    try:
        if SP in sql:
            pre, last = sql.split(SP)
            for part in [p for p in pre.split(";\n") if p.strip()]:
                cur.execute(part)
            return _plan(cur, last)
        rows = None
        for part in sql.split(";\n"):
            cur.execute(part)
            try:
                rows = cur.fetchall()
            except Exception:  # noqa: BLE001 - a statement with no rows
                pass
        return [[_val(v) for v in r] for r in (rows or [])]
    except Exception as exc:  # noqa: BLE001
        return {"error": _msg(exc)}
    finally:
        try:
            eng.conn.rollback()
        except Exception:  # noqa: BLE001
            pass
        cur.execute(f"USE {LAB_DB}")
        cur.close()


def test_every_mysql_and_postgresql_query_rule_is_rechecked_on_sql_server():
    ms_rules = E.dialect("sqlserver")["query_rules"]
    for fam in ("mysql", "postgresql"):
        missing = set(E.dialect(fam)["query_rules"]) - set(ms_rules)
        assert not missing, (fam, missing)
    assert E.query_family("sqlserver") == "sqlserver" and E.dialect("sqlserver")["query_rules_proven"]
    for key, r in ms_rules.items():
        assert r["proven"] == ["sqlserver"] and r.get("says") and r.get("says_hi"), key
        assert r.get("lab") or key in ("lock_scan", "gap_locks", "deadlock"), key   # locking: night 4 (transactions)


def test_every_query_rule_lab_line_holds(ms):
    """Each stored lab line, run again on SQL Server now: the stored result is what SQL Server does."""
    d = E.dialect("sqlserver")
    setup = d["query_lab_setup"]
    for key, r in d["query_rules"].items():
        for sql, want in r.get("lab", []):
            got = _run_line(ms, setup, sql)
            if isinstance(want, dict) or SP in sql or "ORDER BY" in sql.upper():
                assert got == want, (key, sql, got)
            else:
                assert sorted(map(str, got)) == sorted(map(str, want)), (key, sql, got)


def test_the_bank_has_enough_problems():
    assert len(P) + len(CHANGES) >= 30
    assert len({p[0] for p in P} | {c[0] for c in CHANGES}) == len(P) + len(CHANGES)


@pytest.mark.parametrize("pid,words,wrong,topic,fix,ordered,lab", P, ids=[p[0] for p in P])
def test_dbaba_finds_and_fixes_on_sql_server(ms, pid, words, wrong, topic, fix, ordered, lab):
    got_wrong = _try(ms, wrong, ordered)
    if lab == ERR:
        assert got_wrong == ERR, (pid, got_wrong)
    elif fix:
        right = _rows(ms, fix, ordered)
        assert (got_wrong == right) == (lab == "same"), (pid, got_wrong, right)
    res = sqlcorrect.check(wrong, intent=words, engine="sqlserver")
    found = [f for f in res["findings"] if f["topic"] == topic]
    assert found, (pid, [(f["topic"], f["title_en"]) for f in res["findings"]])
    if lab == ERR and pid not in SAID_AS_CHECK:
        assert any(f["kind"] == "error" for f in found), (pid, found)            # SQL Server refuses it: said as an error
    for f in res["findings"]:
        assert not OTHER_ENGINES.search(f["title_en"] + " " + f["fix_en"]), (pid, f["title_en"], f["fix_en"][:300])
    if fix:
        right = _rows(ms, fix, ordered)
        offered = [res.get("corrected")] + [g for g in res.get("guesses", []) if isinstance(g, str) and g.lstrip().upper().startswith(("SELECT", "WITH"))]
        assert any(o and _try(ms, re.sub(r"/\*.*?\*/", "", o), ordered) == right for o in offered), (pid, offered, right)


@pytest.mark.parametrize("cid,words,wrong,topic,fix,probe,rewrites", CHANGES, ids=[c[0] for c in CHANGES])
def test_changes_are_rewritten_in_sql_servers_words(ms, cid, words, wrong, topic, fix, probe, rewrites):
    def effect(sql):
        ms.begin()
        try:
            ms.run(sql)
            return _rows(ms, probe, True)
        except Exception:  # noqa: BLE001
            return ERR
        finally:
            ms.rollback()

    before = _rows(ms, probe, True)
    assert effect(fix) not in (ERR, before), cid                            # the correct statement runs and changes something
    assert effect(wrong) == ERR, cid                                         # SQL Server refuses the person's words
    res = sqlcorrect.check(wrong, intent=words, engine="sqlserver")
    found = [f for f in res["findings"] if f["topic"] == topic]
    assert found and all(f["kind"] == "error" for f in found), (cid, res["findings"])
    for f in res["findings"]:
        assert not OTHER_ENGINES.search(f["title_en"] + " " + f["fix_en"]), (cid, f["title_en"], f["fix_en"][:300])
    if rewrites:
        assert res["corrected"] and effect(res["corrected"]) == effect(fix), (cid, res["corrected"])
    assert _rows(ms, probe, True) == before


@pytest.mark.parametrize("sql", VALID)
def test_valid_t_sql_gets_no_error_or_wrong(ms, sql):
    ms.begin()
    try:
        ms.run(sql)                                        # it runs on SQL Server
    finally:
        ms.rollback()
    res = sqlcorrect.check(sql, engine="sqlserver")
    sure = [f for f in res["findings"] if f["kind"] in ("error", "wrong")]
    assert not sure, (sql, sure)


def test_the_same_queries_still_get_the_other_databases_answers():
    """Rule A both ways: what SQL Server accepts is still a mistake on the database that refuses it."""
    assert any(f["topic"] == "concat" for f in sqlcorrect.check(VALID[0], engine="mysql")["findings"])
    assert any(f["topic"] == "dialect" for f in sqlcorrect.check(VALID[5], engine="postgresql")["findings"])
    assert any(f["topic"] == "change_limit" for f in sqlcorrect.check(CHANGES[0][2], engine="postgresql")["findings"])


def test_a_long_walk_gets_its_maxrecursion(ms):
    res = sqlcorrect.check(P[[p[0] for p in P].index("recursion_deep")][2], engine="sqlserver")
    assert "OPTION (MAXRECURSION" in (res["corrected"] or ""), res
    assert len(ms.run(res["corrected"])) == 500


def test_earlier_nights_banks_speak_sql_server_once_it_is_named():
    """Every night's query bank: with SQL Server named, no finding quotes MySQL's or PostgreSQL's error numbers, in English or Hindi."""
    import importlib

    seen = 0
    for n in [str(i) for i in range(1, 16)]:
        for p in importlib.import_module(f"tests.practice.test_night{n}").P:
            wrong = p[2]
            if not isinstance(wrong, str):
                continue
            for f in sqlcorrect.check(wrong, intent=p[1], engine="sqlserver")["findings"]:
                seen += 1
                text = " ".join((f["title_en"], f["fix_en"], f["title_hi"], f.get("fix_hi") or ""))
                assert not OTHER_ENGINES.search(text), (n, p[0], f["title_en"], text[:400])
    assert seen > 600


def test_the_lab_rules_say_what_sql_server_does():
    rules = E.dialect("sqlserver")["query_rules"]
    assert rules["having_alias"]["behaviour"] == "error" and rules["alias_where"]["behaviour"] == "error"
    assert rules["recursion_limit"]["behaviour"] == "limit_100"
    assert rules["plus_on_text"]["behaviour"] == "concat" and rules["int_division"]["behaviour"] == "truncates"
    assert any("MAXRECURSION" in str(x[1]) or "100" in str(x[1]) for x in rules["recursion_limit"]["lab"])
