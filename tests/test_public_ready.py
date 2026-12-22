"""Simple inputs a first-time visitor tries: each must be answered correctly or say plainly what is missing."""

import pytest

from app.products.dbaba import sqlcorrect, sqlsyntax, sqlwrite
from app.products.dbaba.sql import analyze_sql
from app.products.shared.core import _sql_summary, query_in


@pytest.mark.parametrize("sql, fixed", [
    ("SELECT id, name, FROM users;", "SELECT id, name FROM users;"),
    ("SELECT * FROM users WHER id = 1;", "SELECT * FROM users WHERE id = 1;"),
    ("SELECT * FROM users ODER BY name;", "SELECT * FROM users ORDER BY name;"),
    ("SELECT * FROM users WHERE a = 1 WHERE b = 2;", "SELECT * FROM users WHERE a = 1 AND b = 2;"),
    ("SELECT * FROM users WHERE a = 1 OR a = 2 WHERE b = 3;", "SELECT * FROM users WHERE (a = 1 OR a = 2) AND b = 3;"),
    ("SELCT * FROM users;", "SELECT * FROM users;"),
    ("SELECT * FROM users WHERE id BETWEEN 10, 20;", "SELECT * FROM users WHERE id BETWEEN 10 AND 20;"),
    ("select city, count(*) from users group city;", "select city, count(*) from users group by city;"),
])
def test_syntax_slips_are_named_and_repaired(sql, fixed):
    out = sqlcorrect.check(sql)
    assert query_in(sql)
    assert out["findings"][0]["topic"] == "syntax_slip"
    assert out["corrected"] == fixed


@pytest.mark.parametrize("sql, words", [
    ("SELECT * FROM users WHERE name = 'ravi;", "quote"),
    ("SELECT COUNT(*) FROM users WHERE (a = 1 AND b = 2;", "bracket"),
    ("SELECT COUNT(*) FROM users WHERE a = 1);", "bracket"),
])
def test_unclosed_text_is_named_and_not_rewritten(sql, words):
    out = sqlcorrect.check(sql)
    assert words in out["findings"][0]["title_en"].lower()
    assert out["corrected"] is None


@pytest.mark.parametrize("sql", [
    "SELECT id, name FROM users WHERE city = 'a, from (' ORDER BY name;",
    "SELECT * FROM `order` o JOIN users u ON u.id = o.user_id",
    "SELECT dept, COUNT(*) FROM emp GROUP BY dept ORDER BY dept",
    "SELECT a FROM t WHERE x BETWEEN 1 AND 5 UNION SELECT a FROM u WHERE y = 2",
    "SELECT * FROM t WHERE a IN (SELECT a FROM u WHERE b = 1) AND c = 'it''s'",
    "SELECT PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY x) FROM t",
    "SELECT * FROM t WHERE older = 1",
    "INSERT INTO t (a, b) VALUES (1, 2) ON CONFLICT (a) WHERE b > 0 DO UPDATE SET b = 2",
])
def test_good_sql_is_not_called_broken(sql):
    assert sqlsyntax.check(sql, sqlcorrect.Finding) is None


@pytest.mark.parametrize("sql", ["DELETE FROM users;", "UPDATE users SET status = 'x';"])
def test_no_where_is_a_danger_not_a_speed_tip(sql):
    out = analyze_sql(sql)
    assert any(f["kind"] == "wrong" for f in out["findings"])
    assert "EVERY row" in _sql_summary(out, False)


@pytest.mark.parametrize("text", ["show customers who never placed an order", "list employees who never took leave",
                                  "list users who have not logged in", "top 5 products by sales"])
def test_writer_never_drops_the_condition(text):
    assert sqlwrite.is_request(text)
    out = sqlwrite.build(text)
    assert not out["ok"] or "NOT EXISTS" in out["sql"]


def test_top_n_by_a_total_is_a_query_request():
    assert sqlwrite.is_request("top 3 customers by total order amount this month")


def test_feedback_is_saved_read_by_admin_only_and_limited(client, monkeypatch):
    monkeypatch.setenv("ADMIN_KEY", "k" * 32)
    assert client.post("/api/feedback", json={}).status_code == 400
    assert client.post("/api/feedback", json={"rating": "yes", "email": "nope"}).status_code == 400
    assert client.post("/api/feedback", json={"rating": "partly", "message": "the fix was right", "page": "/"}).json() == {"ok": True}
    assert client.get("/api/admin/feedback").status_code == 404
    from app.security.admin import ADMIN_COOKIE, _admin_token

    client.cookies.set(ADMIN_COOKIE, _admin_token())
    seen = client.get("/api/admin/feedback")
    assert seen.status_code == 200 and seen.json()["feedback"][0]["message"] == "the fix was right"
    assert client.delete(f"/api/admin/feedback/{seen.json()['feedback'][0]['id']}").status_code == 200
    for _ in range(4):
        client.post("/api/feedback", json={"rating": "no"})
    assert client.post("/api/feedback", json={"rating": "no"}).status_code == 400


def test_shared_links_have_a_preview_and_wrong_addresses_a_page(client):
    for path in ("/", "/product", "/terms"):
        page = client.get(path).text
        assert 'property="og:title"' in page and "/static/img/social.png" in page
    assert client.get("/static/img/social.png").status_code == 200
    assert "<loc>" in client.get("/sitemap.xml").text
    missing = client.get("/no-such-page", headers={"Accept": "text/html"})
    assert missing.status_code == 404 and "Page not found" in missing.text
    assert client.get("/api/no-such", headers={"Accept": "application/json"}).json() == {"detail": "Not Found"}
    assert client.get("/").headers["x-frame-options"] == "SAMEORIGIN"


def test_who_are_you_is_answered(client, ml_mode):
    from tests.test_ml import say

    assert "Prama" in say(client, "who are you, are you chatgpt?")["reply"]


def test_empty_file_and_plain_csv_numbers(tmp_path):
    from app.products.sheetu.office import scan

    f = tmp_path / "a.csv"
    f.write_text('name,qty,price,amount\nPen,4,10.5,"1,20,000"\nBook,2,99,450\n')
    assert scan(str(f))["sheets"][0]["text_numbers"] == 1


def test_word_check_finds_repeated_words_and_common_slips(tmp_path):
    from docx import Document

    from app.products.sheetu.office import scan

    d = Document()
    d.add_paragraph("This is the the report. We recieved teh file. He had had enough.")
    d.save(tmp_path / "a.docx")
    s = scan(str(tmp_path / "a.docx"))["summary"]
    assert (s["repeated_words"], s["misspellings"]) == (1, 2)


# ------------------------------------------------------------------ found by the hard testing before the public launch
@pytest.mark.parametrize("q", [
    "SELECT status s, COUNT(*) FROM orders GROUP BY status",
    "SELECT `status` `s`, COUNT(*) FROM orders GROUP BY status",
    'SELECT status "Order Status", COUNT(*) FROM orders GROUP BY status',
    "SELECT CASE WHEN amount > 1 THEN 1 ELSE 0 END big, COUNT(*) FROM orders GROUP BY CASE WHEN amount > 1 THEN 1 ELSE 0 END",
    "select c.id, l.amount\nfrom customers c\nleft join lateral (\nselect amount from orders o\nwhere o.customer_id = c.id\n"
    "order by id limit 1) l\non true",
])
def test_valid_sql_is_not_called_broken(q):
    from app.products.dbaba import sqlcorrect

    assert not [f for f in sqlcorrect.check(q)["findings"] if f["kind"] == "error" or f["topic"] == "syntax_slip"]


@pytest.mark.parametrize("q", [
    "SELECT * FROM customers WHERE", "SELECT * FROM customers WHERE city = 'Pune' AND", "SELECT * FROM orders ORDER BY",
    "SELECT first_name,, last_name FROM customers", "SELECT * FROM orders WHERE amount BETWEEN 500 ADN 1000",
    "SELECT status, COUNT(*) FROM orders GROUP BY status HAVNIG COUNT(*) > 1", "DELETE FFROM returns WHERE id = 3",
    "INSERT INO departments (id) VALUES (1)", "SELECT * FROM customers c, orders o WHEER c.id = o.customer_id",
])
def test_mistyped_sql_is_reported_and_no_unreadable_fix_is_offered(q):
    from app.products.dbaba import sqlcorrect
    from app.products.dbaba.sqlsyntax import parse_error

    out = sqlcorrect.check(q)
    assert any(f["topic"] == "syntax_slip" for f in out["findings"])
    assert not out["corrected"] or parse_error(out["corrected"]) is None


def test_sql_of_other_databases_is_not_a_syntax_error():
    from app.products.dbaba.sqlsyntax import parse_error

    for q in ("SELECT TOP 10 * FROM t WITH (NOLOCK)", "SELECT * FROM e START WITH m IS NULL CONNECT BY PRIOR id = m",
              "SELECT * FROM t WHERE a = %(a)s AND b = :b AND c = ?", "SELECT * FROM t WHERE MATCH(a) AGAINST ('x' IN BOOLEAN MODE)",
              "DELETE FROM t WHERE id = 1 RETURNING *", "SELECT j->>'$.a' FROM t LOCK IN SHARE MODE"):
        assert parse_error(q) is None, q


def test_cleanup_never_damages_codes_or_words(tmp_path):
    import openpyxl

    from app.products.sheetu import office

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Item", "Code", "Qty", "Total", "Active"])
    rows = [("a", "001", "10", "=C2*2", True), ("b", "0012", "1,000", "=C3*2", False), ("c", "12345678901234567890", "12", "=C4*2", True),
            ("d", "002", "13", "waived", False)]
    for r in rows:
        ws.append(list(r))
    src, out = str(tmp_path / "a.xlsx"), str(tmp_path / "b.xlsx")
    wb.save(src)
    office.scan(src)                                              # TRUE/FALSE cells are read, not crashed on
    office.fix(src, out, ["data_quality", "text_to_number", "trim_spaces"])
    got = openpyxl.load_workbook(out).worksheets[0]
    assert [got.cell(i, 2).value for i in range(2, 6)] == ["001", "0012", "12345678901234567890", "002"]
    assert got["D5"].value == "waived"


def test_excel_unicode_text_csv_is_read(tmp_path):
    from app.products.sheetu import office

    src, out = tmp_path / "u.csv", tmp_path / "o.csv"
    src.write_text("Name\tCity\n Asha \tनमस्ते\n", encoding="utf-16")
    office.fix(str(src), str(out), ["trim_spaces"])
    assert out.read_text(encoding="utf-8-sig").splitlines() == ["Name,City", "Asha,नमस्ते"]
