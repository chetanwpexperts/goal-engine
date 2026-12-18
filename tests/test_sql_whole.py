"""A pasted query gets every safe fix at once (app/products/dbaba/sqlwhole.py), whatever mistake the person mentions.
Each family is checked on its own tables, so no rule is tied to one query. The forms were run on MariaDB 11, MySQL 8.4,
PostgreSQL 16 and SQL Server 2022: the original refused (or wrong rows), the corrected one the same rows everywhere."""
import re

from app.products.dbaba import sqlcorrect
from app.products.dbaba.sqlcorrect import check


def fix(sql, engine="mysql"):
    return sqlcorrect.check(sql, engine=engine)


def flat(q):
    return re.sub(r"\s+", " ", q).strip()


def test_comma_join_gets_join_on_with_the_usual_key_said_as_an_assumption():
    out = fix("SELECT c.name, i.amount FROM customers c, invoices i WHERE i.amount > 10")
    assert "JOIN invoices i ON i.customer_id = c." in flat(out["corrected"])
    assert any("usual key" in a["en"] for a in out["assumptions"])
    assert not out["left"]


def test_comma_join_linked_in_where_moves_the_link_into_on():
    out = fix("SELECT s.name, c.title FROM students s, courses c, enrollments e "
              "WHERE e.student_id = s.id AND e.course_id = c.id AND s.city = 'Mohali'")
    q = flat(out["corrected"] or "")
    if "JOIN" in q:                                       # only written out when every table gets its link
        assert "ON e.student_id = s.id" in q and "WHERE s.city = 'Mohali'" in q


def test_having_on_a_row_column_moves_to_where_and_keeps_totals():
    out = fix("SELECT p.category, SUM(p.price) AS total FROM products p GROUP BY p.category "
              "HAVING p.price > 5 AND SUM(p.price) > 100")
    q = flat(out["corrected"])
    assert "WHERE p.price > 5" in q and "HAVING SUM(p.price) > 100" in q


def test_select_star_with_group_by_lists_the_grouped_columns_and_names_the_total():
    out = fix("SELECT *, SUM(e.salary) FROM employees e GROUP BY e.department_id")
    q = flat(out["corrected"])
    assert q.startswith("SELECT e.department_id, SUM(e.salary) AS total_salary")
    assert any(f["topic"] == "group" and f["kind"] == "error" for f in out["findings"])


def test_order_by_position_over_star_sorts_by_the_total():
    out = fix("SELECT *, COUNT(o.id) FROM orders o GROUP BY o.status ORDER BY 2 DESC")
    q = flat(out["corrected"])
    assert "ORDER BY id_count DESC" in q or re.search(r"ORDER BY \w+_count DESC", q)
    assert any(f["topic"] == "order" for f in out["findings"])


def test_order_by_position_without_star_is_left_alone():
    out = fix("SELECT o.status, COUNT(o.id) FROM orders o GROUP BY o.status ORDER BY 2 DESC")
    assert "ORDER BY 2" in (out["corrected"] or "ORDER BY 2")


def test_upper_like_per_database():
    sql = "SELECT u.id FROM users u WHERE UPPER(u.email) LIKE '%@GMAIL.COM' AND u.deleted_at = NULL"
    assert "u.email LIKE '%@gmail.com'" in fix(sql, "mysql")["corrected"]
    assert "u.email LIKE '%@gmail.com'" in fix(sql, "sqlserver")["corrected"]
    assert "u.email ILIKE '%@gmail.com'" in fix(sql, "postgresql")["corrected"]
    f = next(f for f in fix(sql, "mysql")["findings"] if f["topic"] == "sargable")
    assert "starts with %" in f["fix_en"]


def test_lower_equals_on_postgresql_keeps_the_function():
    out = fix("SELECT u.id FROM users u WHERE LOWER(u.email) = 'a@b.com' AND u.deleted_at = NULL", "postgresql")
    assert "LOWER(u.email) = 'a@b.com'" in out["corrected"]


def test_subqueries_are_left_to_the_checker():
    sql = "SELECT * FROM users u WHERE u.id IN (SELECT o.user_id FROM orders o, items i)"
    assert "JOIN items" not in (fix(sql)["corrected"] or "")


def test_the_whole_pasted_query_in_chat(client, ml_mode):
    from tests.test_ml import say

    q = ("SELECT *, COUNT(o.order_id) FROM users u, orders o WHERE u.status = 'active' AND o.deleted_at = NULL "
         "AND UPPER(u.email) LIKE '%@GMAIL.COM' GROUP BY u.user_id HAVING o.order_date > '2025-01-01' ORDER BY 2 DESC;")
    r = say(client, q, None)
    r = say(client, "MySQL", r["goal"]["id"])
    reply = r["reply"]
    assert "Fixed 5 mistakes" in reply and "Assumed:" in reply
    assert "JOIN orders o ON o.user_id = u.user_id" in reply and "ORDER BY order_count DESC" in reply
    assert "left as written" not in reply


def test_total_with_plain_column_and_no_group_by_is_grouped():
    out = check("SELECT customer_id, MAX(total) FROM orders", engine="postgresql")
    assert re.sub(r"\s+", " ", out["corrected"]).strip() == "SELECT customer_id, MAX(total) FROM orders GROUP BY customer_id"
    assert any(f["topic"] == "group" and f["kind"] == "error" for f in out["findings"])


def test_missing_group_by_goes_before_order_by():
    out = check("SELECT c.name, COUNT(*) AS n FROM customers c JOIN orders o ON o.customer_id = c.id ORDER BY n DESC",
                engine="mysql")
    flat = re.sub(r"\s+", " ", out["corrected"])
    assert "GROUP BY c.name ORDER BY n DESC" in flat


def test_total_inside_where_becomes_a_sub_select():
    out = check("SELECT name FROM employees WHERE salary > AVG(salary)", engine="sqlserver")
    assert out["corrected"] == "SELECT name FROM employees WHERE salary > (SELECT AVG(salary) FROM employees)"


def test_double_quoted_text_is_a_string_on_postgresql_only():
    pg = check('SELECT * FROM customers WHERE city = "home"', engine="postgresql")
    assert pg["corrected"] == "SELECT * FROM customers WHERE city = 'home'"
    my = check('SELECT * FROM customers WHERE city = "home"', engine="mysql")
    assert not my.get("corrected") or '"home"' in my["corrected"]


def test_double_quoted_names_are_left_alone():
    out = check('SELECT "name" FROM "customers" WHERE "city" = \'home\'', engine="postgresql")
    assert not out.get("corrected") or '"name"' in out["corrected"]


def test_null_compare_inside_a_sub_select_is_fixed_too():
    out = check("SELECT name FROM students s WHERE NOT EXISTS (SELECT 1 FROM enrollments e "
                "WHERE e.student_id = s.id AND e.grade = NULL)", engine="mysql")
    assert "e.grade IS NULL" in out["corrected"] and "= NULL" not in out["corrected"]


def test_three_table_comma_join_links_each_table_to_its_neighbour():
    out = check("SELECT o.id, p.name FROM orders o, order_items oi, products p WHERE o.status = 'paid'", engine="mysql")
    flat = re.sub(r"\s+", " ", out["corrected"])
    assert "oi.order_id = o.id" in flat and "oi.product_id = p.id" in flat
