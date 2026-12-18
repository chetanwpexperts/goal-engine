"""The SQL Server lab: each note DBaba keeps for SQL Server (concepts.json, engines.sqlserver) is checked here on a real
SQL Server 2022 (Developer edition, run only in the test sandbox), on the practice schema (tests/practice/schema.py).

A probe is a T-SQL script (GO splits batches) and what SQL Server must answer: the rows it returns, an error number
("E8120"), or ("has", "text") for words its output must contain (a plan). `then` runs after it (also after an error) with
its own expectation, to show what a failed statement left behind; ("lacks", "text") says a word must not appear (a Sort
step a plan should skip). Scratch objects are named ss_... and dropped after. LOCKS checks the notes on locking with two
sessions at once.

Run: TEST_MSSQL_PORT=1433 python -m tests.practice.concepts.sqlserver_lab
"""

import re
import sys

from tests.practice import schema as S
from tests.practice.concepts import lab as L

from tests.practice.concepts.sqlserver_probes import PROBES  # noqa: E402


def _code(exc) -> str:
    m = re.match(r"\(?(\d+)", str(exc.args[0]) if exc.args else "")
    return f"E{m.group(1)}" if m else f"E? {exc}"


def _clean(eng) -> None:
    try:
        eng.run("IF @@TRANCOUNT > 0 ROLLBACK")
    except Exception:  # noqa: BLE001
        pass
    for _ in range(3):
        rows = eng.run("SELECT name, type FROM sys.objects WHERE name LIKE 'ss[_]%' AND type IN ('U', 'V', 'P', 'FN', 'TR', 'IF', 'TF', 'SO')")
        for name, kind in rows:
            what = {"U": "TABLE", "V": "VIEW", "P": "PROCEDURE", "TR": "TRIGGER", "SO": "SEQUENCE"}.get(kind.strip(), "FUNCTION")
            try:
                eng.run(f"DROP {what} IF EXISTS {name}")
            except Exception:  # noqa: BLE001
                pass
    for kind in ("SCHEME", "FUNCTION"):
        for (name,) in eng.run(f"SELECT name FROM sys.partition_{kind.lower()}s WHERE name LIKE 'ss[_]%'"):
            eng.run(f"DROP PARTITION {kind} {name}")


def _outcome(eng, sql):
    try:
        cols, rows = L._exec_tsql(eng, sql)
        return rows if cols else []
    except Exception as exc:  # noqa: BLE001
        return _code(exc)


def _ok(got, want) -> bool:
    if isinstance(want, tuple) and want[0] in ("has", "lacks"):
        found = isinstance(got, list) and want[1].lower() in " ".join(str(v) for r in got for v in r).lower()
        return isinstance(got, list) and found == (want[0] == "has")
    return got == want


def run(eng, probes=None) -> list[str]:
    bad = []
    for p in probes or PROBES:
        S.build(eng)
        _clean(eng)
        got = _outcome(eng, p["sql"])
        if not _ok(got, p["want"]):
            bad.append(f"{p['concepts']}: {p['sql'][:90]!r} gave {got}, expected {p['want']}")
        elif p["then"]:
            got2 = _outcome(eng, p["then"])
            if not _ok(got2, p["then_want"]):
                bad.append(f"{p['concepts']} then {p['then'][:60]!r} gave {got2}, expected {p['then_want']}")
        _clean(eng)
    return bad


def _session():
    from tests.fuzz.db import MSSQL, Engine

    eng = Engine(MSSQL).open()
    eng.run("USE practice_lab")
    return eng


def _try(eng, sql):
    try:
        return eng.run(sql)
    except Exception as exc:  # noqa: BLE001
        return _code(exc)


def lock_tags() -> set[str]:
    """Concept ids that run_locks checks (the first argument of each want)."""
    import inspect
    import re

    return {t for m in re.findall(r'want\("([^"]+)"', inspect.getsource(run_locks)) for t in m.split()}


def run_locks(eng) -> list[str]:
    """Two sessions: a holds locks, b runs into them with a 1 second LOCK_TIMEOUT (error 1222 = blocked)."""
    import threading

    bad = []

    def want(concepts, got, expected):
        if got != expected:
            bad.append(f"{concepts}: gave {got}, expected {expected}")

    S.build(eng)
    a, b = _session(), _session()
    try:
        b.run("SET LOCK_TIMEOUT 1000")
        a.run("BEGIN TRANSACTION")
        a.run("SELECT id FROM orders WITH (UPDLOCK, ROWLOCK) WHERE id = 1")
        want("select_for_update shared_exclusive_lock lock_wait_timeout sqlite_database_locked sqlite_busy_timeout sqlite_lost_update sqlite_begin_immediate", _try(b, "UPDATE orders SET status = 'x' WHERE id = 1"), "E1222")
        want("row_vs_table_lock sqlite_one_writer", _try(b, "UPDATE orders SET status = status WHERE id = 2"), 1)
        want("shared_exclusive_lock", _try(b, "SELECT status FROM orders WHERE id = 1"), [("paid",)])
        want("skip_locked_nowait sqlite_job_queue", _try(b, "SELECT COUNT(*) FROM orders WITH (UPDLOCK, READPAST)"), [(7,)])
        want("skip_locked_nowait", _try(b, "SELECT id FROM orders WITH (UPDLOCK, NOWAIT) WHERE id = 1"), "E1222")
        a.run("UPDATE orders SET status = 'x' WHERE id = 1")
        want("mvcc lock_on_plain_select", _try(b, "SELECT status FROM orders WHERE id = 1"), "E1222")
        want("mvcc isolation_levels", _try(b, "SELECT status FROM orders WITH (NOLOCK) WHERE id = 1"), [("x",)])
        spid = a.run("SELECT @@SPID")[0][0]
        held = b.run(f"SELECT COUNT(*) FROM sys.dm_tran_locks WHERE request_session_id = {spid} AND request_mode = 'X'")[0][0]
        want("find_blocking_queries", held >= 1, True)
        a.run("ROLLBACK")

        a.run("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
        a.run("BEGIN TRANSACTION")
        a.run("SELECT COUNT(*) FROM orders WHERE id BETWEEN 10 AND 20")
        want("gap_lock isolation_levels", _try(b, "INSERT INTO orders (id, customer_id) VALUES (15, 1)"), "E1222")
        a.run("ROLLBACK")
        a.run("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
        a.run("BEGIN TRANSACTION")
        a.run("SELECT COUNT(*) FROM orders WHERE id BETWEEN 10 AND 20")
        want("gap_lock", _try(b, "INSERT INTO orders (id, customer_id) VALUES (15, 1)"), 1)
        a.run("ROLLBACK")
        b.run("DELETE FROM orders WHERE id = 15")

        b.run("SET LOCK_TIMEOUT 20000")
        a.run("BEGIN TRANSACTION")
        b.run("BEGIN TRANSACTION")
        a.run("UPDATE orders SET status = 'a' WHERE id = 1")
        b.run("UPDATE orders SET status = 'b' WHERE id = 2")
        out = {}
        t = threading.Thread(target=lambda: out.setdefault("a", _try(a, "UPDATE orders SET status = 'a' WHERE id = 2")))
        t.start()
        out["b"] = _try(b, "UPDATE orders SET status = 'b' WHERE id = 1")
        t.join(30)
        want("deadlock", sorted(str(v) for v in out.values()), ["1", "E1205"])
        a.rollback()
        b.rollback()

        b.run("SET LOCK_TIMEOUT 1000")
        a.run("BEGIN TRANSACTION")
        a.run("SELECT id FROM orders WITH (TABLOCKX) WHERE id = 1")
        want("sqlite_exclusive row_vs_table_lock", _try(b, "SELECT status FROM orders WHERE id = 5"), "E1222")
        a.run("ROLLBACK")
        a.run("CREATE TABLE ss_lk (id INT)")
        a.run("BEGIN TRANSACTION")
        a.run("INSERT INTO ss_lk VALUES (1)")
        want("sqlite_table_locked", _try(b, "ALTER TABLE ss_lk ADD z INT"), "E1222")
        a.run("ROLLBACK")
        a.run("DROP TABLE ss_lk")

        a.run("ALTER DATABASE practice_lab SET ALLOW_SNAPSHOT_ISOLATION ON")
        a.run("SET TRANSACTION ISOLATION LEVEL SNAPSHOT")
        a.run("BEGIN TRANSACTION")
        a.run("SELECT status FROM orders WHERE id = 1")
        b.run("BEGIN TRANSACTION")
        b.run("UPDATE orders SET status = 'z' WHERE id = 1")
        want("mvcc lock_on_plain_select", _try(a, "SELECT status FROM orders WHERE id = 1"), [("paid",)])
        b.run("COMMIT")
        want("sqlite_busy_snapshot serialization_failure", _try(a, "UPDATE orders SET status = 'a' WHERE id = 1"), "E3960")
        a.rollback()
        a.run("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
        a.run("ALTER DATABASE practice_lab SET ALLOW_SNAPSHOT_ISOLATION OFF")

        import pymssql                                 # a driver connection does not commit by itself
        from tests.fuzz.db import MSSQL
        a.run("CREATE TABLE ss_pc (id INT)")
        c = pymssql.connect(server=MSSQL["host"], port=MSSQL["port"], user=MSSQL["user"], password=MSSQL["password"], database="practice_lab")
        c.cursor().execute("INSERT INTO ss_pc VALUES (1)")
        c.close()
        want("sqlite_python_commit", _try(a, "SELECT COUNT(*) FROM ss_pc"), [(0,)])
        a.run("DROP TABLE ss_pc")
    finally:
        for e in (a, b):
            e.rollback()
            e.conn.close()
    return bad


def engine():
    from tests.fuzz.db import MSSQL, Engine

    if not MSSQL["port"]:
        return None
    eng = Engine(MSSQL).open()
    S.build(eng)
    return eng


if __name__ == "__main__":
    e = engine()
    if e is None:
        sys.exit("set TEST_MSSQL_PORT")
    problems = run(e) + run_locks(e)
    print("\n".join(problems))
    print(f"{len(problems)} problems of {len(PROBES)} probes and the lock checks")
