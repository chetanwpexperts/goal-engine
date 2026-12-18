"""DBaba's database design from a business idea (app/products/dbaba/sqldesign.py), proven in the lab: for every business type
the script is created on a real server, filled with rows that keep every rule, every report runs, and every rule the design
promises is refused when broken. Runs on the MySQL-family server the tests talk to (MariaDB, or MySQL 8.4 with
TEST_MYSQL_PORT), PostgreSQL, and SQL Server where TEST_MSSQL_PORT is set. Tables get a dl_ prefix so the practice tables
(customers, orders, products) in the same database are never touched."""

import re
from datetime import date, datetime, timedelta

import pytest

from app.products.dbaba import sqldesign as S
from tests.fuzz.db import MSSQL, MYSQL, PG, Engine

TYPES = list(S.know()["types"]) + ["general"]
PLUS = {"food_delivery": "tiffin delivery with monthly plans, reviews and expenses", "retail": "online shop with reviews and expenses"}


def _engine(kind: str):
    if kind == "mysql":
        return Engine(MYSQL).open()
    if kind == "postgresql":
        return Engine(PG).open()
    if not MSSQL["port"]:
        raise RuntimeError("no SQL Server")
    m = Engine(MSSQL).open()
    m.run("IF DB_ID('designlab') IS NULL CREATE DATABASE designlab")
    m.conn.close()
    return Engine({**MSSQL, "database": "designlab"}).open()


@pytest.fixture(scope="module", params=["mysql", "postgresql", "sqlserver"])
def lab(request):
    try:
        e = _engine(request.param)
    except Exception as exc:  # noqa: BLE001 - that server isn't running here
        pytest.skip(f"{request.param} not running: {exc}")
    fam = request.param
    if fam == "mysql":
        from tests.practice.schema import lab_dialect

        fam_engine = lab_dialect("mysql")
    else:
        fam_engine = fam
    yield fam_engine, e
    e.conn.close()


def prefixed(sql: str, d: dict) -> str:
    for t in sorted((x["name"] for x in d["tables"]), key=len, reverse=True):
        sql = re.sub(rf"(?<![\w.]){t}\b", "dl_" + t, sql)
    return sql


def _script(e, sql: str):
    for stmt in [s.strip() for s in sql.split(";") if s.strip()]:
        e.run(stmt)


def _drop(e, d):
    for t in reversed(d["tables"]):
        e.run(f"DROP TABLE IF EXISTS dl_{t['name']}")


def _value(fam: str, t: dict, c: dict, i: int, k: int, rows_of: dict, ti: int):
    kind, _, arg = c["type"].partition(":")
    n = c["name"]
    base = datetime.combine(date.today(), datetime.min.time()) + timedelta(hours=10) - timedelta(days=i)
    when = base + timedelta(days=k)
    if kind == "text":
        if n == "email":
            return f"'{t['name']}{i}@example.com'"
        return f"'{(n + ' ' + str(i + 1))[:int(arg)]}'"
    if kind == "code":
        return f"'9{ti:02d}{k:02d}{i:05d}'"[:int(arg) + 2]
    if kind in ("money",):
        return "0" if n in ("discount", "deposit") else str(400 + 100 * i)
    if kind == "price":
        return str(100 + 50 * i)
    if kind == "qty":
        return "3"
    if kind in ("int", "posint"):
        return str(i + 1)
    if kind == "pct":
        return "10"
    if kind == "rating":
        return str(i % 5 + 1)
    if kind == "date":
        return f"'{when.date().isoformat()}'"
    if kind in ("datetime", "created"):
        return f"'{when.strftime('%Y-%m-%d %H:%M:%S')}'"
    if kind in ("bool", "bool1"):
        return "1" if fam == "sqlserver" else "TRUE"
    if kind == "status":
        vals = arg.split("|")
        return f"'{vals[i % len(vals)]}'"
    if kind == "ref":
        return str((i + k) % rows_of[arg] + 1)
    raise ValueError(c["type"])


def fill(e, fam: str, d: dict, n: int = 4) -> dict:
    rows_of = {}
    for ti, t in enumerate(d["tables"]):
        one_of = [x for x in t["checks"] if x[0] == "one_for"]
        second = re.findall(r"AND (\w+) IS NULL\)", one_of[0][1])[0] if one_of else None
        for i in range(n):
            cols, vals = [], []
            for k, c in enumerate(t["cols"]):
                cols.append(c["name"])
                vals.append("NULL" if c["name"] == second else _value(fam, t, c, i, k, rows_of, ti))
            e.run(f"INSERT INTO dl_{t['name']} ({', '.join(cols)}) VALUES ({', '.join(vals)})")
        rows_of[t["name"]] = n
    return rows_of


@pytest.mark.parametrize("more", ["plain", "all_extras"])
@pytest.mark.parametrize("kind", TYPES)
def test_each_business_type_builds_fills_and_reports(lab, kind, more):
    eng, e = lab
    d = S.design(kind, PLUS.get(kind, "") if more == "plain" else "monthly tiffin with reviews, expenses, stock and home delivery")
    _drop(e, d)
    try:
        _script(e, prefixed(S.ddl(d, eng), d))
        fill(e, S.FAMILIES[eng], d)
        assert d["reports"], kind
        for r in d["reports"]:
            sql = prefixed(S.report_sql(r["sql"], eng), d).rstrip(";")
            try:
                e.run(sql)
            except Exception as exc:  # noqa: BLE001
                raise AssertionError(f"{kind} / {r['key']} on {eng}: {exc}\n{sql}") from exc
    finally:
        _drop(e, d)


BROKEN = [  # (table, column set to a value the design refuses, why)
    ("orders", "status", "'shipped?'", "a status outside its list"),
    ("orders", "total_amount", "-5", "a negative amount"),
    ("order_items", "quantity", "0", "a quantity of 0"),
    ("customers", "phone", None, "a phone number used twice"),
    ("customers", "name", "NULL", "a missing name"),
    ("subscriptions", "end_date", "'2000-01-01'", "an end date before the start date"),
    ("order_items", "order_id", "999", "a link to an order that doesn't exist"),
    ("payments", "subscription_id", "1", "a payment for an order and a plan at once"),
]


def test_the_rules_the_design_promises_are_kept_by_the_database(lab):
    eng, e = lab
    fam = S.FAMILIES[eng]
    d = S.design("food_delivery", "tiffin with monthly plans")
    _drop(e, d)
    try:
        _script(e, prefixed(S.ddl(d, eng), d))
        rows_of = fill(e, fam, d)
        tables = {t["name"]: t for t in d["tables"]}
        for table, col, bad, why in BROKEN:
            t = tables[table]
            cols, vals = [], []
            one = [x for x in t["checks"] if x[0] == "one_for"]
            second = re.findall(r"AND (\w+) IS NULL\)", one[0][1])[0] if one else None
            for k, c in enumerate(t["cols"]):
                cols.append(c["name"])
                if c["name"] == col:
                    v = _value(fam, t, c, 0, k, rows_of, list(tables).index(table)) if bad is None else bad
                elif c["name"] == second:
                    v = "NULL"
                elif c["type"].startswith("ref:"):
                    v = "1"                       # (1, 1) is a pair the filled rows never use
                else:
                    v = _value(fam, t, c, 7, k, rows_of, list(tables).index(table))
                vals.append(v)
            with pytest.raises(Exception):
                e.run(f"INSERT INTO dl_{table} ({', '.join(cols)}) VALUES ({', '.join(vals)})")
                pytest.fail(f"{eng} took {why}")
    finally:
        _drop(e, d)


def test_sql_server_lets_many_customers_leave_email_empty(lab):
    """A UNIQUE constraint on SQL Server allows one NULL; the design uses a filtered unique index there instead."""
    eng, e = lab
    d = S.design("retail")
    _drop(e, d)
    try:
        _script(e, prefixed(S.ddl(d, eng), d))
        for i in range(3):
            e.run(f"INSERT INTO dl_customers (name, phone) VALUES ('c{i}', '70000000{i}')")
        with pytest.raises(Exception):
            e.run("INSERT INTO dl_customers (name, phone, email) VALUES ('x', '7100000001', 'a@b.c'), ('y', '7100000002', 'a@b.c')")
    finally:
        _drop(e, d)
