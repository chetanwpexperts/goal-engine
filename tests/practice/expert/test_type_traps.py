"""Lab proof for the three type traps DBaba now fixes in the whole query (app/products/dbaba/sqlwhole.py R10-R12): the
facts its answer states are played out on MySQL or MariaDB, PostgreSQL and SQL Server, and the corrected query it writes is
run and gives the right rows everywhere. Tables are xl_-prefixed and dropped afterwards; the query is my own."""

import pytest

from app.products.dbaba import sqlcorrect
from tests.practice.expert.test_expert_lab import TS, lab  # noqa: F401  (the my / pg / ms fixture)

BAD = """SELECT s.staff_no, s.team, COUNT(v.visit_no) AS visits
FROM xl_staff s
JOIN xl_visits v ON v.staff_no = s.staff_no
WHERE s.badge_code = 731
  AND s.seen_at BETWEEN '2026-03-01' AND '2026-03-31'
GROUP BY s.staff_no"""

ENGINE = {"mysql": "mysql", "mariadb": "mariadb", "postgresql": "postgresql", "sqlserver": "sqlserver"}


def _setup(lab, key=True):
    ts = TS[lab.label]
    lab.table("xl_visits", "visit_no INT PRIMARY KEY, staff_no INT")
    lab.table("xl_staff", ("staff_no INT PRIMARY KEY" if key else "staff_no INT") +
              f", team VARCHAR(10), badge_code VARCHAR(10), seen_at {ts}, joined DATE")
    e = lab.e
    e.run("INSERT INTO xl_staff VALUES (1, 'ops', '00731', '2026-03-31 18:20:00', '2026-03-31'),"
          " (2, 'ops', '731', '2026-03-31 18:20:00', '2026-03-31'), (3, 'web', '731', '2026-03-10 09:00:00', '2026-03-10'),"
          " (4, 'web', 'A12', '2026-03-05 08:00:00', '2026-03-05')")
    e.run("INSERT INTO xl_visits VALUES (1, 1), (2, 1), (3, 2), (4, 3), (5, 3), (6, 3), (7, 4)")
    if lab.label != "sqlserver":                           # SQL Server here runs each statement on its own
        e.commit()


def _err(lab, sql):
    try:
        lab.e.run(sql)
    except Exception as exc:  # noqa: BLE001
        if lab.label != "sqlserver":
            lab.e.rollback()
        a = getattr(exc, "args", ())
        return a[0] if a and isinstance(a[0], int) else (getattr(exc, "sqlstate", None) or str(exc))
    return "ok"


def _rows(lab, sql):
    return sorted(tuple(int(v) if isinstance(v, (int,)) or str(v).isdigit() else str(v).strip() for v in r)
                  for r in lab.e.run(sql))


def test_the_corrected_query_gives_the_right_rows_everywhere(lab):
    _setup(lab)
    res = sqlcorrect.check(BAD, engine=ENGINE[lab.label])
    q = res["corrected"]
    assert "s.badge_code = '731'" in q and "s.seen_at < '2026-04-01'" in q and "GROUP BY s.staff_no, s.team" in q
    # badge exactly 731 (not 00731), any time in March including the evening of the 31st
    assert _rows(lab, q.rstrip().rstrip(";")) == [(2, "ops", 1), (3, "web", 3)]


def test_what_the_answer_says_about_the_number_happens(lab):
    _setup(lab)
    q = "SELECT staff_no FROM xl_staff WHERE badge_code = 731 ORDER BY staff_no"
    if lab.label in ("mysql", "mariadb"):
        assert _rows(lab, q) == [(1,), (2,), (3,)]                # '00731' matches the number too
    elif lab.label == "postgresql":
        assert _err(lab, q) == "42883"                           # text = integer: no such operator
    else:
        assert _err(lab, q) == 245                               # 'A12' can't be turned into a number
    # quoted, it is right on a text column and on a number column alike
    assert _rows(lab, "SELECT staff_no FROM xl_staff WHERE badge_code = '731' ORDER BY staff_no") == [(2,), (3,)]
    assert _rows(lab, "SELECT staff_no FROM xl_staff WHERE staff_no = '3'") == [(3,)]


def test_what_the_answer_says_about_the_last_day_happens(lab):
    _setup(lab)
    old = "SELECT staff_no FROM xl_staff WHERE seen_at BETWEEN '2026-03-01' AND '2026-03-31'"
    new = "SELECT staff_no FROM xl_staff WHERE seen_at >= '2026-03-01' AND seen_at < '2026-04-01'"
    assert _rows(lab, old) == [(3,), (4,)]                       # the evening of the 31st is lost
    assert _rows(lab, new) == [(1,), (2,), (3,), (4,)]
    # on a plain DATE column both forms give the same rows
    assert _rows(lab, old.replace("seen_at", "joined")) == _rows(lab, new.replace("seen_at", "joined")) == [(1,), (2,), (3,), (4,)]


@pytest.mark.parametrize("key", [True, False])
def test_what_the_answer_says_about_group_by_happens(lab, key):
    _setup(lab, key)
    short = "SELECT staff_no, team, COUNT(*) AS n FROM xl_staff GROUP BY staff_no"
    both = "SELECT staff_no, team, COUNT(*) AS n FROM xl_staff GROUP BY staff_no, team"
    got = _err(lab, short)
    if lab.label == "sqlserver":
        assert got == 8120                                       # refused always
    elif lab.label == "postgresql":
        assert got == ("ok" if key else "42803")
    elif lab.label == "mysql":
        assert got == ("ok" if key else 1055)
    else:
        sql_mode = str(lab.e.run("SELECT @@sql_mode")[0][0]).upper()
        assert got == ("ok" if key or "ONLY_FULL_GROUP_BY" not in sql_mode else 1055)
    want = [(1, "ops", 1), (2, "ops", 1), (3, "web", 1), (4, "web", 1)]
    assert _rows(lab, both) == want                              # runs everywhere
    if got == "ok":
        assert _rows(lab, short) == want                         # and gives the same rows where the short form ran
