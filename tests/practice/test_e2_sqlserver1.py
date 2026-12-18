"""E2 (SQL Server), night 1: DBaba reads SQL Server's own error messages.

Every statement below was run on SQL Server 2022 (Developer edition, a test copy in the lab). The message it gave is
wrapped the four ways people paste it (SSMS "Msg N, Level ..", the ODBC driver's "[Microsoft][ODBC Driver ..][SQL Server]",
PHP's PDO "SQLSTATE[..]" and Python's pymssql tuple) and must be read as SQL Server, with the right cause and a T-SQL fix.
With TEST_MSSQL_PORT set, the errors are made live on that server; without it, the recorded messages are used.
"""
import os
import pytest

from app.products.dbaba.dbknow import reasoning as R

PORT = os.environ.get("TEST_MSSQL_PORT")
PW = os.environ.get("TEST_MSSQL_PASSWORD", "Ge-Test-2026!")

SETUP = [
    "IF OBJECT_ID('e2_c') IS NOT NULL DROP TABLE e2_c", "IF OBJECT_ID('e2_v') IS NOT NULL DROP VIEW e2_v",
    "IF OBJECT_ID('e2_o') IS NOT NULL DROP TABLE e2_o", "IF OBJECT_ID('e2_p') IS NOT NULL DROP TABLE e2_p",
    "CREATE TABLE e2_p (id INT PRIMARY KEY, email VARCHAR(20) UNIQUE, n INT NOT NULL CHECK (n > 0))",
    "CREATE TABLE e2_c (id INT, p INT REFERENCES e2_p (id))",
    "CREATE TABLE e2_o (id INT IDENTITY PRIMARY KEY, customer_id INT, amount DECIMAL(8, 2), t TEXT)",
    "CREATE INDEX ix_e2_o_amount ON e2_o (amount)",
    "INSERT INTO e2_p VALUES (1, 'a@x', 1)", "INSERT INTO e2_c VALUES (1, 1)",
    "INSERT INTO e2_o (customer_id, amount) VALUES (1, 10), (1, 20), (2, 30)",
]

# (cause, statement, (code, the message SQL Server 2022 gave in the lab))
CASES = [
    ("unknown_column", "SELECT nope FROM e2_o", (207, "Invalid column name 'nope'.")),
    ("unknown_column", "SELECT amount AS a FROM e2_o WHERE a > 1", (207, "Invalid column name 'a'.")),
    ("unknown_column", "SELECT x.id FROM e2_o", (4104, 'The multi-part identifier "x.id" could not be bound.')),
    ("unknown_table", "SELECT * FROM nope", (208, "Invalid object name 'nope'.")),
    ("unknown_table", "DROP TABLE nope", (3701, "Cannot drop the table 'nope', because it does not exist or you do not have permission.")),
    ("table_exists", "CREATE TABLE e2_o (id INT)", (2714, "There is already an object named 'e2_o' in the database.")),
    ("not_null", "INSERT INTO e2_p (id, email) VALUES (2, 'b@x')",
     (515, "Cannot insert the value NULL into column 'n', table 'e2lab.dbo.e2_p'; column does not allow nulls. INSERT fails.")),
    ("duplicate_key", "INSERT INTO e2_p VALUES (1, 'c@x', 1)",
     (2627, "Violation of PRIMARY KEY constraint 'PK__e2_p__3213E83F'. Cannot insert duplicate key in object 'dbo.e2_p'. The duplicate key value is (1).")),
    ("duplicate_key", "INSERT INTO e2_p VALUES (3, 'a@x', 1)",
     (2627, "Violation of UNIQUE KEY constraint 'UQ__e2_p__AB6E6164'. Cannot insert duplicate key in object 'dbo.e2_p'. The duplicate key value is (a@x).")),
    ("value_too_long", "INSERT INTO e2_p VALUES (4, 'aaaaaaaaaaaaaaaaaaaaaaaaa', 1)",
     (2628, "String or binary data would be truncated in table 'e2lab.dbo.e2_p', column 'email'. Truncated value: 'aaaaaaaaaaaaaaaaaaaa'.")),
    ("check_violation", "INSERT INTO e2_p VALUES (5, 'e@x', -1)",
     (547, 'The INSERT statement conflicted with the CHECK constraint "CK__e2_p__n__4AB81AF0". The conflict occurred in database "e2lab", table "dbo.e2_p", column \'n\'.')),
    ("fk_missing_parent", "INSERT INTO e2_c VALUES (2, 9)",
     (547, 'The INSERT statement conflicted with the FOREIGN KEY constraint "FK__e2_c__p__4D94879B". The conflict occurred in database "e2lab", table "dbo.e2_p", column \'id\'.')),
    ("fk_has_children", "DELETE FROM e2_p WHERE id = 1",
     (547, 'The DELETE statement conflicted with the REFERENCE constraint "FK__e2_c__p__4D94879B". The conflict occurred in database "e2lab", table "dbo.e2_c", column \'p\'.')),
    ("bad_value_type", "SELECT CAST('abc' AS INT)", (245, "Conversion failed when converting the varchar value 'abc' to data type int.")),
    ("bad_value_type", "SELECT CAST('2024-02-30' AS DATE)", (241, "Conversion failed when converting date and/or time from character string.")),
    ("bad_value_type", "SELECT * FROM e2_o WHERE t = 'a'",
     (402, "The data types text and varchar are incompatible in the equal to operator.")),
    ("out_of_range", "SELECT CAST(300 AS TINYINT)", (220, "Arithmetic overflow error for data type tinyint, value = 300.")),
    ("out_of_range", "SELECT CAST(99999 AS DECIMAL(4,1))", (8115, "Arithmetic overflow error converting int to data type numeric.")),
    ("divide_by_zero", "SELECT 1/0", (8134, "Divide by zero error encountered.")),
    ("group_by_strict", "SELECT customer_id, amount FROM e2_o GROUP BY customer_id",
     (8120, "Column 'e2_o.amount' is invalid in the select list because it is not contained in either an aggregate function or the GROUP BY clause.")),
    ("ambiguous_column", "SELECT id FROM e2_o o JOIN e2_p p ON p.id = o.customer_id", (209, "Ambiguous column name 'id'.")),
    ("syntax_error", "SELECT * FORM e2_o", (102, "Incorrect syntax near 'FORM'.")),
    ("syntax_error", "SELECT * FROM e2_o LIMIT 5", (102, "Incorrect syntax near 'LIMIT'.")),
    ("subquery_many_rows", "SELECT (SELECT id FROM e2_o)",
     (512, "Subquery returned more than 1 value. This is not permitted when the subquery follows =, !=, <, <= , >, >= or when the subquery is used as an expression.")),
    ("subquery_many_columns", "SELECT * FROM e2_o WHERE id IN (SELECT id, amount FROM e2_o)",
     (116, "Only one expression can be specified in the select list when the subquery is not introduced with EXISTS.")),
    ("unknown_function", "SELECT NOW()", (195, "'NOW' is not a recognized built-in function name.")),
    ("order_by_in_subquery", "CREATE VIEW e2_v AS SELECT id FROM e2_o ORDER BY id",
     (1033, "The ORDER BY clause is invalid in views, inline functions, derived tables, subqueries, and common table expressions, unless TOP, OFFSET or FOR XML is also specified.")),
    ("aggregate_misuse", "SELECT id FROM e2_o WHERE SUM(amount) > 1",
     (147, "An aggregate may not appear in the WHERE clause unless it is in a subquery contained in a HAVING clause or a select list, and the column being aggregated is an outer reference.")),
    ("window_misplaced", "SELECT id FROM e2_o WHERE ROW_NUMBER() OVER (ORDER BY id) = 1",
     (4108, "Windowed functions can only appear in the SELECT or ORDER BY clauses.")),
    ("identity_value", "INSERT INTO e2_o (id, amount) VALUES (9, 1)",
     (544, "Cannot insert explicit value for identity column in table 'e2_o' when IDENTITY_INSERT is set to OFF.")),
    ("identity_value", "UPDATE e2_o SET id = 1", (8102, "Cannot update identity column 'id'.")),
    ("undeclared_variable", "SELECT @x", (137, 'Must declare the scalar variable "@x".')),
    ("union_column_count", "SELECT id FROM e2_o UNION SELECT id, amount FROM e2_o",
     (205, "All queries combined using a UNION, INTERSECT or EXCEPT operator must have an equal number of expressions in their target lists.")),
    ("order_by_needed", "SELECT TOP 1 WITH TIES id FROM e2_o",
     (1062, "The TOP N WITH TIES clause is not allowed without a corresponding ORDER BY clause.")),
    ("order_by_needed", "SELECT DISTINCT customer_id FROM e2_o ORDER BY amount",
     (145, "ORDER BY items must appear in the select list if SELECT DISTINCT is specified.")),
    ("unknown_collation", "SELECT 'a' COLLATE nope", (448, "Invalid collation 'nope'.")),
    ("value_count_mismatch", "INSERT INTO e2_p VALUES (6, 'f@x')",
     (213, "Column name or number of supplied values does not match table definition.")),
    ("value_count_mismatch", "INSERT INTO e2_p (id, email, n) VALUES (6, 'f@x')",
     (109, "There are more columns in the INSERT statement than values specified in the VALUES clause. The number of values in the VALUES clause must match the number of columns specified in the INSERT statement.")),
    ("recursion_limit", "WITH r AS (SELECT 1 AS n UNION ALL SELECT n + 1 FROM r) SELECT n FROM r",
     (530, "The statement terminated. The maximum recursion 100 has been exhausted before statement completion.")),
    ("txn_not_active", "ROLLBACK", (3903, "The ROLLBACK TRANSACTION request has no corresponding BEGIN TRANSACTION.")),
    ("txn_not_active", "COMMIT", (3902, "The COMMIT TRANSACTION request has no corresponding BEGIN TRANSACTION.")),
    ("savepoint_missing", "BEGIN TRAN; ROLLBACK TRAN nosp",
     (6401, "Cannot roll back nosp. No transaction or savepoint of that name was found.")),
    ("unknown_database", "USE nodb", (911, "Database 'nodb' does not exist. Make sure that the name is entered correctly.")),
    ("add_column_needs_default", "ALTER TABLE e2_p ADD m INT NOT NULL",
     (4901, "ALTER TABLE only allows columns to be added that can contain nulls, or have a DEFAULT definition specified, or the column being added is an identity or timestamp column, or alternatively if none of the previous conditions are satisfied the table must be empty to allow addition of this column. Column 'm' cannot be added to non-empty table 'e2_p' because it does not satisfy these conditions.")),
    ("column_in_use", "ALTER TABLE e2_o DROP COLUMN amount",
     (5074, "The index 'ix_e2_o_amount' is dependent on column 'amount'.")),
]


def wraps(code, msg):
    return [f"Msg {code}, Level 16, State 1, Line 1\n{msg}",
            f"pyodbc.ProgrammingError: ('42000', \"[42000] [Microsoft][ODBC Driver 18 for SQL Server][SQL Server]{msg} ({code}) (SQLExecDirectW)\")",
            f"SQLSTATE[42000]: [Microsoft][ODBC Driver 17 for SQL Server][SQL Server]{msg} (SQL: select 1)",
            f"pymssql._pymssql.OperationalError: ({code}, b\"{msg}DB-Lib error message 20018, severity 16:\\nGeneral SQL Server error: Check messages from the SQL Server\\n\")"]


def read_right(cause, code, msg):
    for text in wraps(code, msg):
        r = R.diagnose(text)
        top = max(r["found"], key=lambda x: x["score"])["cause"] if r["found"] else None
        assert r["engine"] == "sqlserver" and top == cause, (cause, text[:120], r["engine"], top)
        assert "Fix (SQL Server)" in R.report(r, False), (cause, code)


@pytest.mark.parametrize("cause,sql,rec", CASES, ids=[f"{c[2][0]}-{c[0]}" for c in CASES])
def test_recorded_sql_server_messages_are_read_right(cause, sql, rec):
    read_right(cause, *rec)


@pytest.fixture(scope="module")
def lab():
    if not PORT:
        pytest.skip("no SQL Server in this run (set TEST_MSSQL_PORT)")
    import pymssql
    m = pymssql.connect(server="127.0.0.1", port=int(PORT), user="sa", password=PW, database="master", autocommit=True, login_timeout=5)
    m.cursor().execute("IF DB_ID('e2lab') IS NULL CREATE DATABASE e2lab")
    return lambda: pymssql.connect(server="127.0.0.1", port=int(PORT), user="sa", password=PW, database="e2lab", autocommit=True)


def made_live(conn, sql):
    cur = conn.cursor()
    for s in SETUP:
        cur.execute(s)
    try:
        cur.execute(sql)
        cur.fetchall() if cur.description else None
        while cur.nextset():
            pass
    except Exception as e:
        a = e.args
        return a[0], (a[1].decode() if isinstance(a[1], bytes) else str(a[1])).split("DB-Lib")[0].strip()
    return None, "ran without an error"


@pytest.mark.parametrize("cause,sql,rec", CASES, ids=[f"{c[2][0]}-{c[0]}" for c in CASES])
def test_live_sql_server_errors_are_read_right(lab, cause, sql, rec):
    conn = lab()
    try:
        code, msg = made_live(conn, sql)
    finally:
        conn.close()
    assert code == rec[0], (sql, code, msg)
    read_right(cause, code, msg)


def test_connection_errors(lab):
    import pymssql
    for kw, cause in [(dict(port=int(PORT), password="wrong"), "access_denied"), (dict(port=1, password=PW), "server_unreachable")]:
        try:
            pymssql.connect(server="127.0.0.1", user="sa", database="e2lab", login_timeout=3, **kw).close()
            raise AssertionError("connected")
        except pymssql.Error as e:
            text = f"pymssql.exceptions.OperationalError: {e.args}"
        r = R.diagnose(text)
        assert r["engine"] == "sqlserver" and max(r["found"], key=lambda x: x["score"])["cause"] == cause, (text[:160], r["found"][:2])


def test_other_engines_are_still_read_as_themselves():
    for text, eng in [("ERROR 1062 (23000): Duplicate entry '1' for key 'orders.PRIMARY'", "mysql"),
                      ('ERROR:  column "emial" does not exist', "postgresql"),
                      ("sqlite3.OperationalError: no such column: emial", "sqlite")]:
        assert R.diagnose(text)["engine"] == eng, text
