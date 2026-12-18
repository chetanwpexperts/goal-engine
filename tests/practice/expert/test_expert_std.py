"""Batch 4 lab: every answer DBaba gives for the standard-SQL topics (built from the fresh questions in questions.py) is
run on MySQL 8.4 or MariaDB, PostgreSQL 16 and SQL Server, and what it says happens is what happens: rows, errors and
plans."""

import re

import pytest

from app.products.dbaba import sqlexpert as X
from tests.practice.expert import questions as Q
from tests.practice.expert.test_expert_lab import Lab, built, statements

ALL4 = "Checked on MySQL 8, MariaDB, PostgreSQL, SQL Server."


def _open(which):
    try:
        return Lab(which)
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"database not running here: {exc}")


@pytest.fixture(params=["my", "pg", "ms"])
def any4(request):
    lb = _open(request.param)
    yield lb
    lb.close()


def answer(topic, label, question=None):
    return built(question or Q.STD_TOPICS[topic], topic, label)


def fails(e, sql):
    try:
        e.run(sql)
    except Exception as exc:  # noqa: BLE001
        return str(exc)
    return ""


def ints(rows):
    return [tuple(int(v) if v is not None else None for v in r) for r in rows]


def dates(rows):
    return [(int(r[0]), str(r[1])[:10], str(r[2])[:10]) for r in rows]


def test_every_batch4_reply_says_where_it_was_checked():
    for topic, q in Q.STD_TOPICS.items():
        assert X.match(q)["topic"] == topic
        assert ALL4 in X.reply(X.match(q), q)[0], topic


# ---------------------------------------------------------------- 31
def test_not_in_with_a_null_returns_nothing_and_both_rewrites_work(any4):
    e = any4.e
    any4.table("xl_staff", "emp_id INT")
    any4.table("xl_leavers", "emp_ref INT")
    e.run("INSERT INTO xl_staff VALUES (1), (2), (3)")
    e.run("INSERT INTO xl_leavers VALUES (2), (NULL)")
    trap, safe1, safe2 = statements(answer("not_in_null", any4.label)["sql"])
    assert e.run(trap) == [] or list(e.run(trap)) == []
    assert sorted(ints(e.run(safe1))) == [(1,), (3,)]
    assert sorted(ints(e.run(safe2))) == [(1,), (3,)]
    assert ints(e.run("SELECT emp_id FROM xl_staff WHERE emp_id IN (SELECT emp_ref FROM xl_leavers)")) == [(2,)]


# ---------------------------------------------------------------- 32
def test_alias_rules_and_logical_order(any4):
    e = any4.e
    any4.table("xl_sales", "region VARCHAR(10), amount INT")
    e.run("INSERT INTO xl_sales VALUES ('n', 50), ('n', 60), ('s', 10)")
    out = answer("logical_order", any4.label)
    bad, derived, having = statements(out["sql"])
    assert fails(e, bad)                                                          # alias in WHERE: all four refuse
    assert ints(e.run(derived)) == [(120,)]
    assert [(r[0], int(r[1])) for r in e.run(having)] == [("n", 110)]
    alias_having = "SELECT region, SUM(amount) AS total FROM xl_sales GROUP BY region HAVING total > 100"
    alias_group = "SELECT region AS r, SUM(amount) AS total FROM xl_sales GROUP BY r"
    if any4.label in ("mysql", "mariadb"):
        assert not fails(e, alias_having) and not fails(e, alias_group)
    elif any4.label == "postgresql":
        assert "does not exist" in fails(e, alias_having) and not fails(e, alias_group)
    else:
        assert "207" in fails(e, alias_having) and "207" in fails(e, alias_group)
    # windows after WHERE, DISTINCT after windows
    assert sorted(ints(e.run("SELECT amount, ROW_NUMBER() OVER (ORDER BY amount) FROM xl_sales WHERE amount > 20"))) == \
        [(50, 1), (60, 2)]
    assert sorted((r[0], int(r[1])) for r in e.run("SELECT DISTINCT region, COUNT(*) OVER () FROM xl_sales")) == \
        [("n", 3), ("s", 3)]
    assert ALIAS_WORDS[any4.label] in out["points"]["en"][2]


ALIAS_WORDS = {"mysql": "GROUP BY and HAVING", "mariadb": "GROUP BY and HAVING", "postgresql": "not in HAVING",
               "sqlserver": "error 207"}


# ---------------------------------------------------------------- 33
def test_relational_division_both_forms_and_the_edges(any4):
    e = any4.e
    any4.table("xl_student_courses", "student_id INT, course VARCHAR(20)")
    any4.table("xl_core_courses", "course VARCHAR(20)")
    e.run("INSERT INTO xl_student_courses VALUES (1,'sql'),(1,'py'),(1,'go'),(2,'sql'),(2,'sql'),(3,'sql'),(3,'py'),(3,'py')")
    e.run("INSERT INTO xl_core_courses VALUES ('sql'), ('py')")
    nested, counted = statements(answer("relational_division", any4.label)["sql"])
    assert ints(e.run(nested)) == [(1,), (3,)]
    assert sorted(ints(e.run(counted))) == [(1,), (3,)]
    plain = counted.replace("COUNT(DISTINCT c.course)", "COUNT(*)").replace("COUNT(DISTINCT course)", "COUNT(*)")
    assert sorted(ints(e.run(plain))) == [(1,), (2,)]                         # the COUNT(*) trap from the answer
    e.run("INSERT INTO xl_core_courses VALUES ('java')")
    assert ints(e.run(nested)) == [] and ints(e.run(counted)) == []           # the list changed: answer changed
    e.run("DELETE FROM xl_core_courses")
    assert ints(e.run(nested)) == [(1,), (2,), (3,)] and ints(e.run(counted)) == []   # empty list: they differ


# ---------------------------------------------------------------- 34
def test_interval_merge_and_the_lag_mistake(any4):
    e = any4.e
    any4.table("xl_stays", "guest_id INT, check_in DATE, check_out DATE")
    e.run("INSERT INTO xl_stays VALUES (1,'2026-01-01','2026-01-10'),(1,'2026-01-08','2026-01-20'),(1,'2026-01-21','2026-01-25'),"
          "(1,'2026-02-01','2026-02-28'),(1,'2026-02-03','2026-02-05'),(1,'2026-02-10','2026-02-12'),"
          "(2,'2026-01-05','2026-01-06'),(2,'2026-01-09','2026-01-09')")
    sql = answer("interval_merge", any4.label)["sql"]
    want = [(1, "2026-01-01", "2026-01-25"), (1, "2026-02-01", "2026-02-28"), (2, "2026-01-05", "2026-01-06"),
            (2, "2026-01-09", "2026-01-09")]
    assert dates(e.run(sql.rstrip(";"))) == want
    lag = re.sub(r"MAX\(check_out\) OVER \(PARTITION BY guest_id ORDER BY check_in, check_out\s+ROWS BETWEEN UNBOUNDED "
                 r"PRECEDING AND 1 PRECEDING\)", "LAG(check_out) OVER (PARTITION BY guest_id ORDER BY check_in, check_out)", sql)
    assert lag != sql
    assert (1, "2026-02-10", "2026-02-12") in dates(e.run(lag.rstrip(";")))


# ---------------------------------------------------------------- 35
def test_default_range_frame_shares_the_total_on_ties(any4):
    e = any4.e
    any4.table("xl_payments", "pay_id INT, paid_on DATE, fee INT")
    e.run("INSERT INTO xl_payments VALUES (1,'2026-01-01',10),(2,'2026-01-02',5),(3,'2026-01-02',7),(4,'2026-01-03',1)")
    sql = answer("range_vs_rows", any4.label)["sql"]
    rows = [(int(r[0]), int(r[3]), int(r[4])) for r in e.run(sql.rstrip(";"))]
    assert rows == [(1, 10, 10), (2, 22, 15), (3, 22, 22), (4, 23, 23)]


# ---------------------------------------------------------------- 36
SCD_DDL = {"mysql": "plan_key INT AUTO_INCREMENT PRIMARY KEY", "mariadb": "plan_key INT AUTO_INCREMENT PRIMARY KEY",
           "postgresql": "plan_key INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY", "sqlserver": "plan_key INT IDENTITY PRIMARY KEY"}


def _scd_tables(lb):
    lb.table("xl_dim_plans", SCD_DDL[lb.label] + ", plan_code INT, price_band VARCHAR(10), valid_from DATE, valid_to DATE, "
                                                 "is_current INT")
    lb.table("xl_stage_plans", "plan_code INT, price_band VARCHAR(10)")
    lb.e.run("INSERT INTO xl_dim_plans (plan_code, price_band, valid_from, valid_to, is_current) VALUES "
             "(1,'gold','2025-01-01',NULL,1),(2,'basic','2025-01-01',NULL,1),(3,'gold','2025-01-01',NULL,1)")
    lb.e.run("INSERT INTO xl_stage_plans VALUES (1,'gold'),(2,'plat'),(4,'basic')")


def _scd_state(e):
    return [(int(r[0]), r[1], int(r[2]), r[3] is None)
            for r in e.run("SELECT plan_code, price_band, is_current, valid_to FROM xl_dim_plans ORDER BY plan_code, plan_key")]


SCD_WANT = [(1, "gold", 1, True), (2, "basic", 0, False), (2, "plat", 1, True), (3, "gold", 1, True), (4, "basic", 1, True)]


def test_scd2_closes_the_old_row_and_opens_the_new_one(any4):
    _scd_tables(any4)
    e = any4.e
    out = answer("scd2_merge", any4.label, Q.SCD2.replace("We use PostgreSQL 16.", f"We use {X.LABEL[any4.label]}."))
    parts = [s for s in statements(out["sql"]) if not re.match(r"(START TRANSACTION|BEGIN|COMMIT)\b", s, re.I)]
    e.begin()
    for s in parts:
        e.run(s)
    e.commit()
    assert _scd_state(e) == SCD_WANT
    if any4.label in ("mysql", "mariadb"):
        assert "1064" in fails(e, "MERGE INTO xl_dim_plans d USING xl_stage_plans s ON d.plan_code = s.plan_code "
                                  "WHEN MATCHED THEN UPDATE SET price_band = s.price_band")
    if any4.label == "postgresql":
        assert "RETURNING" in fails(e, "MERGE INTO xl_dim_plans d USING xl_stage_plans s ON d.plan_code = s.plan_code "
                                       "WHEN MATCHED THEN UPDATE SET is_current = 1 RETURNING d.plan_code")


def test_scd2_mistake_insert_first_loses_the_change(any4):
    if any4.label == "sqlserver":
        pytest.skip("SQL Server's answer is one MERGE; the two-step order is the other databases' answer")
    _scd_tables(any4)
    e = any4.e
    upd, ins = [s for s in statements(answer("scd2_merge", any4.label, Q.SCD2.replace(
        "We use PostgreSQL 16.", f"We use {X.LABEL[any4.label]}."))["sql"]) if s.upper().startswith(("UPDATE", "INSERT"))]
    e.run(ins)
    e.run(upd)
    assert (2, "plat", 1, True) not in _scd_state(e)                         # the new band never got a row


def test_scd2_not_equal_misses_a_change_from_null(any4):
    _scd_tables(any4)
    e = any4.e
    e.run("UPDATE xl_dim_plans SET price_band = NULL WHERE plan_code = 3")
    e.run("INSERT INTO xl_stage_plans VALUES (3, 'gold')")
    assert ints(e.run("SELECT COUNT(*) FROM xl_dim_plans d JOIN xl_stage_plans s ON s.plan_code = d.plan_code "
                      "WHERE d.plan_code = 3 AND d.price_band <> s.price_band")) == [(0,)]


# ---------------------------------------------------------------- 37
def test_last_value_default_frame_bug_and_the_fix(any4):
    e = any4.e
    any4.table("xl_visits", "visitor_id INT, seen_at DATE, source VARCHAR(10)")
    e.run("INSERT INTO xl_visits VALUES (1,'2026-01-01','ads'),(1,'2026-01-02','mail'),(1,'2026-01-03','seo'),"
          "(2,'2026-01-05','mail')")
    fixed = statements(answer("first_last_value", any4.label)["sql"])[0]
    assert [(int(r[0]), r[1], r[2]) for r in e.run(fixed)] == [(1, "ads", "seo"), (2, "mail", "mail")]
    bug = ("SELECT LAST_VALUE(source) OVER (PARTITION BY visitor_id ORDER BY seen_at) FROM xl_visits "
           "WHERE visitor_id = 1 ORDER BY seen_at")
    assert [r[0] for r in e.run(bug)] == ["ads", "mail", "seo"]


# ---------------------------------------------------------------- 38
def _plan(lb, sql):
    e = lb.e
    if lb.label == "mysql":
        return e.run("EXPLAIN FORMAT=TREE " + sql)[0][0]
    if lb.label == "mariadb":
        return " ".join(str(r[-1]) for r in e.run("EXPLAIN " + sql))
    if lb.label == "postgresql":
        return " ".join(r[0] for r in e.run("EXPLAIN (COSTS OFF) " + sql))
    cur = e.conn.cursor()
    cur.execute("SET SHOWPLAN_TEXT ON")
    try:
        cur.execute(sql)
        text = []
        while True:
            try:
                text += [str(r[0]) for r in cur.fetchall()]
            except Exception:  # noqa: BLE001
                pass
            if not cur.nextset():
                break
    finally:
        cur.execute("SET SHOWPLAN_TEXT OFF")
    return " ".join(text)


def test_anti_join_forms_agree_and_plans_match_the_answer(any4):
    e = any4.e
    any4.table("xl_shops", "id INT PRIMARY KEY")
    any4.table("xl_sales_rows", "id INT PRIMARY KEY, shop_id INT, shop_nn INT NOT NULL")
    n = 20000
    if any4.label == "postgresql":
        e.run(f"INSERT INTO xl_shops SELECT g FROM generate_series(1, {n}) g")
    elif any4.label == "sqlserver":
        e.run(f"INSERT INTO xl_shops SELECT TOP {n} ROW_NUMBER() OVER (ORDER BY (SELECT 1)) FROM sys.all_objects a "
              f"CROSS JOIN sys.all_objects b")
    else:
        e.run("SET SESSION " + ("cte_max_recursion_depth" if any4.label == "mysql" else "max_recursive_iterations") + " = 100000")
        e.run(f"INSERT INTO xl_shops WITH RECURSIVE s(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM s WHERE n < {n}) SELECT n FROM s")
    e.run("INSERT INTO xl_sales_rows SELECT id, id * 2, id * 2 FROM xl_shops")
    e.run("CREATE INDEX ix_xl_sr_shop ON xl_sales_rows (shop_id)")
    e.run("CREATE INDEX ix_xl_sr_nn ON xl_sales_rows (shop_nn)")
    e.run({"postgresql": "ANALYZE xl_sales_rows", "sqlserver": "UPDATE STATISTICS xl_sales_rows"}.get(
        any4.label, "ANALYZE TABLE xl_shops, xl_sales_rows"))
    not_exists, left_join = statements(answer("anti_join", any4.label)["sql"])[:2]
    count = lambda q: e.run(q.replace("SELECT x.id", "SELECT COUNT(*)", 1))[0][0]  # noqa: E731
    assert int(count(not_exists)) == int(count(left_join)) == n // 2
    nn = lambda q: q.replace("shop_id", "shop_nn")  # noqa: E731
    lab = any4.label
    if lab == "mysql":
        assert "antijoin" in _plan(any4, not_exists) and "antijoin" in _plan(any4, nn(not_exists))
        assert "antijoin" not in _plan(any4, left_join) and "antijoin" in _plan(any4, nn(left_join))
        notin = "SELECT x.id FROM xl_shops AS x WHERE x.id NOT IN (SELECT shop_id FROM xl_sales_rows)"
        assert "antijoin" not in _plan(any4, notin) and "antijoin" in _plan(any4, nn(notin))
    elif lab == "mariadb":
        assert "Not exists" in _plan(any4, nn(left_join)) and "Not exists" not in _plan(any4, left_join)
    elif lab == "postgresql":
        for q in (not_exists, left_join, nn(not_exists), nn(left_join)):
            assert "Anti Join" in _plan(any4, q)
        notin = "SELECT x.id FROM xl_shops AS x WHERE x.id NOT IN (SELECT shop_nn FROM xl_sales_rows)"
        assert "Anti Join" not in _plan(any4, notin) and "SubPlan" in _plan(any4, notin)
    else:
        assert "Left Anti Semi Join" in _plan(any4, not_exists)
        lj = _plan(any4, left_join)
        assert "Left Outer Join" in lj and "Anti Semi" not in lj
        notin = "SELECT x.id FROM xl_shops AS x WHERE x.id NOT IN (SELECT shop_id FROM xl_sales_rows)"
        assert "Row Count Spool" in _plan(any4, notin) and "Row Count Spool" not in _plan(any4, nn(notin))


# ---------------------------------------------------------------- 39
def test_crosstab_shows_zero_for_a_missing_month(any4):
    e = any4.e
    any4.table("xl_monthly", "team VARCHAR(10), mon CHAR(3), sales DECIMAL(12,2)")
    e.run("INSERT INTO xl_monthly VALUES ('a','Jan',10.5),('a','Mar',4),('b','Jan',1),('b','Feb',4),('b','Feb',1),('b','Mar',3)")
    sql = answer("crosstab_zero", any4.label)["sql"]
    rows = [(r[0], *(str(v) for v in r[1:])) for r in e.run(sql.rstrip(";"))]
    assert rows == [("a", "10.50", "0.00", "4.00", "14.50"), ("b", "1.00", "5.00", "3.00", "9.00")]
    no_else = "SELECT team, SUM(CASE WHEN mon = 'Feb' THEN sales END) FROM xl_monthly GROUP BY team ORDER BY team"
    assert e.run(no_else)[0][1] is None
    as_max = "SELECT MAX(CASE WHEN mon = 'Feb' THEN sales ELSE 0.00 END) FROM xl_monthly WHERE team = 'b'"
    assert float(e.run(as_max)[0][0]) == 4.0
    zero = str(e.run("SELECT SUM(CASE WHEN mon = 'Feb' THEN sales ELSE 0 END) FROM xl_monthly WHERE team = 'a'")[0][0])
    assert zero == ("0" if any4.label == "postgresql" else "0.00")


# ---------------------------------------------------------------- 40
def test_median_with_row_number_on_odd_and_even_groups(any4):
    e = any4.e
    any4.table("xl_marks", "batch_id INT, mark INT")
    e.run("INSERT INTO xl_marks VALUES (1,10),(1,40),(1,20),(1,30),(2,5),(2,9),(2,7),(3,8),(4,3),(4,4)")
    sql = answer("median_rownumber", any4.label)["sql"]
    assert [(int(r[0]), float(r[1])) for r in e.run(sql.rstrip(";"))] == [(1, 25.0), (2, 7.0), (3, 8.0), (4, 3.5)]
    intdiv = sql.replace("rn BETWEEN cnt / 2.0 AND cnt / 2.0 + 1", "rn IN ((cnt + 1) / 2, (cnt + 2) / 2)")
    got = [(int(r[0]), float(r[1])) for r in e.run(intdiv.rstrip(";"))]
    if any4.label in ("mysql", "mariadb"):
        assert got == [(1, 30.0), (2, 7.0), (3, 8.0), (4, 4.0)]
    else:
        assert got == [(1, 25.0), (2, 7.0), (3, 8.0), (4, 3.5)]
    plain_avg = sql.replace("AVG(mark * 1.0)", "AVG(mark)")
    last = [float(r[1]) for r in e.run(plain_avg.rstrip(";"))][-1]
    assert last == (3.0 if any4.label == "sqlserver" else 3.5)
