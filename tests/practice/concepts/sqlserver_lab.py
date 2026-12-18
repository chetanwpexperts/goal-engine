"""The SQL Server lab: each note DBaba keeps for SQL Server (concepts.json, engines.sqlserver) is checked here on a real
SQL Server 2022 (Developer edition, run only in the test sandbox), on the practice schema (tests/practice/schema.py).

A probe is a T-SQL script (GO splits batches) and what SQL Server must answer: the rows it returns, an error number
("E8120"), or ("has", "text") for words its output must contain (a plan). `then` runs after it (also after an error) with
its own expectation, to show what a failed statement left behind. Scratch objects are named ss_... and dropped after.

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
        rows = eng.run("SELECT name, type FROM sys.objects WHERE name LIKE 'ss[_]%' AND type IN ('U', 'V', 'P', 'FN', 'TR', 'IF', 'TF')")
        for name, kind in rows:
            what = {"U": "TABLE", "V": "VIEW", "P": "PROCEDURE", "TR": "TRIGGER"}.get(kind.strip(), "FUNCTION")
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
    if isinstance(want, tuple) and want[0] == "has":
        return isinstance(got, list) and want[1].lower() in " ".join(str(v) for r in got for v in r).lower()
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
    problems = run(e)
    print("\n".join(problems))
    print(f"{len(problems)} problems of {len(PROBES)} probes")
