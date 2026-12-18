"""E2 (SQL Server), night 2: queries written in MySQL / MariaDB / PostgreSQL words, put into SQL Server's own words.

The lab is SQL Server 2022 (Developer edition, a test copy). Every practice problem is a requirement, a query a person wrote
in another database's words, and the correct T-SQL query; the correct query's rows come from SQL Server, DBaba (told the
database is SQL Server, rule A) must find the construct, and its corrected query must return exactly those rows on SQL
Server. Where the wrong query is valid on the database it came from (`src`), the corrected query must also return what the
original returned there: a translation keeps the meaning, not just the spelling.

What SQL Server does with each wrong query was recorded in the lab (the night 2 probes: 190 spellings, each with its real
message): most are refused (Msg 102 / 156 / 195 / 207 / 243 / 4145 ...); a few run and give other values (CAST AS DECIMAL
with no size rounds to a whole number, MINUS is read as a table alias, 2 ^ 3 is a bitwise XOR). Needs TEST_MSSQL_PORT.
"""
import os
from decimal import Decimal

import pytest

from app.products.dbaba import sqlcorrect
from app.products.dbaba import sqlport
from app.products.dbaba.sql import analyze_sql
from app.products.dbaba.dbknow import engines as E
from tests.fuzz.db import MSSQL, Engine
from tests.practice import schema as S

LAB_DB = "port_lab"                                  # its own database: practice_lab is the night 1 file's
PAY = "FROM orders o JOIN payments p ON p.order_id = o.id"
RET = "FROM returns r JOIN order_items i ON i.id = r.order_item_id JOIN orders o ON o.id = i.order_id"
# (id, words, wrong query, topic, correct T-SQL, keep row order?, database where the wrong query means it)
P = [
    ("now_where", "orders placed before now", "SELECT id FROM orders WHERE order_date < NOW() ORDER BY id", "dialect",
     "SELECT id FROM orders WHERE order_date < GETDATE() ORDER BY id", True, "mysql"),
    ("curdate", "orders up to today", "SELECT COUNT(*) FROM orders WHERE order_date <= CURDATE()", "dialect",
     "SELECT COUNT(*) FROM orders WHERE order_date <= CAST(GETDATE() AS DATE)", False, "mysql"),
    ("current_date", "orders up to today", "SELECT COUNT(*) FROM orders WHERE order_date <= CURRENT_DATE", "dialect",
     "SELECT COUNT(*) FROM orders WHERE order_date <= CAST(GETDATE() AS DATE)", False, "postgres"),
    ("limit", "the 3 biggest orders", "SELECT id, amount FROM orders ORDER BY amount DESC, id LIMIT 3", "dialect",
     "SELECT TOP (3) id, amount FROM orders ORDER BY amount DESC, id", True, "mysql"),
    ("limit_offset", "page 2 of orders, 3 a page", "SELECT id FROM orders ORDER BY id LIMIT 3 OFFSET 3", "dialect",
     "SELECT id FROM orders ORDER BY id OFFSET 3 ROWS FETCH NEXT 3 ROWS ONLY", True, "postgres"),
    ("limit_comma", "page 2 of orders, 3 a page", "SELECT id FROM orders ORDER BY id LIMIT 3, 3", "dialect",
     "SELECT id FROM orders ORDER BY id OFFSET 3 ROWS FETCH NEXT 3 ROWS ONLY", True, "mysql"),
    ("limit_distinct", "the first two cities by name", "SELECT DISTINCT city FROM customers WHERE city IS NOT NULL ORDER BY city LIMIT 2",
     "dialect", "SELECT DISTINCT TOP (2) city FROM customers WHERE city IS NOT NULL ORDER BY city", True, "mysql"),
    ("limit_in_where", "customers of the 2 latest orders",
     "SELECT first_name FROM customers WHERE id IN (SELECT customer_id FROM (SELECT customer_id FROM orders ORDER BY order_date DESC LIMIT 2) t)",
     "dialect", "SELECT first_name FROM customers WHERE id IN (SELECT TOP (2) customer_id FROM orders ORDER BY order_date DESC)", False, "postgres"),
    ("fetch_first", "the first 3 orders", "SELECT id FROM orders ORDER BY id FETCH FIRST 3 ROWS ONLY", "dialect",
     "SELECT TOP (3) id FROM orders ORDER BY id", True, "postgres"),
    ("date_add", "each order's due date, 10 days later", "SELECT id, DATE_ADD(order_date, INTERVAL 10 DAY) AS due FROM orders ORDER BY id",
     "dialect", "SELECT id, DATEADD(DAY, 10, order_date) AS due FROM orders ORDER BY id", True, "mysql"),
    ("date_sub_month", "a month before each order", "SELECT id, DATE_SUB(order_date, INTERVAL 1 MONTH) AS d FROM orders ORDER BY id",
     "dialect", "SELECT id, DATEADD(MONTH, -1, order_date) AS d FROM orders ORDER BY id", True, "mysql"),
    ("adddate_days", "5 days after each order", "SELECT id, ADDDATE(order_date, 5) AS d FROM orders ORDER BY id", "dialect",
     "SELECT id, DATEADD(DAY, 5, order_date) AS d FROM orders ORDER BY id", True, "mysql"),
    ("interval_plus", "each order's due date, 2 weeks later", "SELECT id, order_date + INTERVAL 2 WEEK AS due FROM orders ORDER BY id",
     "dialect", "SELECT id, DATEADD(WEEK, 2, order_date) AS due FROM orders ORDER BY id", True, "mysql"),
    ("interval_where", "orders in the 30 days before 31 July",
     "SELECT id FROM orders WHERE order_date >= DATE '2024-07-31' - INTERVAL 30 DAY ORDER BY id", "dialect",
     "SELECT id FROM orders WHERE order_date >= '2024-07-01' ORDER BY id", True, "mysql"),
    ("interval_pg", "orders in the 30 days before 31 July",
     "SELECT id FROM orders WHERE order_date >= DATE '2024-07-31' - INTERVAL '30 days' ORDER BY id", "dialect",
     "SELECT id FROM orders WHERE order_date >= '2024-07-01' ORDER BY id", True, "postgres"),
    ("interval_now", "orders in the last year", "SELECT COUNT(*) FROM orders WHERE order_date > NOW() - INTERVAL 1 YEAR", "dialect",
     "SELECT COUNT(*) FROM orders WHERE order_date > DATEADD(YEAR, -1, GETDATE())", False, "mysql"),
    ("date_literal", "orders from July on", "SELECT COUNT(*) FROM orders WHERE order_date >= DATE '2024-07-01'", "dialect",
     "SELECT COUNT(*) FROM orders WHERE order_date >= '2024-07-01'", False, "postgres"),
    ("datediff_my", "days from order to each payment", f"SELECT o.id, DATEDIFF(p.paid_at, o.order_date) AS days {PAY} ORDER BY o.id, p.id",
     "dialect", f"SELECT o.id, DATEDIFF(DAY, o.order_date, p.paid_at) AS days {PAY} ORDER BY o.id, p.id", True, "mysql"),
    ("timestampdiff", "whole days from order to payment", f"SELECT o.id, TIMESTAMPDIFF(DAY, o.order_date, p.paid_at) AS d {PAY} ORDER BY o.id, p.id",
     "dialect", f"SELECT o.id, DATEDIFF(DAY, o.order_date, p.paid_at) AS d {PAY} ORDER BY o.id, p.id", True, "mysql"),
    ("date_minus_date", "days from order to return", f"SELECT r.id, r.returned_on - o.order_date AS days {RET} ORDER BY r.id",
     "date_math", f"SELECT r.id, DATEDIFF(DAY, o.order_date, r.returned_on) AS days {RET} ORDER BY r.id", True, "postgres"),
    ("date_plus_n", "a week after each order", "SELECT id, order_date + 7 AS d FROM orders ORDER BY id", "date_math",
     "SELECT id, DATEADD(DAY, 7, order_date) AS d FROM orders ORDER BY id", True, "postgres"),
    ("extract", "the month of each order", "SELECT id, EXTRACT(MONTH FROM order_date) AS m FROM orders ORDER BY id", "dialect",
     "SELECT id, MONTH(order_date) AS m FROM orders ORDER BY id", True, "postgres"),
    ("dayofmonth", "the day of each order", "SELECT id, DAYOFMONTH(order_date) AS d FROM orders ORDER BY id", "dialect",
     "SELECT id, DAY(order_date) AS d FROM orders ORDER BY id", True, "mysql"),
    ("date_fn", "the date of each payment", "SELECT id, DATE(paid_at) AS d FROM payments ORDER BY id", "dialect",
     "SELECT id, CAST(paid_at AS DATE) AS d FROM payments ORDER BY id", True, "mysql"),
    ("date_format", "order dates as day/month/year", "SELECT id, DATE_FORMAT(order_date, '%d/%m/%Y') AS shown FROM orders ORDER BY id",
     "dialect", "SELECT id, CONVERT(VARCHAR(10), order_date, 103) AS shown FROM orders ORDER BY id", True, "mysql"),
    ("to_char", "orders per month as YYYY-MM",
     "SELECT to_char(order_date, 'YYYY-MM') AS month, COUNT(*) AS n FROM orders GROUP BY to_char(order_date, 'YYYY-MM') ORDER BY month",
     "dialect", "SELECT LEFT(CONVERT(VARCHAR(10), order_date, 23), 7) AS month, COUNT(*) AS n FROM orders "
                "GROUP BY LEFT(CONVERT(VARCHAR(10), order_date, 23), 7) ORDER BY month", True, "postgres"),
    ("date_trunc", "orders per month (first day)",
     "SELECT DATE_TRUNC('month', order_date) AS month, COUNT(*) AS n FROM orders GROUP BY DATE_TRUNC('month', order_date) ORDER BY month",
     "dialect", "SELECT DATEFROMPARTS(YEAR(order_date), MONTH(order_date), 1) AS month, COUNT(*) AS n FROM orders "
                "GROUP BY DATEFROMPARTS(YEAR(order_date), MONTH(order_date), 1) ORDER BY month", True, None),
    ("str_to_date", "orders from 1 July on", "SELECT COUNT(*) FROM orders WHERE order_date >= STR_TO_DATE('01/07/2024', '%d/%m/%Y')",
     "dialect", "SELECT COUNT(*) FROM orders WHERE order_date >= '2024-07-01'", False, "mysql"),
    ("ifnull", "each order's discount, 0 when there is none", "SELECT id, IFNULL(discount, 0) AS d FROM orders ORDER BY id", "dialect",
     "SELECT id, COALESCE(discount, 0) AS d FROM orders ORDER BY id", True, "mysql"),
    ("nvl", "each order's shipping, 0 when there is none", "SELECT id, NVL(shipping, 0) AS s FROM orders ORDER BY id", "dialect",
     "SELECT id, COALESCE(shipping, 0) AS s FROM orders ORDER BY id", True, None),
    ("if_fn", "big or small orders", "SELECT id, IF(amount > 1000, 'big', 'small') AS size FROM orders ORDER BY id", "dialect",
     "SELECT id, CASE WHEN amount > 1000 THEN 'big' ELSE 'small' END AS size FROM orders ORDER BY id", True, "mysql"),
    ("length", "how long each first name is", "SELECT id, LENGTH(first_name) AS n FROM customers ORDER BY id", "dialect",
     "SELECT id, LEN(first_name) AS n FROM customers ORDER BY id", True, "mysql"),
    ("char_length", "how long each last name is", "SELECT id, CHAR_LENGTH(last_name) AS n FROM customers ORDER BY id", "dialect",
     "SELECT id, LEN(last_name) AS n FROM customers ORDER BY id", True, "postgres"),
    ("substr", "the first 4 letters of each email", "SELECT id, SUBSTR(email, 1, 4) AS s FROM customers ORDER BY id", "dialect",
     "SELECT id, LEFT(email, 4) AS s FROM customers ORDER BY id", True, "postgres"),
    ("substr_rest", "each email from its 3rd letter", "SELECT id, SUBSTR(email, 3) AS s FROM customers ORDER BY id", "dialect",
     "SELECT id, STUFF(email, 1, 2, '') AS s FROM customers ORDER BY id", True, "mysql"),
    ("locate", "where the @ is in each email", "SELECT id, LOCATE('@', email) AS at FROM customers ORDER BY id", "dialect",
     "SELECT id, CHARINDEX('@', email) AS at FROM customers ORDER BY id", True, "mysql"),
    ("instr", "where the @ is in each email", "SELECT id, INSTR(email, '@') AS at FROM customers ORDER BY id", "dialect",
     "SELECT id, CHARINDEX('@', email) AS at FROM customers ORDER BY id", True, "mysql"),
    ("strpos", "where the @ is in each email", "SELECT id, STRPOS(email, '@') AS at FROM customers ORDER BY id", "dialect",
     "SELECT id, CHARINDEX('@', email) AS at FROM customers ORDER BY id", True, "postgres"),
    ("position", "where the @ is in each email", "SELECT id, POSITION('@' IN email) AS at FROM customers ORDER BY id", "dialect",
     "SELECT id, CHARINDEX('@', email) AS at FROM customers ORDER BY id", True, "postgres"),
    ("ucase", "cities in capitals", "SELECT id, UCASE(city) AS c FROM customers ORDER BY id", "dialect",
     "SELECT id, UPPER(city) AS c FROM customers ORDER BY id", True, "mysql"),
    ("lcase", "statuses in small letters", "SELECT id, LCASE(status) AS s FROM orders ORDER BY id", "dialect",
     "SELECT id, LOWER(status) AS s FROM orders ORDER BY id", True, "mysql"),
    ("concat_pipes", "full names", "SELECT id, first_name || ' ' || last_name AS name FROM customers ORDER BY id", "dialect",
     "SELECT id, CONCAT(first_name, ' ', last_name) AS name FROM customers ORDER BY id", True, "postgres"),
    ("group_concat", "each customer's order statuses, in order",
     "SELECT customer_id, GROUP_CONCAT(status ORDER BY id SEPARATOR ',') AS s FROM orders GROUP BY customer_id ORDER BY customer_id",
     "dialect", "SELECT customer_id, STRING_AGG(status, ',') WITHIN GROUP (ORDER BY id) AS s FROM orders GROUP BY customer_id "
                "ORDER BY customer_id", True, "mysql"),
    ("string_agg_pg", "each customer's order statuses, in order",
     "SELECT customer_id, STRING_AGG(status, ',' ORDER BY id) AS s FROM orders GROUP BY customer_id ORDER BY customer_id",
     "dialect", "SELECT customer_id, STRING_AGG(status, ',') WITHIN GROUP (ORDER BY id) AS s FROM orders GROUP BY customer_id "
                "ORDER BY customer_id", True, "postgres"),
    ("backticks", "big orders", "SELECT `id`, `status` FROM `orders` WHERE `amount` > 1000 ORDER BY `id`", "dialect",
     "SELECT id, status FROM orders WHERE amount > 1000 ORDER BY id", True, "mysql"),
    ("ilike", "customers whose email starts with aarav, any case", "SELECT id FROM customers WHERE email ILIKE 'aarav%' ORDER BY id",
     "dialect", "SELECT id FROM customers WHERE email LIKE 'aarav%' ORDER BY id", True, "postgres"),
    ("pg_cast_int", "amounts as whole numbers", "SELECT id, amount::int AS a FROM orders ORDER BY id", "dialect",
     "SELECT id, CAST(amount AS INT) AS a FROM orders ORDER BY id", True, "postgres"),
    ("pg_cast_text", "order ids as text", "SELECT id::text AS t FROM orders ORDER BY id", "dialect",
     "SELECT CAST(id AS VARCHAR(10)) AS t FROM orders ORDER BY id", True, "postgres"),
    ("convert_my", "amounts as whole numbers", "SELECT id, CONVERT(amount, SIGNED) AS a FROM orders ORDER BY id", "dialect",
     "SELECT id, CAST(amount AS BIGINT) AS a FROM orders ORDER BY id", True, "mysql"),
    ("cast_signed", "amounts as whole numbers", "SELECT id, CAST(amount AS SIGNED) AS a FROM orders ORDER BY id", "dialect",
     "SELECT id, CAST(amount AS BIGINT) AS a FROM orders ORDER BY id", True, "mysql"),
    ("cast_decimal", "a third of each order", "SELECT id, CAST(amount / 3 AS DECIMAL) AS third FROM orders ORDER BY id", "cast_size",
     "SELECT id, ROUND(amount / 3, 2) AS third FROM orders ORDER BY id", True, "postgres"),
    ("ceil", "orders split in 7 parts, rounded up", "SELECT id, CEIL(amount / 7) AS part FROM orders ORDER BY id", "dialect",
     "SELECT id, CEILING(amount / 7) AS part FROM orders ORDER BY id", True, "mysql"),
    ("truncate_fn", "a seventh of each order, cut to 1 decimal", "SELECT id, TRUNCATE(amount / 7, 1) AS part FROM orders ORDER BY id",
     "dialect", "SELECT id, ROUND(amount / 7, 1, 1) AS part FROM orders ORDER BY id", True, "mysql"),
    ("mod_fn", "orders in 3 groups by id", "SELECT id, MOD(id, 3) AS g FROM orders ORDER BY id", "dialect",
     "SELECT id, id % 3 AS g FROM orders ORDER BY id", True, "mysql"),
    ("mod_word", "orders in 3 groups by id", "SELECT id, id MOD 3 AS g FROM orders ORDER BY id", "dialect",
     "SELECT id, id % 3 AS g FROM orders ORDER BY id", True, "mysql"),
    ("repeat", "a star for each item in stock, up to 5", "SELECT id, REPEAT('*', LEAST(stock, 5)) AS bar FROM products ORDER BY id", "dialect",
     "SELECT id, REPLICATE('*', CASE WHEN stock < 5 THEN stock ELSE 5 END) AS bar FROM products ORDER BY id", True, "mysql"),
    ("lpad", "order codes padded to 5 characters", "SELECT id, LPAD(status, 8, '.') AS code FROM orders ORDER BY id", "dialect",
     "SELECT id, CASE WHEN LEN(status) >= 8 THEN LEFT(status, 8) ELSE RIGHT(REPLICATE('.', 8) + status, 8) END AS code FROM orders ORDER BY id", True, "mysql"),
    ("from_dual", "two plus two", "SELECT 2 + 2 FROM DUAL", "dialect", "SELECT 2 + 2", False, "mysql"),
    ("where_true", "every order", "SELECT id FROM orders WHERE TRUE ORDER BY id", "dialect", "SELECT id FROM orders ORDER BY id", True, "postgres"),
    ("nulls_last", "orders by discount, biggest first, no discount last",
     "SELECT id, discount FROM orders ORDER BY discount DESC NULLS LAST, id", "dialect",
     "SELECT id, discount FROM orders ORDER BY CASE WHEN discount IS NULL THEN 1 ELSE 0 END, discount DESC, id", True, "postgres"),
    ("with_recursive", "the numbers 1 to 5",
     "WITH RECURSIVE t AS (SELECT 1 AS n UNION ALL SELECT n + 1 FROM t WHERE n < 5) SELECT n FROM t", "dialect",
     "SELECT value AS n FROM GENERATE_SERIES(1, 5)", False, "postgres"),
    ("minus", "customers with no orders",
     "SELECT id FROM customers MINUS SELECT customer_id FROM orders", "dialect",
     "SELECT id FROM customers EXCEPT SELECT customer_id FROM orders", False, None),
]
# the wrong queries SQL Server runs, with other values (no error): those are 'wrong', said and fixed all the same
RUNS = {"cast_decimal", "minus"}


@pytest.fixture(scope="module")
def ms():
    if not MSSQL["port"]:
        pytest.skip("needs SQL Server (TEST_MSSQL_PORT)")
    eng = Engine(MSSQL).open()
    S.build(eng, LAB_DB)
    yield eng
    eng.conn.close()


def _rows(eng, sql, ordered):
    return S.rows(eng, sql, ordered=ordered)


def _fails(eng, sql) -> bool:
    try:
        eng.run(sql)
    except Exception:  # noqa: BLE001 - any refusal from the server
        return True
    return False


def test_the_bank_has_enough_problems():
    assert len(P) >= 55 and len({p[0] for p in P}) == len(P)


@pytest.mark.parametrize("pid,words,wrong,topic,fix,ordered,src", P, ids=[p[0] for p in P])
def test_dbaba_finds_and_fixes(ms, pid, words, wrong, topic, fix, ordered, src):
    res = analyze_sql(f"{wrong.rstrip(';')};\n\n{words}", engine="sqlserver")
    found = [f for f in res["correct"]["findings"] if f["topic"] == topic]
    assert found, (pid, [(f["topic"], f["title_en"]) for f in res["correct"]["findings"]])
    assert all(f.get("basis") for f in found), (pid, "every finding names its fundamental")
    extra = [f["title_en"] for f in res["correct"]["findings"] if f["kind"] in ("error", "wrong") and f["topic"] not in sqlport.PORT_TOPICS]
    assert not extra, (pid, extra)
    offered = res["correct"].get("corrected")
    assert offered, (pid, "no corrected query")
    again = sqlcorrect.check(offered, engine="sqlserver")["findings"]
    assert not [f for f in again if f["kind"] in ("error", "wrong")], (pid, offered, again)
    assert _rows(ms, offered, ordered) == _rows(ms, fix, ordered), (pid, offered)


def test_the_lab_table(ms):
    """What SQL Server really does with each wrong query: refused, or (RUNS) runs with other values."""
    for pid, _w, wrong, _t, fix, ordered, _s in P:
        if pid in RUNS:
            assert _rows(ms, wrong, ordered) != _rows(ms, fix, ordered), pid
        else:
            assert _fails(ms, wrong), pid
    one = ms.run("SELECT CAST('5.555' AS DECIMAL), 2 ^ 3, 7 / 2, LEN('ab  '), DATEADD(MONTH, 1, '2024-01-31')")[0]
    assert (one[0], one[1], one[2], one[3], str(one[4])[:10]) == (Decimal(6), 1, 3, 2, "2024-02-29")


def test_a_translation_keeps_the_meaning(ms):
    """Where the wrong query runs on the database it came from, the T-SQL rewrite returns what it returned there."""
    engines = S.engines()
    if len(engines) < 2:
        pytest.skip("needs MariaDB/MySQL and PostgreSQL")
    for pid, words, wrong, _t, _f, ordered, src in P:
        if not src or pid in ("now_where", "curdate", "current_date", "interval_now"):
            continue                                        # 'today' is another day on each server's clock: compared above
        offered = analyze_sql(f"{wrong};\n\n{words}", engine="sqlserver")["correct"]["corrected"]
        eng = engines[src]
        there = S.rows(eng, wrong, ordered=ordered)
        here = _rows(ms, offered, ordered)
        assert [tuple(r) for r in there] == here, (pid, src, there, here, offered)


def test_every_refused_word_is_refused_by_sql_server_and_every_rewrite_runs(ms):
    """The dialect file's 'refuses' entries, each tried on SQL Server: the other database's word fails, the T-SQL runs."""
    samples = {
        "backticks": "SELECT `id` FROM orders", "pg_cast_text": "SELECT id::text FROM orders", "pg_cast_int": "SELECT amount::int FROM orders",
        "pg_cast_bigint": "SELECT id::bigint FROM orders", "pg_cast_num": "SELECT amount::numeric FROM orders",
        "pg_cast_float": "SELECT amount::float8 FROM orders", "pg_cast_date": "SELECT order_date::date FROM orders",
        "pg_cast_ts": "SELECT order_date::timestamp FROM orders", "pg_cast_other": "SELECT amount::money FROM orders",
        "ilike": "SELECT id FROM customers WHERE city ILIKE 'p%'", "from_dual": "SELECT 1 FROM DUAL",
        "current_date_bare": "SELECT CURRENT_DATE", "sysdate_bare": "SELECT SYSDATE",
        "date_literal": "SELECT DATE '2024-01-05'", "timestamp_literal": "SELECT TIMESTAMP '2024-01-05 10:00:00'",
        "fetch_first": "SELECT id FROM orders ORDER BY id FETCH FIRST 2 ROWS ONLY", "concat_pipes": "SELECT first_name || last_name FROM customers",
        "where_true": "SELECT id FROM orders WHERE TRUE", "where_false": "SELECT id FROM orders WHERE FALSE",
        "true_value": "SELECT TRUE", "false_value": "SELECT FALSE", "order_by_random": "SELECT id FROM orders ORDER BY RANDOM()",
        "except_all": "SELECT id FROM orders EXCEPT ALL SELECT order_id FROM payments",
        "cross_lateral": "SELECT c.id, x.n FROM customers c JOIN LATERAL (SELECT COUNT(*) AS n FROM orders o WHERE o.customer_id = c.id) x ON true",
        "left_lateral": "SELECT c.id, x.n FROM customers c LEFT JOIN LATERAL (SELECT COUNT(*) AS n FROM orders o WHERE o.customer_id = c.id) x ON TRUE",
        "lateral_on": "SELECT c.id, x.n FROM customers c JOIN LATERAL (SELECT customer_id, COUNT(*) AS n FROM orders GROUP BY customer_id) x ON x.customer_id = c.id",
        "cross_lateral_word": "SELECT c.id, x.n FROM customers c CROSS JOIN LATERAL (SELECT COUNT(*) AS n FROM orders o WHERE o.customer_id = c.id) x",
        "distinct_on": "SELECT DISTINCT ON (customer_id) customer_id, id FROM orders ORDER BY customer_id, id",
        "regexp": "SELECT id FROM customers WHERE email REGEXP '^a'", "div_word": "SELECT 7 DIV 2", "mod_word": "SELECT 7 MOD 2",
        "nulls_last": "SELECT id FROM orders ORDER BY discount NULLS LAST", "nulls_first": "SELECT id FROM orders ORDER BY discount NULLS FIRST",
        "returning": "INSERT INTO categories (id, name) VALUES (9, 'x') RETURNING id",
        "insert_ignore": "INSERT IGNORE INTO categories (id, name) VALUES (9, 'x')",
        "replace_into": "REPLACE INTO categories (id, name) VALUES (1, 'x')",
        "on_duplicate": "INSERT INTO categories (id, name) VALUES (1, 'x') ON DUPLICATE KEY UPDATE name = 'y'",
        "on_conflict": "INSERT INTO categories (id, name) VALUES (1, 'x') ON CONFLICT (id) DO NOTHING",
        "show_tables": "SHOW TABLES", "describe": "DESCRIBE orders", "show_columns": "SHOW COLUMNS FROM orders",
        "start_transaction": "START TRANSACTION; ROLLBACK", "begin_alone": "BEGIN; ROLLBACK",
        "autocommit_off": "SET autocommit = 0", "autocommit_on": "SET autocommit = 1", "lock_tables": "LOCK TABLES orders READ",
        "unlock_tables": "UNLOCK TABLES", "for_update": "SELECT id FROM orders WHERE id = 1 FOR UPDATE",
        "savepoint": "BEGIN TRANSACTION; SAVEPOINT a; ROLLBACK", "rollback_to": "BEGIN TRANSACTION; SAVE TRANSACTION a; ROLLBACK TO SAVEPOINT a; ROLLBACK",
        "release_savepoint": "RELEASE SAVEPOINT a", "set_session_iso": "SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED",
        "using_join": "SELECT o.id FROM orders o JOIN payments p USING (id)", "natural_join": "SELECT id FROM orders NATURAL JOIN payments",
        "filter_clause": "SELECT COUNT(*) FILTER (WHERE amount > 1000) FROM orders", "qualify": "SELECT id FROM orders QUALIFY ROW_NUMBER() OVER (ORDER BY id) = 1",
        "json_arrow": "SELECT name->'a' FROM categories", "limit_change": "DELETE FROM returns WHERE id = 99 LIMIT 1",
        "auto_increment": "CREATE TABLE ai_t (id INT AUTO_INCREMENT PRIMARY KEY)", "serial": "CREATE TABLE ai_t (id SERIAL PRIMARY KEY)",
        "bigserial": "CREATE TABLE ai_t (id BIGSERIAL PRIMARY KEY)",
        "generated_identity": "CREATE TABLE ai_t (id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY)",
        "boolean_type": "CREATE TABLE ai_t (id INT, ok BOOLEAN)", "unsigned": "CREATE TABLE ai_t (id INT UNSIGNED)",
        "enum_type": "CREATE TABLE ai_t (s ENUM('a', 'b'))", "text_type": "CREATE TABLE ai_t (id INT, note TEXT)", "long_text": "CREATE TABLE ai_t (id INT, note LONGTEXT)",
        "varchar_no_size": "CREATE TABLE ai_t (id INT, name VARCHAR)", "engine_option": "CREATE TABLE ai_t (id INT) ENGINE=InnoDB",
        "column_comment": "CREATE TABLE ai_t (id INT COMMENT 'the id')",
        "on_update_ts": "CREATE TABLE ai_t (id INT, ts DATETIME DEFAULT GETDATE() ON UPDATE CURRENT_TIMESTAMP)",
        "create_if_not_exists": "CREATE TABLE IF NOT EXISTS ai_t (id INT)", "index_if_not_exists": "CREATE INDEX IF NOT EXISTS ix_o ON orders (status)",
        "drop_cascade": "DROP TABLE ai_t CASCADE", "modify_column": "ALTER TABLE ai_t MODIFY id BIGINT",
        "add_column_word": "ALTER TABLE ai_t ADD COLUMN note NVARCHAR(10)", "rename_column": "ALTER TABLE ai_t RENAME COLUMN id TO code",
        "rename_table": "RENAME TABLE ai_t TO ai_u", "set_names": "SET NAMES utf8mb4", "explain": "EXPLAIN SELECT id FROM orders",
        "with_recursive": "WITH RECURSIVE t AS (SELECT 1 AS n) SELECT n FROM t",
        "minus": "SELECT id FROM customers MINUS SELECT customer_id FROM orders",
        "offset_no_rows": "SELECT id FROM orders ORDER BY id OFFSET 2",                       # E2 night 5
    }
    d = E.dialect("sqlserver")
    assert {r["id"] for r in d["refuses"]} == set(samples)
    assert d["proven"] == ["sqlserver"] and E.syntax_family("sqlserver") == "sqlserver"
    ms.run("DROP TABLE IF EXISTS ai_t")
    for r in d["refuses"]:
        q = samples[r["id"]]
        if r["id"] in ("modify_column", "add_column_word", "rename_column", "rename_table", "drop_cascade"):
            ms.run("DROP TABLE IF EXISTS ai_t")
            ms.run("CREATE TABLE ai_t (id INT)")
        if r.get("kind") == "wrong":
            assert not _fails(ms, q), r["id"]                # runs, with other rows
        else:
            assert _fails(ms, q), r["id"]
        ms.run("IF @@TRANCOUNT > 0 ROLLBACK")
        if r.get("kind") == "wrong":
            ms.run("DROP TABLE IF EXISTS ai_t")                # it ran and made the table
        res = sqlcorrect.check(q, engine="sqlserver")
        assert any(f["topic"] == "dialect" for f in res["findings"]), (r["id"], res["findings"])
        if res["corrected"] and r["id"] not in ("lock_tables", "unlock_tables"):
            ms.run("BEGIN TRANSACTION")
            try:
                ms.run(res["corrected"])                       # SQL Server's own words run
            except Exception as e:  # noqa: BLE001
                raise AssertionError((r["id"], res["corrected"], e))
            finally:
                ms.run("IF @@TRANCOUNT > 0 ROLLBACK")
        ms.run("DROP TABLE IF EXISTS ai_t")
    calls = {"now": "NOW()", "curdate": "CURDATE()", "current_date": "CURRENT_DATE()", "curtime": "CURTIME()", "sysdate": "SYSDATE()",
             "unix_timestamp": "UNIX_TIMESTAMP()", "date_add": "DATE_ADD(order_date, INTERVAL 3 WEEK)", "adddate": "ADDDATE(order_date, INTERVAL 2 DAY)",
             "date_sub": "DATE_SUB(order_date, INTERVAL 1 QUARTER)", "subdate": "SUBDATE(order_date, 5)", "datediff": "DATEDIFF('2024-12-31', order_date)",
             "date": "DATE(order_date)", "hour": "HOUR('2024-01-01 10:20:30')", "minute": "MINUTE('2024-01-01 10:20:30')",
             "second": "SECOND('2024-01-01 10:20:30')", "dayofmonth": "DAYOFMONTH(order_date)", "dayofyear": "DAYOFYEAR(order_date)",
             "date_format": "DATE_FORMAT(order_date, '%Y-%m')", "to_char": "to_char(order_date, 'YYYY-MM-DD')",
             "date_trunc": "DATE_TRUNC('year', order_date)", "ifnull": "IFNULL(discount, 0)", "nvl": "NVL(discount, 0)",
             "length": "LENGTH(status)", "char_length": "CHAR_LENGTH(status)", "character_length": "CHARACTER_LENGTH(status)",
             "substr": "SUBSTR(status, 2)", "locate": "LOCATE('a', status, 2)", "instr": "INSTR(status, 'a')", "strpos": "STRPOS(status, 'a')",
             "ucase": "UCASE(status)", "lcase": "LCASE(status)", "last_insert_id": "LAST_INSERT_ID()", "lastval": "LASTVAL()",
             "if": "IF(amount > 1000, 1, 0)", "ceil": "CEIL(amount)", "truncate": "TRUNCATE(amount, -2)", "trunc": "TRUNC(amount, 0)",
             "ln": "LN(amount)", "mod": "MOD(id, 2)", "repeat": "REPEAT('x', 2)", "lpad": "LPAD(status, 9, '-')", "rpad": "RPAD(status, 9, '-')"}
    assert {c["fn"] for c in d["port"]["calls"]} == set(calls)
    for fn, expr in calls.items():
        q = f"SELECT {expr} AS v FROM orders"
        assert _fails(ms, q), fn
        res = sqlcorrect.check(q, engine="sqlserver")
        assert res["corrected"] and any(f["topic"] == "dialect" for f in res["findings"]), (fn, res["findings"])
        ms.run(res["corrected"])
    for fn, expr in {"position": "POSITION('a' IN status)", "extract": "EXTRACT(DAY FROM order_date)",
                     "group_concat": "GROUP_CONCAT(status SEPARATOR '/')", "string_agg": "STRING_AGG(status, '/' ORDER BY id)",
                     "convert": "CONVERT(amount, SIGNED)", "timestampdiff": "TIMESTAMPDIFF(MINUTE, order_date, '2024-12-31 10:00:00')",
                     "str_to_date": "STR_TO_DATE('31-12-2024', '%d-%m-%Y')", "to_date": "TO_DATE('2024-12-31', 'YYYY-MM-DD')"}.items():
        q = f"SELECT {expr} AS v FROM orders"
        assert _fails(ms, q), fn
        res = sqlcorrect.check(q, engine="sqlserver")
        assert res["corrected"], fn
        ms.run(res["corrected"])


def test_silent_casts_are_said_and_fixed(ms):
    """CAST to a type with no size runs on SQL Server and loses part of the value; each is 'wrong', with the lab's numbers."""
    for typ, value in [("DECIMAL", "'5.555'"), ("NUMERIC", "'5.555'"), ("VARCHAR", "REPLICATE('x', 36)"), ("CHAR", "12345"),
                       ("TIMESTAMP", "'2024-01-01'")]:
        q = f"SELECT CAST({value} AS {typ}) AS v"
        res = sqlcorrect.check(q, engine="sqlserver")
        f = [x for x in res["findings"] if x["topic"] == "cast_size"]
        assert f and f[0]["kind"] == "wrong", (typ, res["findings"])
        assert ms.run(q)[0][0] != ms.run(res["corrected"])[0][0], typ


def test_xor_is_said_not_rewritten():
    res = sqlcorrect.check("SELECT 2 ^ 3 AS v", engine="sqlserver")
    f = [x for x in res["findings"] if x["topic"] == "power_xor"]
    assert f and f[0]["kind"] == "check" and "POWER(2, 3)" in f[0]["fix_en"]


def test_sql_server_words_get_no_dialect_findings():
    """No false alarms: SQL Server's own words are left alone when the database is SQL Server."""
    for sql in [
        "SELECT TOP (5) id, DATEADD(DAY, 7, order_date), DATEDIFF(DAY, order_date, GETDATE()), EOMONTH(order_date) FROM orders ORDER BY id",
        "SELECT id FROM orders ORDER BY id OFFSET 2 ROWS FETCH NEXT 3 ROWS ONLY",
        "SELECT ISNULL(discount, 0), COALESCE(shipping, 0), IIF(amount > 1000, 'big', 'small'), CHARINDEX('a', status), LEN(status) FROM orders",
        "SELECT customer_id, STRING_AGG(status, ',') WITHIN GROUP (ORDER BY id) FROM orders GROUP BY customer_id",
        "SELECT first_name + ' ' + last_name, CONCAT(first_name, ' ', last_name), LEFT(email, 3), SUBSTRING(email, 2, 4) FROM customers",
        "SELECT CONVERT(VARCHAR(10), order_date, 103), FORMAT(order_date, 'yyyy-MM'), CAST(amount AS INT), CONVERT(INT, amount) FROM orders",
        "SELECT DATEPART(YEAR, order_date), YEAR(order_date), DATETRUNC(MONTH, order_date) FROM orders",
        "SELECT [id], [status] FROM [orders] WHERE status = N'paid'",
        "SELECT id FROM orders WITH (NOLOCK) WHERE id = 1",
        "SELECT SCOPE_IDENTITY(), @@ROWCOUNT, NEWID()",
        "BEGIN TRANSACTION; SAVE TRANSACTION a; ROLLBACK TRANSACTION a; COMMIT",
        "CREATE TABLE t_ok (id INT IDENTITY(1,1) PRIMARY KEY, ok BIT NOT NULL DEFAULT 0, note NVARCHAR(MAX), at DATETIME2 DEFAULT SYSDATETIME())",
        "SELECT c.id, x.n FROM customers c CROSS APPLY (SELECT COUNT(*) AS n FROM orders o WHERE o.customer_id = c.id) x",
    ]:
        bad = [(f["topic"], f["title_en"]) for f in sqlcorrect.check(sql, engine="sqlserver")["findings"]
               if f["kind"] in ("error", "wrong") and f["topic"] in sqlport.PORT_TOPICS]
        assert not bad, (sql, bad)


def test_the_same_words_are_left_alone_on_mysql_and_postgresql():
    """The SQL Server rules belong to SQL Server (rule B): MySQL's LIMIT and PostgreSQL's ::date stay valid there."""
    for engine, sql in [("mariadb", "SELECT DATE_ADD(order_date, INTERVAL 7 DAY), NOW(), IFNULL(discount, 0) FROM orders ORDER BY id LIMIT 3"),
                        ("postgresql", "SELECT order_date::date, now() - INTERVAL '7 days', EXTRACT(YEAR FROM order_date) FROM orders LIMIT 3")]:
        bad = [f["title_en"] for f in sqlcorrect.check(sql, engine=engine)["findings"] if f["kind"] in ("error", "wrong")]
        assert not bad, (engine, bad)


def test_translate_to_sql_server_is_rewritten_and_labelled():
    t = sqlport.translate("SELECT id, DATE_ADD(order_date, INTERVAL 7 DAY) AS due, IFNULL(discount, 0) FROM orders WHERE order_date < NOW() "
                          "ORDER BY id LIMIT 5", "sqlserver", "mysql")
    assert not t["notes_only"]
    assert "DATEADD(DAY, 7, order_date)" in t["sql"] and "GETDATE()" in t["sql"] and "TOP (5)" in t["sql"] and "LIMIT" not in t["sql"]
    text = sqlport.translation_text("", t, "en")
    assert "SQL Server 2022" in text
