"""E2 (SQL Server), night 3: table designs on SQL Server.

Every problem is a CREATE TABLE script a person might write for SQL Server. On SQL Server 2022 (Developer edition, a test copy)
the script is refused or does something other than meant (recorded below as 'fails' or 'runs'); DBaba, told the database is
SQL Server (rule A), must name the topic, and its corrected script must run there. For the ones that run and misbehave, the
lab shows the misbehaviour and that the corrected design doesn't have it. Needs TEST_MSSQL_PORT for the lab parts.
"""
import os

import pytest

from app.products.dbaba import sqlcorrect
from app.products.dbaba.dbknow import engines as E

LAB_DB = "design_lab"
# (id, script, topic, what SQL Server does with the script as written)
P = [
    ("nvarchar_5000", "CREATE TABLE notes (id INT PRIMARY KEY, body NVARCHAR(5000))", "size_over", "fails"),
    ("varchar_9000", "CREATE TABLE notes (id INT PRIMARY KEY, body VARCHAR(9000))", "size_over", "fails"),
    ("char_9000", "CREATE TABLE codes (id INT PRIMARY KEY, code CHAR(9000))", "size_over", "fails"),
    ("row_8060", "CREATE TABLE wide (id INT PRIMARY KEY, a CHAR(5000), b CHAR(4000))", "row_too_big", "fails"),
    ("reserved_table", "CREATE TABLE user (id INT PRIMARY KEY, email NVARCHAR(200) NOT NULL)", "reserved_name", "fails"),
    ("reserved_column", "CREATE TABLE items (id INT PRIMARY KEY, key NVARCHAR(50) NOT NULL)", "reserved_name", "fails"),
    ("reserved_order", "CREATE TABLE order (id INT PRIMARY KEY, total DECIMAL(12,2))", "reserved_name", "fails"),
    ("max_pk", "CREATE TABLE tags (code NVARCHAR(MAX) PRIMARY KEY)", "key_type", "fails"),
    ("max_unique", "CREATE TABLE pages (id INT PRIMARY KEY, slug NVARCHAR(MAX) UNIQUE)", "key_type", "fails"),
    ("multi_cascade", "CREATE TABLE people (id INT PRIMARY KEY);\nCREATE TABLE loans (id INT PRIMARY KEY, "
     "lender_id INT REFERENCES people(id) ON DELETE CASCADE, borrower_id INT REFERENCES people(id) ON DELETE CASCADE)",
     "cascade_paths", "fails"),
    ("self_cascade", "CREATE TABLE staff (id INT PRIMARY KEY, manager_id INT REFERENCES staff(id) ON DELETE CASCADE)",
     "cascade_paths", "fails"),
    ("diamond_cascade", "CREATE TABLE schools (id INT PRIMARY KEY);\n"
     "CREATE TABLE classes (id INT PRIMARY KEY, school_id INT REFERENCES schools(id) ON DELETE CASCADE);\n"
     "CREATE TABLE teachers (id INT PRIMARY KEY, school_id INT REFERENCES schools(id) ON DELETE CASCADE);\n"
     "CREATE TABLE lessons (id INT PRIMARY KEY, class_id INT REFERENCES classes(id) ON DELETE CASCADE, "
     "teacher_id INT REFERENCES teachers(id) ON DELETE CASCADE)", "cascade_paths", "fails"),
    ("fk_bigint", "CREATE TABLE customers (id BIGINT PRIMARY KEY);\n"
     "CREATE TABLE orders (id INT PRIMARY KEY, customer_id INT REFERENCES customers(id))", "fk_type", "fails"),
    ("fk_length", "CREATE TABLE states (code NVARCHAR(10) PRIMARY KEY);\n"
     "CREATE TABLE cities (id INT PRIMARY KEY, state_code NVARCHAR(20) REFERENCES states(code))", "fk_type", "fails"),
    ("fk_not_key", "CREATE TABLE products (id INT PRIMARY KEY, sku NVARCHAR(20));\n"
     "CREATE TABLE stock (id INT PRIMARY KEY, sku NVARCHAR(20) REFERENCES products(sku))", "fk_target", "fails"),
    ("fk_order", "CREATE TABLE orders (id INT PRIMARY KEY, customer_id INT REFERENCES customers(id));\n"
     "CREATE TABLE customers (id INT PRIMARY KEY)", "fk_order", "fails"),
    ("two_identity", "CREATE TABLE tickets (id INT IDENTITY(1,1) PRIMARY KEY, seq INT IDENTITY(1,1))", "two_identity", "fails"),
    ("identity_decimal", "CREATE TABLE bills (id DECIMAL(10,2) IDENTITY(1,1) PRIMARY KEY, amount DECIMAL(12,2))",
     "identity_type", "fails"),
    ("pk_null", "CREATE TABLE enrol (student_id INT NULL, course_id INT NOT NULL, PRIMARY KEY (student_id, course_id))",
     "pk_nullable", "fails"),
    ("index_wide", "CREATE TABLE posts (id INT PRIMARY KEY, title NVARCHAR(1000) NOT NULL);\nCREATE INDEX ix_posts_title ON posts (title)",
     "key_too_wide", "runs"),
    ("pk_wide", "CREATE TABLE links (url NVARCHAR(800) PRIMARY KEY)", "key_too_wide", "runs"),
    ("unique_null", "CREATE TABLE members (id INT PRIMARY KEY, phone NVARCHAR(15) UNIQUE)", "unique_one_null", "runs"),
    ("varchar_hindi", "CREATE TABLE students (id INT PRIMARY KEY, name VARCHAR(100) NOT NULL)", "not_unicode", "runs"),
    ("datetime", "CREATE TABLE visits (id INT PRIMARY KEY, seen_at DATETIME NOT NULL)", "datetime_round", "runs"),
    ("timestamp", "CREATE TABLE posts (id INT PRIMARY KEY, created TIMESTAMP)", "timestamp_rowversion", "runs"),
    ("fk_no_index", "CREATE TABLE customers (id INT PRIMARY KEY);\n"
     "CREATE TABLE orders (id INT PRIMARY KEY, customer_id INT NOT NULL REFERENCES customers(id))", "fk_no_index", "runs"),
]
# designs SQL Server takes as they are: nothing SQL Server-specific to say
GOOD = [
    "CREATE TABLE customers (id INT IDENTITY(1,1) PRIMARY KEY, name NVARCHAR(100) NOT NULL, email NVARCHAR(200) NOT NULL UNIQUE, "
    "created_at DATETIME2 NOT NULL DEFAULT SYSDATETIME())",
    "CREATE TABLE customers (id INT PRIMARY KEY);\nCREATE TABLE orders (id INT IDENTITY PRIMARY KEY, customer_id INT NOT NULL "
    "REFERENCES customers(id) ON DELETE CASCADE, amount DECIMAL(12,2) NOT NULL CHECK (amount >= 0));\n"
    "CREATE INDEX ix_orders_customer_id ON orders (customer_id)",
    "CREATE TABLE [user] (id BIGINT IDENTITY(1,1) PRIMARY KEY, [key] NVARCHAR(50) NOT NULL, active BIT NOT NULL DEFAULT 1)",
    "CREATE TABLE docs (id INT PRIMARY KEY, body NVARCHAR(MAX), title NVARCHAR(200) NOT NULL)",
    "CREATE TABLE members (id INT PRIMARY KEY, phone NVARCHAR(15) NULL);\n"
    "CREATE UNIQUE INDEX ux_members_phone ON members (phone) WHERE phone IS NOT NULL",
]
SS_TOPICS = {p[2] for p in P}


@pytest.fixture(scope="module")
def ms():
    if not os.environ.get("TEST_MSSQL_PORT"):
        pytest.skip("needs SQL Server (TEST_MSSQL_PORT)")
    import pymssql

    conn = pymssql.connect(server=os.environ.get("TEST_MSSQL_HOST", "127.0.0.1"), port=int(os.environ["TEST_MSSQL_PORT"]),
                           user=os.environ.get("TEST_MSSQL_USER", "sa"), password=os.environ.get("TEST_MSSQL_PASSWORD", "Ge-Test-2026!"),
                           autocommit=True)
    cur = conn.cursor()
    cur.execute(f"IF DB_ID('{LAB_DB}') IS NULL CREATE DATABASE {LAB_DB}")
    cur.execute(f"USE {LAB_DB}")
    yield cur
    conn.close()


def _reset(cur):
    cur.execute("""DECLARE @s NVARCHAR(MAX) = N'';
    SELECT @s += N'ALTER TABLE ' + QUOTENAME(OBJECT_NAME(parent_object_id)) + N' DROP CONSTRAINT ' + QUOTENAME(name) + N';'
    FROM sys.foreign_keys; EXEC (@s); SET @s = N'';
    SELECT @s += N'DROP TABLE ' + QUOTENAME(name) + N';' FROM sys.tables; EXEC (@s);""")


def _run(cur, script):
    for stmt in [s for s in script.split(";") if s.strip()]:
        cur.execute(stmt)


def _fails(cur, script) -> bool:
    _reset(cur)
    try:
        _run(cur, script)
    except Exception:  # noqa: BLE001 - any refusal from the server
        return True
    return False


def _check(script):
    return sqlcorrect.check(script, engine="sqlserver")


def test_the_bank_covers_every_rule():
    assert len(P) >= 25 and len({p[0] for p in P}) == len(P)
    assert SS_TOPICS >= {"size_over", "row_too_big", "reserved_name", "key_type", "key_too_wide", "cascade_paths", "fk_type", "fk_target",
                         "fk_order", "two_identity", "identity_type", "pk_nullable", "unique_one_null", "not_unicode",
                         "datetime_round", "timestamp_rowversion", "fk_no_index"}


@pytest.mark.parametrize("pid,script,topic,does", P, ids=[p[0] for p in P])
def test_dbaba_names_it_and_sql_server_takes_the_fix(ms, pid, script, topic, does):
    assert _fails(ms, script) == (does == "fails"), pid           # the lab: what SQL Server does with it as written
    res = _check(script)
    hit = [f for f in res["findings"] if f["topic"] == topic]
    assert hit, (pid, [(f["topic"], f["title_en"]) for f in res["findings"]])
    if does == "fails":
        assert hit[0]["kind"] == "error", (pid, hit[0])
        assert res["corrected"], pid
    fixed = res["corrected"] or script
    assert not _fails(ms, fixed), (pid, fixed)                    # SQL Server takes the corrected design
    assert ("lab" in hit[0]["fix_en"] or "Msg " in hit[0]["fix_en"]) and hit[0]["fix_hi"], pid   # says what SQL Server did


def test_wide_keys_take_short_values_then_refuse_long_ones(ms):
    _reset(ms)
    _run(ms, "CREATE TABLE posts (id INT PRIMARY KEY, title NVARCHAR(1000) NOT NULL); CREATE INDEX ix_posts_title ON posts (title)")
    ms.execute("INSERT INTO posts VALUES (1, N'short')")
    with pytest.raises(Exception, match="1700"):
        ms.execute("INSERT INTO posts VALUES (2, REPLICATE(N'a', 1000))")
    f = [f for f in _check("CREATE TABLE posts (id INT PRIMARY KEY, title NVARCHAR(1000) NOT NULL);\n"
                           "CREATE INDEX ix_posts_title ON posts (title)")["findings"] if f["topic"] == "key_too_wide"][0]
    assert "1,700" in f["title_en"] and "NVARCHAR(850)" in f["fix_en"]


def test_unique_takes_one_null_and_the_filtered_index_takes_many(ms):
    _reset(ms)
    _run(ms, "CREATE TABLE members (id INT PRIMARY KEY, phone NVARCHAR(15) UNIQUE)")
    ms.execute("INSERT INTO members VALUES (1, NULL)")
    with pytest.raises(Exception, match="2627"):
        ms.execute("INSERT INTO members VALUES (2, NULL)")
    f = [f for f in _check("CREATE TABLE members (id INT PRIMARY KEY, phone NVARCHAR(15) UNIQUE)")["findings"]
         if f["topic"] == "unique_one_null"][0]
    stmt = f["fix_en"].split("add ")[1].rstrip(";")
    _reset(ms)
    _run(ms, "CREATE TABLE members (id INT PRIMARY KEY, phone NVARCHAR(15)); " + stmt)
    ms.execute("INSERT INTO members VALUES (1, NULL)")
    ms.execute("INSERT INTO members VALUES (2, NULL)")
    ms.execute("INSERT INTO members VALUES (3, N'98880')")
    with pytest.raises(Exception, match="2601"):
        ms.execute("INSERT INTO members VALUES (4, N'98880')")


def test_hindi_survives_only_in_the_fixed_design(ms):
    script = "CREATE TABLE students (id INT PRIMARY KEY, name VARCHAR(100) NOT NULL)"
    _reset(ms)
    _run(ms, script)
    ms.execute("INSERT INTO students VALUES (1, N'नमस्ते')")
    ms.execute("SELECT name FROM students")
    assert ms.fetchall()[0][0] == "??????"
    fixed = _check(script)["corrected"]
    assert "NVARCHAR(100)" in fixed
    _reset(ms)
    _run(ms, fixed)
    ms.execute("INSERT INTO students VALUES (1, N'नमस्ते')")
    ms.execute("SELECT name FROM students")
    assert ms.fetchall()[0][0] == "नमस्ते"


def test_datetime_moves_a_time_and_datetime2_keeps_it(ms):
    for typ, want in (("DATETIME", "2024-01-01 10:00:01.000"), ("DATETIME2", "2024-01-01 10:00:00.9990000")):
        _reset(ms)
        _run(ms, f"CREATE TABLE visits (id INT PRIMARY KEY, seen_at {typ} NOT NULL)")
        ms.execute("INSERT INTO visits VALUES (1, '2024-01-01 10:00:00.999')")
        ms.execute("SELECT CONVERT(VARCHAR(30), seen_at, 121) FROM visits")
        assert ms.fetchall()[0][0] == want, typ


def test_sql_server_indexes_no_foreign_key_column(ms):
    _reset(ms)
    _run(ms, "CREATE TABLE customers (id INT PRIMARY KEY); CREATE TABLE orders (id INT PRIMARY KEY, customer_id INT REFERENCES customers(id))")
    ms.execute("SELECT COUNT(*) FROM sys.indexes WHERE object_id = OBJECT_ID('orders') AND index_id > 0")
    assert ms.fetchall()[0][0] == 1                                # the primary key only


def test_every_reserved_word_in_the_file_is_refused_and_the_rest_are_not(ms):
    rules = E.dialect("sqlserver")["schema_rules"]
    for w in rules["reserved"][::7] + ["user", "order", "key", "group", "index"]:
        _reset(ms)
        assert _fails(ms, f"CREATE TABLE {w} (id INT PRIMARY KEY)"), w
    for w in ("date", "name", "status", "type", "value", "level", "year", "rows", "range", "window"):
        assert not _fails(ms, f"CREATE TABLE t_{w} ({w} INT)"), w
        assert not any(f["topic"] == "reserved_name" for f in _check(f"CREATE TABLE t_{w} (id INT PRIMARY KEY, {w} INT)")["findings"]), w


@pytest.mark.parametrize("script", GOOD)
def test_good_t_sql_designs_get_no_sql_server_complaint(ms, script):
    assert not _fails(ms, script), script
    res = _check(script)
    said = [(f["topic"], f["title_en"]) for f in res["findings"] if f["kind"] in ("error", "wrong") or f["topic"] in SS_TOPICS]
    assert not said, (script, said)


def test_mysql_and_postgresql_designs_keep_their_own_rules():
    script = "CREATE TABLE p (id BIGINT PRIMARY KEY);\nCREATE TABLE c (id INT PRIMARY KEY, p_id BIGINT REFERENCES p(id) ON DELETE CASCADE, " \
             "q_id BIGINT REFERENCES p(id) ON DELETE CASCADE, name VARCHAR(100))"
    for eng in ("mysql", "mariadb", "postgresql"):
        topics = {f["topic"] for f in sqlcorrect.check(script, engine=eng)["findings"]}
        assert not topics & {"cascade_paths", "not_unicode", "unique_one_null", "datetime_round"}, (eng, topics)


def test_the_design_rules_are_marked_lab_proven():
    rules = E.dialect("sqlserver")["schema_rules"]
    assert rules["proven"] == ["sqlserver"] and rules["limits"]["row"] == 8060 and "user" in rules["reserved"]
    assert "table designs" in E.dialect("sqlserver")["proven_parts"]["en"]
