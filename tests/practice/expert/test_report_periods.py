"""Reports by period, written from words (app/products/dbaba/sqlwrite.py with app/products/dbaba/sqlperiods.py): the SQL
DBaba writes for "total per month", "last month", "this year", "in the last 10 days" is run on the real databases
(MySQL / MariaDB, PostgreSQL, SQL Server where running) on rows dated around today, and the rows it returns must be the
ones worked out here by hand. Requests are in my own words; the table is xl_-prefixed and dropped afterwards."""

import datetime as dt
from decimal import Decimal

import pytest

from app.products.dbaba import sqlwrite
from tests.practice.expert.test_expert_lab import TS, Lab

CITIES = ("Agra", "Pune")


def _open(which):
    try:
        return Lab(which)
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"database not running here: {exc}")


@pytest.fixture(params=["my", "pg", "ms"])
def sales(request):
    lab = _open(request.param)
    lab.table("xl_rep_sales", f"id INT PRIMARY KEY, city VARCHAR(20), amount DECIMAL(10,2), sold_at {TS[lab.label]}")
    today = _today(lab)
    data, i = [], 0
    for back in (0, 3, 9, 20, 35, 40, 70, 400):              # days ago: this month, last month, earlier, last year
        for n, city in enumerate(CITIES):
            i += 1
            when = dt.datetime.combine(today - dt.timedelta(days=back), dt.time(10, 30))
            data.append((i, city, Decimal(f"{10 * (n + 1) + back}.50"), when))
    for row in data:
        lab.e.run("INSERT INTO xl_rep_sales (id, city, amount, sold_at) VALUES "
                  f"({row[0]}, '{row[1]}', {row[2]}, '{row[3]:%Y-%m-%d %H:%M:%S}')")
    lab.e.commit() if lab.label != "sqlserver" else None
    yield lab, today, data
    lab.close()


def _today(lab):
    q = {"sqlserver": "SELECT CAST(GETDATE() AS date)"}.get(lab.label, "SELECT CURRENT_DATE")
    v = lab.e.run(q)[0][0]
    return v if isinstance(v, dt.date) else dt.date.fromisoformat(str(v))


def _schema(label):
    return {"tables": {"xl_rep_sales": {"name": "xl_rep_sales", "pk": ["id"], "order": ["id", "city", "amount", "sold_at"], "fks": [],
                                        "cols": {"id": {"name": "id", "type": "int"}, "city": {"name": "city", "type": "varchar(20)"},
                                                 "amount": {"name": "amount", "type": "decimal(10,2)"},
                                                 "sold_at": {"name": "sold_at", "type": TS[label].lower()}}}}}


def _ask(lab, words):
    res = sqlwrite.build(words, _schema(lab.label), lab.label)
    assert res["ok"], (words, res)
    return lab.e.run(res["sql"].split("\n-- check")[0])


def _key(v):
    s = str(v).strip()
    return s[:10] if len(s) > 10 and s[4] == "-" else s


def _money(v):
    return Decimal(str(v)).quantize(Decimal("0.01"))


def _month_start(d, back=0):
    y, m = d.year, d.month - back
    while m < 1:
        y, m = y - 1, m + 12
    return dt.date(y, m, 1)


def test_total_per_city_for_each_month(sales):
    lab, _today_, data = sales
    want = {}
    for _i, city, amt, when in data:
        k = (city, f"{when:%Y-%m}")
        want[k] = want.get(k, Decimal(0)) + amt
    got = {(r[0], _key(r[1])): _money(r[2]) for r in _ask(lab, "total amount of xl_rep_sales by city for each month")}
    assert got == want


def test_total_per_city_last_month(sales):
    lab, today, data = sales
    lo, hi = _month_start(today, 1), _month_start(today)
    want = {}
    for _i, city, amt, when in data:
        if lo <= when.date() < hi:
            want[city] = want.get(city, Decimal(0)) + amt
    got = {r[0]: _money(r[1]) for r in _ask(lab, "total amount per city from xl_rep_sales last month")}
    assert got == want


def test_count_this_year(sales):
    lab, today, data = sales
    want = sum(1 for *_x, when in data if when.year == today.year)
    assert _ask(lab, "how many xl_rep_sales this year")[0][0] == want


def test_count_in_the_last_ten_days(sales):
    lab, today, data = sales
    want = sum(1 for *_x, when in data if when.date() >= today - dt.timedelta(days=10))
    assert _ask(lab, "number of xl_rep_sales in the last 10 days")[0][0] == want


def test_total_per_year(sales):
    lab, _today_, data = sales
    want = {}
    for _i, _c, amt, when in data:
        want[str(when.year)] = want.get(str(when.year), Decimal(0)) + amt
    got = {_key(r[0]): _money(r[1]) for r in _ask(lab, "yearly total amount of xl_rep_sales")}
    assert got == want


def test_total_per_quarter(sales):
    lab, _today_, data = sales
    want = {}
    for _i, _c, amt, when in data:
        k = f"{when.year}-Q{(when.month - 1) // 3 + 1}"
        want[k] = want.get(k, Decimal(0)) + amt
    got = {_key(r[0]): _money(r[1]) for r in _ask(lab, "total amount of xl_rep_sales per quarter")}
    assert got == want


def test_daily_count(sales):
    lab, _today_, data = sales
    want = {}
    for *_x, when in data:
        want[f"{when:%Y-%m-%d}"] = want.get(f"{when:%Y-%m-%d}", 0) + 1
    got = {_key(r[0]): r[1] for r in _ask(lab, "count of xl_rep_sales per day")}
    assert got == want
