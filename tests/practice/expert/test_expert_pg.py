"""Batch 2 lab: every PostgreSQL answer DBaba gives (built from the fresh questions in questions.py) is run on a real
PostgreSQL, and what it says happens is what happens: errors, rows, plans and estimates."""

import re
import threading
import time

import pytest

from tests.practice.expert import questions as Q
from tests.practice.expert.test_expert_lab import Lab, built, statements


@pytest.fixture()
def pg():
    try:
        lb = Lab("pg")
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"PostgreSQL not running here: {exc}")
    yield lb
    lb.close()


def answer(topic):
    return built(Q.PG_TOPICS[topic], topic, "postgresql")


def run_all(lab, sql):
    for s in statements(sql):
        lab.e.run(s)


def state_of(fn):
    try:
        fn()
    except Exception as exc:  # noqa: BLE001
        return getattr(exc, "sqlstate", None) or str(exc)
    return "ok"


def plan(lab, sql, seqscan=True):
    cur = lab.e.conn.cursor()
    if not seqscan:
        cur.execute("SET enable_seqscan = off")
    cur.execute("EXPLAIN " + sql)
    out = "\n".join(r[0] for r in cur.fetchall())
    cur.execute("RESET enable_seqscan")
    return out


# ---------------------------------------------------------------- 11
def test_exclusion_refuses_overlaps_and_empty_ranges(pg):
    out = answer("exclusion_no_overlap")
    pg.e.drop(["xl_desk_bookings"])
    pg.tables.append("xl_desk_bookings")
    run_all(pg, out["sql"])                               # extension, table, and the sample booking 10:00-11:00 on desk 1
    ins = lambda d, r: pg.e.run(f"INSERT INTO xl_desk_bookings (desk_id, slot) VALUES ({d}, '{r}')")  # noqa: E731
    assert state_of(lambda: ins(1, "[2025-01-01 10:30, 2025-01-01 10:45)")) == "23P01"
    assert state_of(lambda: ins(1, "[2025-01-01 11:00, 2025-01-01 12:00)")) == "ok"   # back to back
    assert state_of(lambda: ins(2, "[2025-01-01 10:30, 2025-01-01 10:45)")) == "ok"   # another desk
    assert state_of(lambda: ins(1, "empty")) == "23514"
    assert "23P01" in " ".join(out["points"]["en"]) and "42704" in " ".join(out["points"]["en"])


# ---------------------------------------------------------------- 12
def test_jsonpath_rows_lax_mode_and_gin_plan(pg):
    pg.table("xl_events", "id INT PRIMARY KEY, body JSONB")
    pg.e.run("""INSERT INTO xl_events VALUES
      (1, '{"steps":[{"kind":"refund","state":"DONE"}]}'),
      (2, '{"steps":[{"kind":"refund","state":"OPEN"},{"kind":"sale","state":"DONE"}]}'),
      (3, '{"user":{"tier":"gold"},"steps":[{"kind":"x"},{"kind":"refund","state":"DONE","by":7}]}'),
      (4, '{}'),
      (5, '{"steps":{"kind":"refund","state":"DONE"}}')""")
    out = answer("jsonpath_gin")
    sel, idx, contain = statements(out["sql"])
    assert [r[0] for r in pg.e.run(sel + " ORDER BY id")] == [1, 3, 5]          # lax: the single object counts too
    assert [r[0] for r in pg.e.run(contain + " ORDER BY id")] == [1, 3]
    strict = sel.replace("'$.", "'strict $.")
    assert [r[0] for r in pg.e.run(strict + " ORDER BY id")] == [1, 3]
    pg.e.run(idx)
    pg.e.run("INSERT INTO xl_events SELECT g, jsonb_build_object('steps', jsonb_build_array(jsonb_build_object('kind', "
             "'k' || g, 'state', 'v'))) FROM generate_series(10, 3000) g")
    pg.e.run("ANALYZE xl_events")
    assert "Bitmap Index Scan on xl_events_body_gin" in plan(pg, sel, seqscan=False)


# ---------------------------------------------------------------- 13
def _rota(pg):
    pg.table("xl_rota", "nurse_id INT, rota_day DATE, state TEXT, PRIMARY KEY (nurse_id, rota_day)")
    pg.e.run("INSERT INTO xl_rota VALUES (1, '2025-01-01', 'ON'), (2, '2025-01-01', 'ON')")


def _fill(sql, who):
    return sql.replace("$1", "'2025-01-01'").replace("$2", str(who))


def test_write_skew_repeatable_read_vs_serializable(pg):
    out = answer("write_skew_ssi")
    ser, _ = out["sql"].split("-- or, without SERIALIZABLE:")
    count_sql, upd_sql = [s for s in statements(ser) if s.upper().startswith(("SELECT", "UPDATE"))]
    for level, want_active, want_fail in (("REPEATABLE READ", 0, 0), ("SERIALIZABLE", 1, 1)):
        _rota(pg)
        a, b = pg.conn(), pg.conn()
        for c in (a, b):
            c.conn.autocommit = False
            c.run(f"SET TRANSACTION ISOLATION LEVEL {level}")
            assert c.run(_fill(count_sql, 0))[0][0] == 2
        fails = 0
        for c, who in ((a, 1), (b, 2)):
            try:
                c.run(_fill(upd_sql, who))
                c.conn.commit()
            except Exception as exc:  # noqa: BLE001
                assert getattr(exc, "sqlstate", "") == "40001", exc
                c.conn.rollback()
                fails += 1
        assert fails == want_fail, level
        assert pg.e.run("SELECT COUNT(*) FROM xl_rota WHERE state = 'ON'")[0][0] == want_active, level


def test_write_skew_lock_version_keeps_one_on(pg):
    out = answer("write_skew_ssi")
    _, lock = out["sql"].split("-- or, without SERIALIZABLE:")
    pick_sql, upd_sql = [s for s in statements(lock) if s.upper().startswith(("SELECT", "UPDATE"))]
    _rota(pg)
    seen = {}

    def nurse(who, delay):
        c = pg.conn()
        c.conn.autocommit = False
        time.sleep(delay)
        rows = c.run(_fill(pick_sql, who))
        seen[who] = len(rows)
        if len(rows) >= 2:
            c.run(_fill(upd_sql, who))
        time.sleep(0.4)
        c.conn.commit()

    ts = [threading.Thread(target=nurse, args=(1, 0)), threading.Thread(target=nurse, args=(2, 0.1))]
    [t.start() for t in ts]
    [t.join(10) for t in ts]
    assert seen == {1: 2, 2: 1}, seen
    assert pg.e.run("SELECT COUNT(*) FROM xl_rota WHERE state = 'ON'")[0][0] == 1


# ---------------------------------------------------------------- 14
def test_distinct_on_latest_and_index_only_scan(pg):
    pg.table("xl_meter", "meter_id INT, read_at TIMESTAMPTZ, kwh NUMERIC, signal INT")
    pg.e.run("INSERT INTO xl_meter VALUES (1,'2025-01-01 10:00',5,50),(1,'2025-01-01 11:00',6,40),(1,'2025-01-01 11:00',7,60),"
             "(2,'2025-01-01 09:00',8,90)")
    out = answer("distinct_on_latest")
    sel, idx, vac = statements(out["sql"])
    got = [(r[0], str(r[2]), r[3]) for r in pg.e.run(sel)]
    assert got == [(1, "7", 60), (2, "8", 90)], got
    pg.e.run("INSERT INTO xl_meter SELECT g % 200, now() - g * interval '1 minute', 1, g % 100 FROM generate_series(1, 40000) g")
    pg.e.run(idx)
    pg.e.run(vac)
    assert "Index Only Scan using xl_meter_latest" in plan(pg, sel)


# ---------------------------------------------------------------- 15
def test_cte_moves_exactly_the_rows_and_counts_them(pg):
    pg.table("xl_tickets", "ticket_id INT PRIMARY KEY, agent_id INT, state TEXT, created_at TIMESTAMPTZ")
    pg.e.drop(["xl_tickets_archive"])
    pg.e.run("CREATE TABLE xl_tickets_archive (LIKE xl_tickets INCLUDING ALL)")
    pg.tables.insert(0, "xl_tickets_archive")
    pg.e.run("INSERT INTO xl_tickets VALUES (1,7,'CLOSED',now()-interval '4 years'),(2,7,'CLOSED',now()-interval '5 years'),"
             "(3,8,'CLOSED',now()-interval '4 years'),(4,8,'OPEN',now()-interval '4 years'),(5,9,'CLOSED',now()-interval '1 year')")
    out = answer("cte_move_rows")
    (stmt,) = statements(out["sql"])
    assert pg.e.run(stmt) == [(7, 2), (8, 1)]
    assert [r[0] for r in pg.e.run("SELECT ticket_id FROM xl_tickets_archive ORDER BY 1")] == [1, 2, 3]
    assert [r[0] for r in pg.e.run("SELECT ticket_id FROM xl_tickets ORDER BY 1")] == [4, 5]


# ---------------------------------------------------------------- 16
def test_paths_stop_cycles_including_back_to_the_start(pg):
    pg.table("xl_links", "src TEXT, dst TEXT, fare INT")
    pg.e.run("INSERT INTO xl_links VALUES ('BOM','DXB',3),('DXB','SFO',12),('BOM','LHR',9),('LHR','SFO',7),('DXB','BOM',3),"
             "('LHR','DXB',6),('BOM','SFO',15),('DXB','LHR',6),('SFO','BOM',14)")
    out = answer("graph_paths_cycle")
    (stmt,) = statements(out["sql"])
    got = [(list(r[0]), r[1], r[2]) for r in pg.e.run(stmt)]
    assert got == [(["BOM", "SFO"], 1, 15), (["BOM", "DXB", "SFO"], 2, 15), (["BOM", "LHR", "SFO"], 2, 16),
                   (["BOM", "DXB", "LHR", "SFO"], 3, 16), (["BOM", "LHR", "DXB", "SFO"], 3, 27)], got
    # the wrong anchor (start from BOM's outgoing rows) lets BOM -> DXB -> BOM -> SFO through: what the answer warns of
    wrong = pg.e.run("""WITH RECURSIVE p(dst, hops, route) AS (
        SELECT dst, 1, ARRAY[src, dst] FROM xl_links WHERE src = 'BOM'
        UNION ALL SELECT l.dst, p.hops + 1, p.route || l.dst FROM p JOIN xl_links l ON l.src = p.dst
        WHERE p.hops < 3 AND p.dst <> 'SFO') CYCLE dst SET is_cycle USING path
        SELECT route FROM p WHERE dst = 'SFO' AND NOT is_cycle""")
    assert ["BOM", "DXB", "BOM", "SFO"] in [list(r[0]) for r in wrong]


# ---------------------------------------------------------------- 17
def test_grouping_sets_with_filter_match_plain_group_bys(pg):
    pg.table("xl_orders", "zone TEXT, product TEXT, source TEXT, value NUMERIC")
    rows = [("N", "A", "app", 10), ("N", "A", "web", 5), ("N", "B", "app", 7), ("S", "A", "web", 3), ("S", "B", "app", 4)]
    for r in rows:
        pg.e.run("INSERT INTO xl_orders VALUES (%s, %s, %s, %s)", r)
    out = answer("grouping_sets_filter")
    (stmt,) = statements(out["sql"])
    got = {(r[0], r[1], r[2]): (int(r[3]), int(r[4] or 0)) for r in pg.e.run(stmt)}
    want = {}
    for z, p, s, v in rows:
        for key in ((z, p, None), (None, None, s), (None, None, None)):
            t, a = want.get(key, (0, 0))
            want[key] = (t + v, a + (v if s == "app" else 0))
    assert got == want, (got, want)


# ---------------------------------------------------------------- 18
@pytest.mark.parametrize("version", ["15+", "older"])
def test_partial_unique_with_one_null(pg, version):
    pg.table("xl_members", "id INT PRIMARY KEY, phone TEXT, removed_at TIMESTAMPTZ")
    out = answer("partial_unique_nulls")
    new, old = out["sql"].split("-- before PostgreSQL 15")
    run_all(pg, new if version == "15+" else old.split("\n", 1)[1])
    pg.e.run("INSERT INTO xl_members VALUES (1,'99',NULL),(2,'99',now()),(3,'99',now()),(4,NULL,NULL),(5,NULL,now()),(6,NULL,now())")
    ins = lambda v: state_of(lambda: pg.e.run(f"INSERT INTO xl_members VALUES {v}"))  # noqa: E731
    assert ins("(7,'99',NULL)") == "23505"
    assert ins("(8,NULL,NULL)") == "23505"
    assert ins("(9,'98',NULL)") == "ok"


# ---------------------------------------------------------------- 19
def test_extended_statistics_fix_the_estimate(pg):
    pg.table("xl_cars", "id INT, model TEXT, maker TEXT")
    pg.e.run("""INSERT INTO xl_cars SELECT g, m, CASE WHEN m IN ('Swift','Baleno','Dzire') THEN 'Suzuki'
        WHEN m = 'Creta' THEN 'Hyundai' WHEN m IN ('Nexon','Punch') THEN 'Tata' WHEN m IN ('City','Amaze','Elevate') THEN 'Honda'
        ELSE 'Kia' END FROM generate_series(1, 100000) g,
        LATERAL (SELECT (ARRAY['Swift','Baleno','Dzire','Creta','Nexon','Punch','City','Amaze','Elevate','Seltos'])[1 + g % 10] m) x""")
    pg.e.run("ANALYZE xl_cars")
    rows = lambda w: int(re.search(r"rows=(\d+)", plan(pg, f"SELECT * FROM xl_cars WHERE {w}")).group(1))  # noqa: E731
    real, never = "model = 'Swift' AND maker = 'Suzuki'", "model = 'Swift' AND maker = 'Tata'"
    assert rows(real) < 4000                               # 10,000 really: the planner multiplies 1/10 by 3/10
    run_all(pg, answer("extended_statistics")["sql"])
    assert 8000 <= rows(real) <= 12000 and rows(never) < 100, (rows(real), rows(never))
    pg.e.run("DROP STATISTICS IF EXISTS xl_cars_model_maker")


# ---------------------------------------------------------------- 20
def test_upsert_skips_unchanged_rows_and_reports_inserts(pg):
    pg.table("xl_prices", "code TEXT PRIMARY KEY, price INT, changed_at TIMESTAMPTZ")
    (stmt,) = statements(answer("upsert_if_changed")["sql"])
    up = lambda code, price: pg.e.run(stmt.replace("$1", f"'{code}'").replace("$2", "NULL" if price is None else str(price)))  # noqa: E731
    ctid = lambda: pg.e.run("SELECT ctid::text FROM xl_prices WHERE code = 'A'")[0][0]  # noqa: E731
    assert up("A", 5) == [("A", True)]
    c0 = ctid()
    assert up("A", 5) == [] and ctid() == c0               # unchanged: no row back, no new row version
    assert up("A", 6) == [("A", False)] and ctid() != c0
    assert up("A", None) == [("A", False)]                 # to NULL is a change
    assert up("A", None) == []                             # NULL to NULL is not
