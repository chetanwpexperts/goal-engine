"""A report from the person's own database, in Excel: DBaba writes the query for their tables from their words
('monthly sales by city in Excel as a pivot'), the workbook gets a Pivot and, for a period beside a group, a Cross sheet
(groups down the side, periods across the top) of live formulas."""
import re
import shutil
import subprocess

import pytest

from app.products.dbaba import database as d, sqlexcel as X, sqlwrite

TABLES = [{"name": "xl_shop_orders", "columns": [{"name": "id", "type": "int", "key": "PRI"}, {"name": "branch", "type": "varchar(40)"},
                                               {"name": "amount", "type": "decimal(10,2)"}, {"name": "placed_at", "type": "datetime"}]},
          {"name": "xl_shop_staff", "columns": [{"name": "id", "type": "int", "key": "PRI"}, {"name": "email", "type": "varchar(80)"}]}]


def _words(text):
    w = re.sub(r"\s+", " ", d.REPORT_FILLER.sub(" ", text)).strip(" ,.:;!?-")
    return d._own_table_words(w, TABLES)


def test_report_words_name_the_table_and_keep_what_to_total():
    assert _words("I need monthly orders amount by branch report in Excel as a pivot").endswith("from xl_shop_orders")
    assert "excel" not in _words("orders per branch in excel").lower()


@pytest.mark.parametrize("engine,month", [("mysql", "DATE_FORMAT(placed_at, '%Y-%m')"), ("mariadb", "DATE_FORMAT(placed_at, '%Y-%m')"),
                                          ("postgresql", "to_char(placed_at, 'YYYY-MM')"), ("sqlserver", "CONVERT(char(7), placed_at, 126)")])
def test_monthly_total_per_branch_for_each_database(engine, month):
    r = sqlwrite.build(_words("total amount of orders per branch for each month in excel pivot"), d._schema_for_writer(TABLES), engine)
    assert r["ok"] and not r.get("guesses"), r
    assert month in r["sql"] and "SUM(amount)" in r["sql"] and "GROUP BY branch" in r["sql"]


def test_hindi_har_mahine_is_a_period():
    r = sqlwrite.build(_words("har mahine ka orders amount branch wise excel mein chahiye"), d._schema_for_writer(TABLES), "mysql")
    assert r["ok"] and "DATE_FORMAT(placed_at, '%Y-%m')" in r["sql"], r


def test_words_pick_puts_the_period_across():
    cols = ["branch", "month", "sum_amount"]
    for t in ("monthly amount by branch in excel", "total per month by branch", "har mahine ka amount branch wise"):
        assert X.words_pick(t, cols) == {"by": "branch", "across": "month"}, t
    assert X.words_pick("amount by branch", cols) == {"by": "branch"}


ROWS = [["North", "2026-10", 100.5], ["North", "2026-11", 200], ["South", "2026-10", 50], ["South", "2026-12", 25], ["East", "2026-11", 10]]


def test_cross_sheet_shape_and_values(tmp_path):
    cols = ["branch", "month", "sum_amount"]
    info = X.build(cols, ROWS, str(tmp_path / "r.xlsx"), engine="mysql", by="branch", across="month")
    assert info["sheets"] == ["Data", "Pivot", "Cross", "About"]
    c = info["cross"]
    assert c["tops"] == ["2026-10", "2026-11", "2026-12"] and c["rows"] == 3
    assert c["values"][0] == ["North", 100.5, 200, 0] and "Cross sheet" in info["say"]


def test_no_cross_when_too_many_periods(tmp_path):
    rows = [["A", f"2026-{d:03d}", 1] for d in range(60)] + [["B", "2026-001", 2]]
    info = X.build(["branch", "day", "n"], rows, str(tmp_path / "r.xlsx"), by="branch", across="day")
    assert "Cross" not in info["sheets"]


@pytest.mark.skipif(not shutil.which("soffice"), reason="LibreOffice not installed")
def test_cross_formulas_calculate(tmp_path):
    import openpyxl

    src = tmp_path / "r.xlsx"
    X.build(["branch", "month", "sum_amount"], ROWS, str(src), engine="mysql", by="branch", across="month")
    out = tmp_path / "out"
    subprocess.run(["soffice", "--headless", "--convert-to", "xlsx:Calc MS Excel 2007 XML", "--outdir", str(out), str(src)],
                   check=True, capture_output=True, timeout=120)
    got = [list(r) for r in openpyxl.load_workbook(out / "r.xlsx", data_only=True)["Cross"].iter_rows(values_only=True)]
    assert got[1] == ["North", 100.5, 200, 0, 300.5]
    assert got[-1] == ["Total", 150.5, 210, 25, 385.5]


# ---------------------------------------------------------------- through the real API, with a connected database
@pytest.fixture()
def shop_db(tmp_path):
    import sqlite3

    path = tmp_path / "shop.sqlite"
    con = sqlite3.connect(path)
    con.executescript("CREATE TABLE xl_sales (id INTEGER PRIMARY KEY, branch TEXT, amount REAL, sold_at DATETIME);")
    rows = [("North", 100.5, "2026-10-03 10:00:00"), ("North", 200, "2026-11-04 11:00:00"), ("South", 50, "2026-10-20 09:00:00"),
            ("South", 25, "2026-12-01 08:00:00"), ("East", 10, "2026-11-11 12:00:00"), ("North", 4.5, "2026-10-28 18:00:00")]
    con.executemany("INSERT INTO xl_sales (branch, amount, sold_at) VALUES (?, ?, ?)", rows)
    con.commit()
    con.close()
    return str(path)


def test_report_from_the_connected_database(client, ml_mode, shop_db):
    from tests.test_database import pump
    from tests.test_db_excel import _connect
    from tests.test_ml import say

    res, agent, token, db, cid = _connect(client, shop_db, text="mera database se data excel mein chahiye")
    r = say(client, "I need monthly sales amount by branch in Excel as a pivot")
    sql = r["agents"][0].get("report_sql") or ""
    assert "strftime('%Y-%m', sold_at)" in sql and "SUM(amount)" in sql and "xl_sales" in sql, (r["reply"][:400], sql)
    assert "Make the Excel report" in r["reply"] and sql in r["reply"], r["reply"]
    job = client.post(f"/api/connectors/{cid}/jobs", json={"kind": "export", "sql": sql}).json()
    pump(client, token, db)
    x = client.post(f"/api/connector-jobs/{job['id']}/excel", json={"words": r["agents"][0]["excel_words"]}).json()
    assert x["sheets"] == ["Data", "Pivot", "Cross", "About"], (x.get("say"), x.get("pivot", {}).get("by"), r["agents"][0]["excel_words"], x.get("columns"))
    got = {row[0]: row[1:] for row in x["cross"]["values"]}
    assert x["cross"]["tops"] == ["2026-10", "2026-11", "2026-12"]
    assert got["North"] == [105.0, 200.0, 0] and got["South"] == [50.0, 0, 25.0]
