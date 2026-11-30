"""Notes that talk ABOUT a query are not a query, and an e-mail's domain is not a website (seen on the live chat:
'• oi.price * oi.quantity > 100: performing math ...' was checked as SQL and gave 'no table or alias called oi', and
LIKE '%@gmail.com' opened a 'Website: gmail.com' goal)."""

from app.products.dbaba import sqlwrite
from app.products.shared.core import RECIPES, URL_RE, inputs_from_text

NOTES = """What still needs fixing

• SELECT *: Still pulls every column from the orders table instead of only the fields you need.
• LIKE '%@gmail.com': The leading % wildcard forces a scan.
• ORDER BY RAND(): Still forces a sort of every matching row before returning 10 rows.
• oi.price * oi.quantity > 100: Performing math on columns inside a WHERE clause prevents index use."""

NOTES_ONE_LINE = "SELECT *: still pulls every column from the orders table, can we pick only what we need?"


def test_notes_are_not_taken_as_the_query():
    assert inputs_from_text(RECIPES["sql_review"], NOTES, {}) == {}
    assert inputs_from_text(RECIPES["sql_review"], NOTES_ONE_LINE, {}) == {}
    assert not sqlwrite.is_request(NOTES)


def test_real_queries_still_are():
    for q in ("SELECT * FROM t WHERE a = 1", "why slow: SELECT id FROM t WHERE YEAR(d) = 2024",
              "SELECT o.id\nFROM orders o\nWHERE o.note = 'x: y z w'", "-- list\nSELECT a FROM b"):
        assert inputs_from_text(RECIPES["sql_review"], q, {}).get("query"), q


def test_email_domain_is_not_a_website():
    found = [m.group(1) for m in URL_RE.finditer("WHERE email LIKE '%@gmail.com' or mail a@b.in; check shop.example.com and https://x.io/a")]
    assert found == ["shop.example.com", "https://x.io/a"]
