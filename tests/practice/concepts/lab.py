"""The lab for the concepts pack: every example query in app/products/dbaba/dbknow/core/concepts.json is run on MariaDB/MySQL and on
PostgreSQL against the practice schema (tests/practice/schema.py); a SQLite example (E1) runs on SQLite (Python's sqlite3). The result kept with the example is what both engines
returned; an example whose engines disagree (when it is meant to be the same) is a failure.

Read-only examples run on the temporary practice tables. Examples that change data run, then the tables are rebuilt.
Examples that define things (CREATE TABLE / INDEX / VIEW) run on real scratch tables named lab_<table>, dropped afterwards
(MySQL can't build a view on a temporary table).

SQL Server (TEST_MSSQL_PORT set): every example runs there too, in its own T-SQL version (sql.sqlserver) where it has one,
split into batches at GO lines the way sqlcmd does; check_sqlserver() compares with the stored result.

Run: python -m tests.practice.concepts.lab          (check)
     python -m tests.practice.concepts.lab --write  (store the results in the pack)
"""

import json
import re
import sys

from app.products.dbaba.dbknow import concepts as K
from tests.practice import schema as S

DDL = re.compile(r"^\s*create\b", re.I)
ROUTINE = re.compile(r"\bcreate\s+(?:or\s+replace\s+)?(procedure|function|trigger)\s+(\w+)", re.I)


def _family(kind: str) -> str:
    return "mysql" if kind == "mysql" else "postgresql"


def _sql(ex: dict, kind: str, key: str = "sql") -> str | None:
    d = ex.get(key) or {}
    if kind == "sqlserver":                               # SQL Server: its own T-SQL version, else the shared one
        return d.get("sqlserver") or d.get("all")
    return d.get("all") or d.get(_family(kind))


GO = re.compile(r"^[ \t]*go[ \t]*$", re.I | re.M)
INTO = re.compile(r"\bselect\b[^;]*?\binto\s+(\w+)\s+from\b", re.I)
PARTS = re.compile(r"\bcreate\s+partition\s+(function|scheme)\s+(\w+)", re.I)


def _exec_tsql(eng, sql: str):
    """SQL Server runs a script the way sqlcmd and SSMS do: GO lines split it into batches, each batch is sent whole (its
    variables, a MERGE's closing ';' and a procedure body stay together). The last rows read are the result."""
    out = (None, 0)
    for batch in GO.split(sql):
        if not batch.strip():
            continue
        cur = eng.conn.cursor()
        try:
            cur.execute(batch)
            while True:
                if cur.description:
                    out = ([d[0] for d in cur.description], [[S.norm(v) for v in r] for r in cur.fetchall()])
                elif out[0] is None and cur.rowcount >= 0:
                    out = (None, cur.rowcount)
                if not cur.nextset():
                    break
        finally:
            cur.close()
    return out


def _exec(eng, sql: str):
    """(columns, rows) for a query, or (None, rowcount) for a change; several statements are run in order, the way the
    database's client runs a script (DELIMITER and $$ bodies understood). The last rows read are the result (a COMMIT after
    the SELECT doesn't hide them)."""
    from app.products.dbaba.sqlroutine import split_script

    if eng.kind == "sqlserver":
        return _exec_tsql(eng, sql)
    out = (None, 0)
    for stmt in split_script(sql):
        cur = eng.conn.cursor()
        try:
            cur.execute(stmt)
            if cur.description:
                out = ([d[0] for d in cur.description], [[S.norm(v) for v in r] for r in cur.fetchall()])
            elif out[0] is None:
                out = (None, cur.rowcount)
        finally:
            cur.close()
    return out


def _ddl(eng, sql: str, fill: bool = False):
    """Run a CREATE example on real lab_ tables (with the practice rows when fill: a procedure or trigger works on them);
    drop everything afterwards, routines included. The result is the rows the example reads last, else 'ok'."""
    names = list(S.TABLES) + ["demo_parent"]
    made, routines = [], [(k.lower(), n) for k, n in ROUTINE.findall(sql)]
    try:
        for n in S.ORDER:
            cols, rows = S.TABLES[n]
            eng.run(f"DROP TABLE IF EXISTS lab_{n}" + (" CASCADE" if eng.kind == "postgres" else ""))
            eng.run(f"CREATE TABLE lab_{n} ({', '.join(cols)}, PRIMARY KEY (id))")
            made.append(f"lab_{n}")
            if fill:
                eng.run(f"INSERT INTO lab_{n} VALUES ({', '.join(['%s'] * len(cols))})", many=rows)
        eng.run("DROP TABLE IF EXISTS lab_demo_child")
        eng.run("DROP TABLE IF EXISTS lab_demo_pk")
        eng.run("DROP TABLE IF EXISTS lab_demo_parent")
        eng.run("CREATE TABLE lab_demo_parent (id INT PRIMARY KEY)")
        made.append("lab_demo_parent")
        text = sql
        for n in names + ["demo_child", "demo_pk", "paid_orders"]:
            text = re.sub(rf"\b{n}\b", f"lab_{n}", text)
        text = re.sub(r"\bix_orders_customer\b", "ix_lab_orders_customer", text)
        for obj in re.findall(r"\bcreate\s+(?:table|view)\s+(\w+)", text, re.I) + INTO.findall(text):
            made.append(obj)
        res = _exec(eng, text)
        return res if res[0] else (None, "ok")
    finally:
        for kind, name in routines:
            if kind == "trigger" and eng.kind == "postgres":
                continue                                   # goes with its table
            try:
                eng.run(f"DROP {kind.upper()} IF EXISTS {name}" + (" CASCADE" if eng.kind == "postgres" else ""))
            except Exception:  # noqa: BLE001
                eng.rollback()
        for obj in reversed(made):
            for what in ("VIEW", "TABLE"):
                try:
                    eng.run(f"DROP {what} IF EXISTS {obj}" + (" CASCADE" if eng.kind == "postgres" else ""))
                except Exception:  # noqa: BLE001
                    eng.rollback()
        for kind, name in sorted(PARTS.findall(sql), key=lambda kn: kn[0].lower() != "scheme"):   # SQL Server: scheme first
            try:
                eng.run(f"DROP PARTITION {kind.upper()} {name}")
            except Exception:  # noqa: BLE001
                eng.rollback()


def run_example(eng, ex: dict) -> dict:
    out = {}
    sql = _sql(ex, eng.kind)
    if sql is None:
        return {"skipped": True}
    if ROUTINE.search(sql):                                 # a procedure / function / trigger: on filled real lab_ tables
        out["result"] = _ddl(eng, sql, fill=True)
        return out
    if DDL.match(sql) or (eng.kind == "sqlserver" and INTO.search(sql)):   # SELECT ... INTO makes a table on SQL Server
        out["result"] = _ddl(eng, sql)
        return out
    S.build(eng)
    pv = _sql(ex, eng.kind, "preview")
    if pv:
        out["preview"] = _exec(eng, pv)
    out["result"] = _exec(eng, sql)
    S.build(eng)
    return out


def run_sqlite(ex: dict) -> dict:
    """E1: a SQLite example (its 'sql' has only a 'sqlite' version) run on a fresh SQLite file with the practice tables;
    several statements run in order, the last rows read are the result."""
    import os
    import tempfile

    from app.products.dbaba.sqlroutine import split_script

    d = tempfile.mkdtemp()
    path = os.path.join(d, "lab.db")
    conn = S.sqlite_db(path)
    try:
        out = (None, 0)
        for stmt in split_script(ex["sql"]["sqlite"]):
            cur = conn.execute(stmt)
            if re.match(r"\s*explain\s+query\s+plan\b", stmt, re.I):
                out = (["detail"], [[r[3]] for r in cur.fetchall()])   # what the plan says (its ids and numbers vary by version)
                continue
            if cur.description:
                out = ([x[0] for x in cur.description], [[S.norm(v) for v in r] for r in cur.fetchall()])
            elif out[0] is None:
                out = (None, cur.rowcount)
        return {"result": out}
    finally:
        conn.close()
        for f in os.listdir(d):
            os.remove(os.path.join(d, f))
        os.rmdir(d)


def check_sqlite(data: dict, write: bool) -> list[str]:
    """The SQLite examples: each one's stored result must be what SQLite returns now."""
    bad = []
    for c in data["concepts"]:
        for k, ex in enumerate(c["examples"]):
            if set(ex.get("sql") or {}) != {"sqlite"}:
                continue
            try:
                cols, res = run_sqlite(ex)["result"]
            except Exception as exc:  # noqa: BLE001
                bad.append(f"{c['id']} example {k}: fails on SQLite: {exc}")
                continue
            want = {"columns": cols, "result": res} if cols else {"changed": res}
            stored = {key: ex.get(key) for key in want}
            if stored != want:
                if write:
                    ex.update(want)
                else:
                    bad.append(f"{c['id']} example {k}: stored result differs from SQLite: {stored} vs {want}")
    return bad


def check_sqlserver(data: dict) -> list[str]:
    """SQL Server (when TEST_MSSQL_PORT is set): every example, in its T-SQL version where it has one, must give the stored
    result, or its 'sqlserver_result' where SQL Server rightly answers differently."""
    from tests.fuzz.db import MSSQL, Engine

    if not MSSQL["port"]:
        return []
    eng = Engine(MSSQL).open()
    S.build(eng)
    bad = []
    for c in data["concepts"]:
        for k, ex in enumerate(c["examples"]):
            if set(ex.get("sql") or {}) == {"sqlite"}:
                continue
            if _sql(ex, "sqlserver") is None:
                bad.append(f"{c['id']} example {k}: no SQL Server version")
                continue
            try:
                got = run_example(eng, ex)
            except Exception as exc:  # noqa: BLE001
                eng = Engine(MSSQL).open()
                S.build(eng)
                bad.append(f"{c['id']} example {k}: fails on SQL Server: {str(exc).splitlines()[0][:160]}")
                continue
            cols, res = got["result"]
            want = ex.get("sqlserver_result") or (ex.get("result") if cols else ex.get("changed"))
            if res != want:
                bad.append(f"{c['id']} example {k}: SQL Server gives {res}, stored {want}")
            elif "preview" in got and ex.get("preview_result") is not None and got["preview"][1] != ex["preview_result"]:
                bad.append(f"{c['id']} example {k}: SQL Server preview gives {got['preview'][1]}, stored {ex['preview_result']}")
    return bad


def check(write: bool = False) -> list[str]:
    engines = S.engines()
    if len(engines) < 2:
        return ["needs both MariaDB/MySQL and PostgreSQL running"]
    data = json.loads(K.PACK.read_text(encoding="utf-8"))
    bad = check_sqlite(data, write) + check_sqlserver(data)
    for c in data["concepts"]:
        for k, ex in enumerate(c["examples"]):
            if set(ex.get("sql") or {}) == {"sqlite"}:
                continue                                   # run on SQLite above
            got = {}
            for kind, eng in engines.items():
                try:
                    got[kind] = run_example(eng, ex)
                except Exception as exc:  # noqa: BLE001
                    eng.rollback()
                    S.build(eng)
                    got[kind] = {"error": str(exc).splitlines()[0][:160]}
            errs = [f"{kind}: {g['error']}" for kind, g in got.items() if "error" in g]
            if errs:
                bad.append(f"{c['id']} example {k}: fails: {errs}")
                continue
            m, p = got["mysql"], got["postgres"]
            if m["result"][1] != p["result"][1] or m.get("preview", (0, 0))[1] != p.get("preview", (0, 0))[1]:
                bad.append(f"{c['id']} example {k}: MariaDB and PostgreSQL disagree:\n  {m}\n  {p}")
                continue
            cols, res = m["result"]
            want = {"columns": cols, "result": res} if cols else {"changed": res}
            if "preview" in m:
                want["preview_columns"], want["preview_result"] = m["preview"]
            stored = {key: ex.get(key) for key in want}
            if stored != want:
                if write:
                    ex.update(want)
                else:
                    bad.append(f"{c['id']} example {k}: stored result differs from the lab: {stored} vs {want}")
    if write:
        K.PACK.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        K.pack.cache_clear()
    return bad


if __name__ == "__main__":
    problems = check("--write" in sys.argv)
    for p in problems:
        print(p)
    print(f"{len(problems)} problems")
    sys.exit(1 if problems else 0)
