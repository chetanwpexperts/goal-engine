"""The transactions lab (E1 night 4): a script run statement by statement the way a database's command line runs it
(autocommit on, an error reported and the next statement run, like `mysql --force` / psql / the sqlite3 shell), then what is
SAVED read from a second connection while the first is still open (an open transaction's changes aren't saved).

Every script works on scratch tables: lab_tx (id, v) with the row (1, 10), lab_log (id, note), empty, and lab_tx2 for the
DDL cases; all are dropped afterwards. A result is {"v": the saved v of row 1 (or None when the row is gone), "log": the
saved rows of lab_log, "errors": [each error's message, without the server's code prefix], "warnings": [PostgreSQL's
warnings], "open": the first connection is still in a transaction at the end}. A stored lab line is compared on the keys it
has.

Used by tests/practice/test_e1_sqlite4.py (each dialect file's txn_rules lab lines are run again) and to write those lines.
"""

import os
import re
import sqlite3
import tempfile

from app.products.dbaba.sqlroutine import split_script

SETUP = ["CREATE TABLE lab_tx (id INT PRIMARY KEY, v INT)", "INSERT INTO lab_tx VALUES (1, 10)",
         "CREATE TABLE lab_log (id INT PRIMARY KEY, note VARCHAR(40))"]


def _clean(msg: str) -> str:
    msg = str(msg).strip().splitlines()[0]
    msg = re.sub(r"^\(\d+, ['\"](.*)['\"]\)$", r"\1", msg)          # pymysql: (1305, 'SAVEPOINT x does not exist')
    return msg.strip()


def _saved(read) -> int | None:
    rows = read("SELECT v FROM lab_tx WHERE id = 1")
    return int(rows[0][0]) if rows else None


def _log(read) -> int:
    return int(read("SELECT COUNT(*) FROM lab_log")[0][0])


def run_sqlite(script: str) -> dict:
    d = tempfile.mkdtemp()
    p = os.path.join(d, "lab.db")
    a = sqlite3.connect(p, isolation_level=None, timeout=0)
    try:
        for s in SETUP:
            a.execute(s)
        errors = []
        for stmt in split_script(script):
            try:
                a.execute(stmt).fetchall()
            except sqlite3.Error as exc:
                errors.append(_clean(exc))
        is_open = a.in_transaction
        b = sqlite3.connect(p, isolation_level=None, timeout=0)
        try:
            v, log = _saved(lambda q: b.execute(q).fetchall()), _log(lambda q: b.execute(q).fetchall())
        except sqlite3.OperationalError:
            v, log = "locked", "locked"                             # rollback-journal mode: an open writer blocks this read
        b.close()
        return {"v": v, "errors": errors, "warnings": [], "open": is_open, "log": log}
    finally:
        a.close()
        for f in os.listdir(d):
            os.remove(os.path.join(d, f))
        os.rmdir(d)


def _engine(kind: str):
    from tests.fuzz.db import MYSQL, PG, Engine

    return Engine(MYSQL if kind == "mysql" else PG).open()


def run_server(kind: str, script: str) -> dict:
    """kind: 'mysql' (MariaDB here) or 'postgres'."""
    a, b = _engine(kind), _engine(kind)
    warnings = []
    if kind == "postgres":
        a.conn.add_notice_handler(lambda n: warnings.append(n.message_primary) if n.severity == "WARNING" else None)
    try:
        for t in ("lab_tx2", "lab_log", "lab_tx"):
            a.run(f"DROP TABLE IF EXISTS {t}")
        for s in SETUP:
            a.run(s)
        errors = []
        for stmt in split_script(script):
            try:
                a.run(stmt)
            except Exception as exc:  # noqa: BLE001 - the error is the lab's result
                errors.append(_clean(exc.diag.message_primary if hasattr(exc, "diag") and exc.diag.message_primary else
                                     (exc.args[1] if len(exc.args) > 1 else exc)))
        if kind == "mysql":
            is_open = bool(a.run("SELECT @@in_transaction")[0][0])
        else:
            from psycopg.pq import TransactionStatus

            is_open = a.conn.info.transaction_status != TransactionStatus.IDLE
        v = _saved(b.run)
        return {"v": v, "errors": errors, "warnings": list(warnings), "open": is_open, "log": _log(b.run)}
    finally:
        a.rollback()
        for t in ("lab_tx2", "lab_log", "lab_tx"):
            try:
                b.run(f"DROP TABLE IF EXISTS {t}")
            except Exception:  # noqa: BLE001
                pass
        a.conn.close()
        b.conn.close()


MSSQL_DB = "txn_lab"


def _mssql():
    import pymssql

    return pymssql.connect(server="127.0.0.1", port=int(os.environ.get("TEST_MSSQL_PORT", "0") or 0), user="sa",
                           password=os.environ.get("TEST_MSSQL_PASSWORD", "Ge-Test-2026!"), autocommit=True, login_timeout=5)


def run_mssql(script: str) -> dict:
    """SQL Server 2022 the way sqlcmd runs a script one statement at a time (autocommit, XACT_ABORT OFF, an error reported
    and the next statement run). What is SAVED is read under SNAPSHOT isolation, so the read sees the last committed row
    without waiting on the open transaction's locks."""
    a, b = _mssql(), _mssql()
    ca, cb = a.cursor(), b.cursor()
    try:
        ca.execute(f"IF DB_ID('{MSSQL_DB}') IS NULL CREATE DATABASE {MSSQL_DB}")
        ca.execute(f"ALTER DATABASE {MSSQL_DB} SET ALLOW_SNAPSHOT_ISOLATION ON")
        for c in (ca, cb):
            c.execute(f"USE {MSSQL_DB}")
        for t in ("lab_tx2", "lab_log", "lab_tx"):
            ca.execute(f"DROP TABLE IF EXISTS {t}")
        for s_ in SETUP:
            ca.execute(s_)
        errors = []
        for stmt in split_script(script):
            try:
                ca.execute(stmt)
                while ca.nextset():
                    pass
            except Exception as exc:  # noqa: BLE001 - the error is the lab's result
                msg = exc.args[1] if len(exc.args) > 1 else exc.args[0] if exc.args else exc
                if isinstance(msg, bytes):
                    msg = msg.decode("utf-8", "replace")
                msg = re.split(r"DB-Lib error message", str(msg))[0]
                errors.append(_clean(msg.replace("\n", " ")))
        ca.execute("SELECT @@TRANCOUNT")
        is_open = ca.fetchone()[0] > 0
        cb.execute("SET TRANSACTION ISOLATION LEVEL SNAPSHOT")

        def read(q):
            cb.execute(q)
            return cb.fetchall()

        try:
            v, log = _saved(read), _log(read)
        except Exception:  # noqa: BLE001 - a table changed by the open transaction can't be read in a snapshot
            v, log = "locked", "locked"
        cb.execute("IF @@TRANCOUNT > 0 COMMIT")
        return {"v": v, "errors": errors, "warnings": [], "open": is_open, "log": log}
    finally:
        try:
            ca.execute("IF @@TRANCOUNT > 0 ROLLBACK")
            for t in ("lab_tx2", "lab_log", "lab_tx"):
                ca.execute(f"DROP TABLE IF EXISTS {t}")
        except Exception:  # noqa: BLE001
            pass
        a.close()
        b.close()


def run(engine: str, script: str) -> dict:
    """engine: 'sqlite', 'mariadb', 'postgresql' or 'sqlserver'."""
    if engine == "sqlite":
        return run_sqlite(script)
    if engine == "sqlserver":
        return run_mssql(script)
    return run_server("mysql" if engine == "mariadb" else "postgres", script)
