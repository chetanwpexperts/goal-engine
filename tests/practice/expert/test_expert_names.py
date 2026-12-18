"""The person's own names, given in prose (questions.OWN, in my own words): the SQL DBaba writes for them is run on the
real databases against tables with exactly those names, and what it says happens is what happens."""

import time

import pytest

from tests.practice.expert import questions as Q
from tests.practice.expert.test_expert_lab import TS, Lab, _bg, built, statements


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


@pytest.fixture()
def pg():
    lb = _open("pg")
    yield lb
    lb.close()


@pytest.fixture()
def myfam():
    lb = _open("my")
    yield lb
    lb.close()


@pytest.fixture()
def maria():
    lb = _open("my")
    if lb.label != "mariadb":
        lb.close()
        pytest.skip("MariaDB feature; this MySQL-family server is MySQL")
    yield lb
    lb.close()


def answer(topic, label):
    return built(Q.OWN[topic], topic, label)


def state(c, sql):
    """'ok', or the error number (MySQL family) or SQLSTATE (PostgreSQL) a statement gets; the transaction is ended."""
    try:
        c.run(sql)
        c.commit()
        return "ok"
    except Exception as exc:  # noqa: BLE001
        c.rollback()
        a = getattr(exc, "args", ())
        return a[0] if a and isinstance(a[0], int) else (getattr(exc, "sqlstate", None) or str(exc))


def commit(e):
    try:
        e.commit()
    except Exception:  # noqa: BLE001  (SQL Server: no open transaction)
        pass


def rows(r):
    return [tuple(int(v) if isinstance(v, (int, float)) or str(v).isdigit() else v for v in x) for x in r]


# ---------------------------------------------------------------- every engine
def test_top_n_per_group_keeps_ties_on_every_engine(any4):
    lab, e = any4, any4.e
    lab.table("xl_games", "genre_id INT, game_title VARCHAR(20), score INT")
    e.run("INSERT INTO xl_games VALUES (1,'a',5),(1,'b',4),(1,'c',4),(1,'d',3),(2,'e',2)")
    commit(e)
    want = [(1, "a", 5), (1, "b", 4), (1, "c", 4), (2, "e", 2)]
    for st in statements(answer("top_n_per_group", lab.label)["sql"]):
        if st.upper().startswith("CREATE INDEX"):
            e.run(st)
            continue
        assert rows(e.run(st)) == want, (lab.label, st)
    # what the explanation says of the other two, genre 1 (5, 4, 4, 3) and genre 3 (5, 5, 4)
    e.run("INSERT INTO xl_games VALUES (3,'f',5),(3,'g',5),(3,'h',4)")
    commit(e)
    got = {fn: rows(e.run(f"SELECT genre_id, COUNT(*) FROM (SELECT genre_id, {fn}() OVER (PARTITION BY genre_id ORDER BY "
                          f"score DESC) AS rk FROM xl_games) r WHERE rk <= 2 AND genre_id <> 2 GROUP BY genre_id ORDER BY 1"))
           for fn in ("RANK", "ROW_NUMBER", "DENSE_RANK")}
    assert got == {"RANK": [(1, 3), (3, 2)], "ROW_NUMBER": [(1, 2), (3, 2)], "DENSE_RANK": [(1, 3), (3, 3)]}, (lab.label, got)


def test_division_finds_chefs_who_cook_every_needed_dish(any4):
    lab, e = any4, any4.e
    lab.table("xl_chef_dishes", "chef_id INT, dish_no INT")
    lab.table("xl_menu_needed", "dish_no INT")
    e.run("INSERT INTO xl_chef_dishes VALUES (1,10),(1,20),(1,20),(2,10),(2,10),(3,10),(3,20),(3,30)")
    e.run("INSERT INTO xl_menu_needed VALUES (10),(20)")
    commit(e)
    for st in statements(answer("relational_division", lab.label)["sql"]):
        assert sorted(rows(e.run(st))) == [(1,), (3,)], (lab.label, st)


def test_not_in_with_a_null_returns_nothing_and_both_fixes_work(any4):
    lab, e = any4, any4.e
    lab.table("xl_staff", "emp_no INT")
    lab.table("xl_leavers", "emp_no INT")
    e.run("INSERT INTO xl_staff VALUES (1),(2),(3)")
    e.run("INSERT INTO xl_leavers VALUES (2),(NULL)")
    commit(e)
    first, *safe = statements(answer("not_in_null", lab.label)["sql"])
    assert e.run(first) == [] or list(e.run(first)) == []
    for st in safe:
        assert sorted(rows(e.run(st))) == [(1,), (3,)], (lab.label, st)


# ---------------------------------------------------------------- PostgreSQL
def test_exclusion_on_the_persons_columns(pg):
    e = pg.e
    pg.table("xl_bench_slots", "bench_no INT, begins_at TIMESTAMP, finishes_at TIMESTAMP")
    e.commit()
    for st in statements(answer("exclusion_no_overlap", "postgresql")["sql"]):
        assert state(e, st) == "ok", st

    def put(b, s, f):
        return state(e, f"INSERT INTO xl_bench_slots VALUES ({b}, '2025-01-01 {s}', '2025-01-01 {f}')")

    assert put(1, "10:00", "11:00") == "ok"
    assert put(1, "10:30", "11:30") == "23P01"      # overlap on the same bench
    assert put(1, "11:00", "12:00") == "ok"         # back to back
    assert put(2, "10:30", "11:30") == "ok"         # another bench
    assert put(3, "10:00", "10:00") == "23514"      # empty booking: the CHECK
    assert put(3, "10:00", "09:00") == "23514"      # ends before it starts: the CHECK


def test_partial_unique_flag_and_nullable_unique_column(pg):
    e = pg.e
    pg.table("xl_cards", "id INT PRIMARY KEY, member_id INT, is_primary BOOLEAN")
    pg.table("xl_members", "id INT PRIMARY KEY, phone TEXT")
    e.commit()
    for st in statements(answer("partial_unique_nulls", "postgresql")["sql"]):
        assert state(e, st) == "ok", st
    assert [state(e, f"INSERT INTO xl_cards VALUES ({i}, 1, false)") for i in (1, 2, 3)] == ["ok"] * 3
    assert state(e, "INSERT INTO xl_cards VALUES (4, 1, true)") == "ok"
    assert state(e, "INSERT INTO xl_cards VALUES (5, 1, true)") == "23505"
    assert state(e, "INSERT INTO xl_cards VALUES (6, 2, true)") == "ok"
    assert state(e, "UPDATE xl_cards SET is_primary = true WHERE id = 1") == "23505"   # new one first: refused
    e.run("UPDATE xl_cards SET is_primary = false WHERE id = 4")
    assert state(e, "UPDATE xl_cards SET is_primary = true WHERE id = 1") == "ok"      # old one off first: fine
    assert [state(e, f"INSERT INTO xl_members VALUES ({i}, NULL)") for i in (1, 2, 3)] == ["ok"] * 3
    assert state(e, "INSERT INTO xl_members VALUES (4, '98000')") == "ok"
    assert state(e, "INSERT INTO xl_members VALUES (5, '98000')") == "23505"


def test_write_skew_on_a_flag_is_stopped_by_serializable(pg):
    e = pg.e
    pg.table("xl_patrol", "id INT PRIMARY KEY, on_patrol BOOLEAN")
    e.run("INSERT INTO xl_patrol VALUES (1, true), (2, true)")
    e.commit()
    begin, count, update, _ = statements(answer("write_skew_ssi", "postgresql")["sql"])[:4]
    a, b = pg.conn(), pg.conn()
    for c in (a, b):
        c.run(begin)
        assert int(c.run(count)[0][0]) == 2
    a.run(update.replace("$1", "1"))
    b.run(update.replace("$1", "2"))
    assert state(a, "COMMIT") == "ok"
    assert state(b, "COMMIT") == "40001"
    assert int(e.run("SELECT COUNT(*) FROM xl_patrol WHERE on_patrol")[0][0]) == 1


def test_cte_moves_old_rows_once(pg):
    e = pg.e
    pg.table("xl_shipments", "id INT, shipped_at DATE")
    pg.table("xl_shipments_old", "id INT, shipped_at DATE")
    e.run("INSERT INTO xl_shipments VALUES (1,'2022-03-01'),(2,'2022-12-31'),(3,'2023-01-01'),(4,'2024-05-05')")
    e.commit()
    (st,) = statements(answer("cte_move_rows", "postgresql")["sql"])
    assert int(e.run(st)[0][0]) == 2
    e.commit()
    assert rows(e.run("SELECT id FROM xl_shipments ORDER BY id")) == [(3,), (4,)]
    assert rows(e.run("SELECT id FROM xl_shipments_old ORDER BY id")) == [(1,), (2,)]


# ---------------------------------------------------------------- MySQL family
def test_deadlock_fix_queues_the_two_workers(myfam):
    lab, e = myfam, myfam.e
    lab.table("xl_purses", "purse_no INT PRIMARY KEY, amt INT")
    e.run("INSERT INTO xl_purses VALUES (3, 100), (8, 100)")
    e.commit()
    sts = statements(answer("deadlock_order", lab.label)["sql"])
    a, b = lab.conn(), lab.conn()
    for st in sts[:2]:          # worker A: begin + lock both rows in order
        a.run(st)
    t, box = _bg(lambda: [b.run(st) for st in sts])   # worker B waits behind A, no cycle
    time.sleep(0.5)
    for st in sts[2:]:
        a.run(st)
    t.join(15)
    assert box["err"] is None, box["err"]
    assert rows(e.run("SELECT amt FROM xl_purses ORDER BY purse_no")) == [(110,), (110,)]


def test_sargable_rewrite_returns_the_same_rows_and_uses_the_index(myfam):
    lab, e = myfam, myfam.e
    lab.table("xl_bills", "id INT AUTO_INCREMENT PRIMARY KEY, shop_id INT, paid_on DATE, amount INT, note VARCHAR(50)")
    e.run("CREATE INDEX xl_bills_shop_paid ON xl_bills (shop_id, paid_on)")
    for shop in range(1, 21):
        e.run("INSERT INTO xl_bills (shop_id, paid_on, amount) VALUES "
              + ",".join(f"({shop}, DATE '2023-06-01' + INTERVAL {d * 7} DAY, {d})" for d in range(110)))
    e.run("ANALYZE TABLE xl_bills")
    e.commit()
    (st,) = statements(answer("sargable_index", lab.label)["sql"])
    want = e.run("SELECT id FROM xl_bills WHERE YEAR(paid_on) = 2024 AND shop_id = 9 ORDER BY id")
    assert sorted(r[0] for r in e.run(st)) == [r[0] for r in want] and want
    plan = e.run("EXPLAIN " + st)
    cur = e.conn.cursor()
    cur.execute("EXPLAIN " + st)
    names = [d[0] for d in cur.description]
    assert plan[0][names.index("key")] == "xl_bills_shop_paid", plan


def test_union_intersect_precedence(myfam):
    lab, e = myfam, myfam.e
    for t, vals in (("xl_l1", "(1),(2)"), ("xl_l2", "(2),(3)"), ("xl_l3", "(3)")):
        lab.table(t, "phone INT")
        e.run(f"INSERT INTO {t} VALUES {vals}")
    e.commit()
    first, second = statements(answer("intersect_precedence", lab.label)["sql"])
    assert sorted(rows(e.run(first))) == [(1,), (2,), (3,)]     # xl_l1 UNION (xl_l2 INTERSECT xl_l3)
    assert rows(e.run(second)) == [(2,)]


# ---------------------------------------------------------------- MariaDB
def test_versioning_added_to_the_persons_table_answers_as_of(maria):
    e = maria.e
    maria.table("xl_rates", "customer_id INT PRIMARY KEY, rate INT")
    e.run("INSERT INTO xl_rates VALUES (42, 100), (43, 200)")
    e.commit()
    alter, asof, every = statements(answer("system_versioning_asof", "mariadb")["sql"])
    try:
        before = e.run("SELECT NOW(6)")[0][0]
        time.sleep(1.1)
        e.run(alter)
        time.sleep(1.1)
        mid = e.run("SELECT NOW(6)")[0][0]
        time.sleep(1.1)
        e.run("UPDATE xl_rates SET rate = 150 WHERE customer_id = 42")
        e.commit()
        assert rows(e.run(asof.replace("'2025-06-05 15:00:00'", f"'{mid}'"))) == [(42, 100)]
        assert rows(e.run("SELECT rate FROM xl_rates WHERE customer_id = 42")) == [(150,)]
        assert [r[1] for r in e.run(every)] == [100, 150]
        assert e.run(f"SELECT * FROM xl_rates FOR SYSTEM_TIME AS OF TIMESTAMP '{before}'") == [] or \
            list(e.run(f"SELECT * FROM xl_rates FOR SYSTEM_TIME AS OF TIMESTAMP '{before}'")) == []
    finally:
        e.run("ALTER TABLE xl_rates DROP SYSTEM VERSIONING")


def test_period_added_to_the_persons_table(maria):
    e = maria.e
    maria.table("xl_tariffs", "meter_id INT NOT NULL, valid_from DATE NOT NULL, valid_to DATE NOT NULL, tariff INT")
    e.run("INSERT INTO xl_tariffs VALUES (1, '2025-01-01', '2026-01-01', 10)")
    e.commit()
    alter, upd = statements(answer("period_without_overlaps", "mariadb")["sql"])
    e.run(alter)
    assert state(e, "INSERT INTO xl_tariffs VALUES (1, '2025-06-01', '2025-07-01', 11)") == 1062
    assert state(e, "INSERT INTO xl_tariffs VALUES (1, '2026-01-01', '2026-03-01', 12)") == "ok"
    e.run(upd)
    e.commit()
    got = [(str(a), str(b), int(c)) for a, b, c in e.run(
        "SELECT valid_from, valid_to, tariff FROM xl_tariffs WHERE valid_from < '2026-01-01' ORDER BY valid_from")]
    assert got == [("2025-01-01", "2025-04-01", 10), ("2025-04-01", "2025-05-01", 99), ("2025-05-01", "2026-01-01", 10)]


def test_json_generated_column_on_the_persons_table(maria):
    e = maria.e
    maria.table("xl_logs", "id INT AUTO_INCREMENT PRIMARY KEY, body JSON")
    e.run("""INSERT INTO xl_logs (body) VALUES ('{"city": "IN"}'), ('{"city": "US"}'), ('{"x": 1}'), ('{"city": "IN"}')""")
    e.commit()
    alter, query = statements(answer("json_generated_index", "mariadb")["sql"])
    e.run(alter)
    assert rows(e.run(query + " ORDER BY id")) == [(1,), (4,)]


def test_delete_returning_gives_back_the_removed_tokens(maria):
    e = maria.e
    maria.table("xl_tokens", "id INT PRIMARY KEY, expires_at DATETIME")
    e.run("INSERT INTO xl_tokens VALUES (1, NOW() - INTERVAL 1 DAY), (2, NOW() + INTERVAL 1 DAY), (3, NOW() - INTERVAL 2 DAY)")
    e.commit()
    first, batch = statements(answer("delete_returning", "mariadb")["sql"])
    assert sorted(r[0] for r in e.run(first)) == [1, 3]
    assert list(e.run(batch)) == []
    assert rows(e.run("SELECT id FROM xl_tokens")) == [(2,)]


def test_sequence_next_and_previous_value_match(maria):
    e = maria.e
    maria.table("xl_invoices", "invoice_id INT")
    maria.table("xl_invoice_lines", "invoice_id INT")
    e.run("DROP SEQUENCE IF EXISTS xl_invoice_seq")
    try:
        for st in statements(answer("sequence_prev_value", "mariadb")["sql"]):
            e.run(st)
        assert rows(e.run("SELECT invoice_id FROM xl_invoices")) == [(1,)]
        assert rows(e.run("SELECT invoice_id FROM xl_invoice_lines")) == [(1,)]
    finally:
        e.run("DROP SEQUENCE IF EXISTS xl_invoice_seq")
