"""Three traps a pasted query can hide that depend on the column types (app/products/dbaba/sqlwhole.py R10-R12), fixed
in the one corrected query in a form that is right whatever the types turn out to be:
  - BETWEEN 'day' AND 'day' on a column that may hold a time -> >= first day AND < the day after the last
  - a code / phone / PIN column compared with a bare number -> the value in quotes
  - GROUP BY a key with other columns of that table shown -> those columns added to GROUP BY
Queries are my own, on xl_ tables. tests/practice/expert/test_type_traps.py runs them on the real databases."""

import pytest

from app.products.dbaba import sqlcorrect

ALL3 = """SELECT m.id, m.city, COUNT(b.bill_no) AS bills
FROM xl_members m
LEFT JOIN xl_bills b ON b.member_id = m.id
WHERE b.state = 'paid'
  AND m.zip_code = 560001
  AND m.last_visit BETWEEN '2026-03-01' AND '2026-03-31'
GROUP BY m.id"""


def _by(res, topic):
    return [f for f in res["findings"] if f["topic"] == topic]


@pytest.mark.parametrize("engine", ["mysql", "postgresql", "sqlserver"])
def test_all_three_are_fixed_together_with_the_join(engine):
    res = sqlcorrect.check(ALL3, engine=engine)
    q = res["corrected"]
    assert "INNER JOIN xl_bills" in q or "\nJOIN xl_bills" in q          # the LEFT JOIN cancelled by WHERE still found
    assert "m.zip_code = '560001'" in q
    assert "m.last_visit >= '2026-03-01' AND m.last_visit < '2026-04-01'" in q
    assert "BETWEEN" not in q.upper()
    assert q.rstrip().endswith("GROUP BY m.id, m.city")
    for t in ("date_range", "implicit_cast", "group_key"):
        assert _by(res, t) and _by(res, t)[0]["applied"] is True, t
    said = " ".join(a["en"] for a in res.get("assumptions", []))
    assert "leading zeros" in said and "whole last day" in said


def test_the_last_day_rolls_over_months_and_years():
    res = sqlcorrect.check("SELECT id FROM xl_logins WHERE seen BETWEEN '2026-12-01' AND '2026-12-31'", engine="mysql")
    assert "seen < '2027-01-01'" in res["corrected"]
    res = sqlcorrect.check("SELECT id FROM xl_logins WHERE seen BETWEEN '2028-02-01' AND '2028-02-28'", engine="mysql")
    assert "seen < '2028-02-29'" in res["corrected"]


def test_a_range_inside_an_or_keeps_its_brackets():
    res = sqlcorrect.check("SELECT id FROM xl_logins WHERE kind = 'web' OR seen BETWEEN '2026-05-01' AND '2026-05-02'",
                           engine="postgresql")
    assert "(seen >= '2026-05-01' AND seen < '2026-05-03')" in res["corrected"]


def test_what_is_already_right_is_left_alone():
    for q in ("SELECT id FROM xl_logins WHERE seen NOT BETWEEN '2026-05-01' AND '2026-05-02'",
              "SELECT id FROM xl_logins WHERE note = 'x BETWEEN ''2026-05-01'' AND ''2026-05-02'''",
              "SELECT id FROM xl_logins WHERE account_id = 17 AND phone_count = 2 AND pin_code = '0421'",
              "SELECT m.member_no, m.city, COUNT(*) AS n FROM xl_members m GROUP BY m.member_no, m.city",
              "SELECT city, COUNT(*) AS n FROM xl_members GROUP BY 1",
              "SELECT m.city AS c, COUNT(*) AS n FROM xl_members m GROUP BY c"):
        res = sqlcorrect.check(q, engine="mysql")
        assert not (_by(res, "date_range") or _by(res, "implicit_cast") or _by(res, "group_key")), q
        assert (res.get("corrected") or q).replace("\n", " ").split() == q.split() or not res.get("corrected"), q


def test_a_column_the_checker_calls_ungrouped_is_grouped_and_said_as_a_choice():
    res = sqlcorrect.check("SELECT o.region, o.rep, COUNT(*) AS n FROM xl_orders o GROUP BY o.region", engine="postgresql")
    assert res["corrected"].rstrip().endswith("GROUP BY o.region, o.rep")
    assert all(f["applied"] for f in res["findings"] if f["topic"] == "group")
    assert any("take o.rep out of SELECT" in a["en"] for a in res["assumptions"])


def test_a_fix_left_out_of_the_answer_is_never_called_done():
    # SUM over a join that repeats rows can't be fixed by a query rewrite alone: the date and code fixes are then shown
    # as advice, not as done, because the corrected query stays the checker's own
    q = """SELECT m.member_no, m.city, SUM(b.fee) AS fees FROM xl_members m JOIN xl_bills b ON b.member_no = m.member_no
WHERE m.zip_code = 560001 AND m.last_visit BETWEEN '2026-03-01' AND '2026-03-31' GROUP BY m.member_no"""
    res = sqlcorrect.check(q, engine="mysql")
    for t in ("date_range", "implicit_cast"):
        for f in _by(res, t):
            assert (f["applied"] is True) == (f["evidence"] not in (res.get("corrected") or q)), f


def test_a_list_of_codes_is_quoted_and_a_bare_name_counts_as_grouped():
    res = sqlcorrect.check("SELECT phone_no, COUNT(*) AS n FROM xl_calls WHERE dial_code IN (91, 44) GROUP BY phone_no",
                           engine="mysql")
    assert "dial_code IN ('91', '44')" in res["corrected"]
    assert not _by(res, "group_key")


def test_a_known_schema_decides_instead_of_the_name():
    from app.products.dbaba import sqlproject, sqlverify

    q = "SELECT member_no FROM xl_members WHERE zip_code = 560001 AND last_visit BETWEEN '2026-03-01' AND '2026-03-31'"
    sch = sqlproject.empty()
    sqlproject.apply_sql(sch, "CREATE TABLE xl_members (member_no INT PRIMARY KEY, zip_code INT, last_visit DATE);")
    res = sqlverify.check(q, sch, engine="mysql")                 # a number column and a plain day: nothing to change
    assert not _by(res, "implicit_cast") and not _by(res, "date_range")
    sch = sqlproject.empty()
    sqlproject.apply_sql(sch, "CREATE TABLE xl_members (member_no INT PRIMARY KEY, zip_code VARCHAR(10), last_visit DATETIME);")
    res = sqlverify.check(q, sch, engine="mysql")                 # text and a time of day: both fixed
    assert "zip_code = '560001'" in res["corrected"] and "last_visit < '2026-04-01'" in res["corrected"]
