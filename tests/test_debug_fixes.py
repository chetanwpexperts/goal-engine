"""Debugging questions: DBaba gives back the corrected query, not only the list of mistakes."""
import pytest

from app.products.dbaba import sqlcorrect as C
from app.products.shared.core import query_in
from app.products.dbaba.dbknow.engines import named

FIXES = [
    ("SELECT DISTINCT COUNT(customer_id) FROM orders;", None, "COUNT(DISTINCT customer_id)"),
    ("SELECT dept, SUM(salary) OVER (GROUP BY dept) FROM employees;", None, "OVER (PARTITION BY dept)"),
    ("WITH big (SELECT * FROM orders WHERE amount > 100) SELECT * FROM big;", None, "WITH big AS (SELECT"),
    ("SELECT name FROM a ORDER BY name UNION SELECT name FROM b;", None, "FROM a UNION"),
    ("DELETE * FROM orders WHERE status = 'Cancelled' AND order_date LIKE '2024%';", None,
     "DELETE FROM orders WHERE status = 'Cancelled' AND order_date >= '2024-01-01' AND order_date < '2025-01-01'"),
    ("SELECT emp_id FROM employees WHERE metadata->'role' = 'Admin';", "postgresql", "metadata->>'role' = 'Admin'"),
    ("UPDATE articles SET stats['views'] = stats['views'] + 1 WHERE article_id = 1;", "postgresql",
     "SET stats = jsonb_set(stats, '{views}', to_jsonb((stats->>'views')::int + 1))"),
]


@pytest.mark.parametrize("sql,engine,want", FIXES)
def test_corrected_query(sql, engine, want):
    r = C.check(sql, engine=engine)
    assert r["corrected"] and want in r["corrected"], r


KEEP = [
    "SELECT COUNT(DISTINCT customer_id) FROM orders;",
    "SELECT * FROM t WHERE name LIKE '2024%';",
    "SELECT emp_id FROM employees WHERE metadata->>'role' = 'Admin';",
    "SELECT dept, SUM(salary) OVER (PARTITION BY dept) FROM employees;",
]


@pytest.mark.parametrize("sql", KEEP)
def test_right_queries_left_alone(sql):
    assert not C.check(sql)["corrected"]


def test_fix_lead_in_reaches_checker():
    assert query_in("Fix this query so it runs:\nSELECT DISTINCT COUNT(x) FROM t;")
    assert query_in("delete * from orders where id = 1")


def test_target_engine_wins():
    assert named("make this mysql query run cleanly on postgres") == "postgresql"
    assert named("convert this mysql query to postgres") == "mysql"
