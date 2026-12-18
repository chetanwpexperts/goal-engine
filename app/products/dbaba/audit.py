"""The full database audit on the website: the same read-only report as DBaba's own app (local/report.py), on a
database connected to Goal Engine.

* Typed details (direct): our server opens the database read-only and runs report.scan_conn on it, once.
* A connector on the person's server: the connector only runs single read-only statements ("checks" jobs, up to 10 a
  job). The report is replayed: scan_conn runs against what has come back so far; every statement it still needs is
  sent as checks, and when those answers arrive it runs again, until nothing is missing. The same code judges both, so
  a finding means the same on every path.

Privacy: the only free text the report reads is query text (running queries, lock waits). That is reduced to its shape
(values become ?) by the database itself before it leaves, the same rule as the connector's live view. Statement
statistics (performance_schema digests, pg_stat_statements) already carry ? / $n in place of values.

Honesty: a statement that can't be read becomes "not checked" in the report, never "fine". An older connector returns
at most 50 rows a check; a list that may be longer (tables, indexes, accounts) is then reported as not fully read rather
than judged on part of it.
"""

import datetime as dt
import json
import re

from app.data import connectors as store
from app.domain.models import Connector, ConnectorJob, dumps, loads, utcnow
from app.products.shared.direct import gc

ROUNDS = 8                     # statements depend on earlier answers (which tables a slow query names): a few rounds
CHUNK = 10                     # the connector's checks job takes 10 statements
OLD_ROWS, NEW_ROWS = 50, 5000  # rows a check returns: connector 1.0, and 1.1 (which reads payload["rows"])
DEADLINE = dt.timedelta(minutes=15)


class Miss(Exception):
    """A statement the replay hasn't got an answer for yet."""
    replay_miss = True


def _inline(sql: str, params) -> str:
    if not params:
        return sql
    vals = []
    for p in params:
        if isinstance(p, bool) or not isinstance(p, (int, float, str)):
            raise ValueError("Only numbers and names go into an audit statement")
        vals.append(str(p) if not isinstance(p, str) else "'" + p.replace("\\", "").replace("'", "''") + "'")
    return sql % tuple(vals)


# query text that can hold values: shaped (values -> ?) inside the database, so they never leave it
_MY_SHAPE = "REGEXP_REPLACE({}, '''[^'']*''|\"[^\"]*\"|[0-9]+', '?')"
_PG_SHAPE = "regexp_replace({}, '''[^'']*''|[0-9]+', '?', 'g')"
_RAW = {
    "mysql": [("TIME, INFO FROM information_schema.PROCESSLIST", "TIME, {INFO} FROM information_schema.PROCESSLIST"),
              ("rt.trx_query,", "{rt.trx_query},"), ("bt.trx_query FROM", "{bt.trx_query} FROM")],
    "postgresql": [("::int, query FROM pg_stat_activity", "::int, {query} FROM pg_stat_activity"),
                   ("::int, a.query, b.pid, b.pid, b.query FROM", "::int, {a.query}, b.pid, b.pid, {b.query} FROM")],
}


def private(sql: str, engine: str) -> str:
    fam = "postgresql" if engine == "postgresql" else "mysql"
    shape = _PG_SHAPE if fam == "postgresql" else _MY_SHAPE
    for raw, done in _RAW[fam]:
        if raw in sql:
            sql = sql.replace(raw, re.sub(r"\{([^}]+)\}", lambda m: shape.format(m.group(1)), done))
    return sql


# the account's own privileges, read from information_schema (SHOW GRANTS is refused by the read-only check)
_MY_WRITE = ("SELECT PRIVILEGE_TYPE FROM information_schema.USER_PRIVILEGES WHERE GRANTEE = CONCAT('''', "
             "SUBSTRING_INDEX(CURRENT_USER(), '@', 1), '''@''', SUBSTRING_INDEX(CURRENT_USER(), '@', -1), '''') UNION "
             "ALL SELECT PRIVILEGE_TYPE FROM information_schema.SCHEMA_PRIVILEGES WHERE GRANTEE = CONCAT('''', "
             "SUBSTRING_INDEX(CURRENT_USER(), '@', 1), '''@''', SUBSTRING_INDEX(CURRENT_USER(), '@', -1), '''') AND "
             'TABLE_SCHEMA = DATABASE() UNION ALL SELECT PRIVILEGE_TYPE FROM information_schema.TABLE_PRIVILEGES WHERE '
             "GRANTEE = CONCAT('''', SUBSTRING_INDEX(CURRENT_USER(), '@', 1), '''@''', SUBSTRING_INDEX(CURRENT_USER(), "
             "'@', -1), '''') AND TABLE_SCHEMA = DATABASE()")


def remote(engine: str, cache: dict):
    """A driver whose statements are answered from what the connector sent back."""
    base = gc.Postgres if engine == "postgresql" else gc.MySQL

    class Remote(base):
        def __init__(self):
            base.__init__(self, {"type": "postgres" if engine == "postgresql" else "mysql"})
            self.missing: list[str] = []

        def rows(self, sql, params=(), limit=None):
            key = private(_inline(sql, params), engine)
            hit = cache.get(key)
            if hit is None:
                if key not in self.missing:
                    self.missing.append(key)
                raise Miss(key)
            if "error" in hit:
                raise RuntimeError(hit["error"])
            if hit.get("cut"):
                raise RuntimeError("only the first rows came back; update the connector to have all of it read")
            return list(hit.get("columns") or []), (hit["rows"][:limit] if limit else hit["rows"])

        def done(self):
            pass

        if engine != "postgresql":
            def write_rights(self):          # SHOW GRANTS has a word the read-only check refuses: the same from the catalog
                _, rows = self.rows(_MY_WRITE)
                return any(str(r[0]).upper() in ("INSERT", "UPDATE", "DELETE", "DROP", "ALL PRIVILEGES") for r in rows)

    return Remote()


def _db_info(connector: Connector, details: dict | None) -> dict:
    d = details or {}
    return {"type": "postgresql" if (connector.db_type or "") in ("postgres", "postgresql") else "mysql",
            "name": d.get("database") or d.get("name") or connector.db_name or connector.name,
            "user": d.get("user") or "", "host": d.get("host") or "connector",
            **({} if details else {"via": "connector"})}


def run(conn, db_info: dict) -> dict:
    """One full read-only scan on a driver (direct: a real connection; connector: the replay)."""
    from app.products.dbaba.local import report

    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    items, version = report.scan_conn(conn, db_info["type"], db_info)
    return report._finish(now, db_info["type"], items, version)


def direct(conn, connector: Connector, details: dict) -> dict:
    return run(conn, _db_info(connector, details))


# ---------------------------------------------------------------- the connector's rounds
def _old(connector: Connector) -> bool:
    try:
        return tuple(int(x) for x in str(connector.version or "1.0").split(".")[:2]) < (1, 1)
    except ValueError:
        return True


def _answer(res: dict, key: str, old: bool) -> dict:
    if "error" in res:
        return {"error": str(res["error"])[:300]}
    rows = res.get("rows") or []
    cap = OLD_ROWS if old else NEW_ROWS
    limited = re.search(r"\blimit\s+\d+\s*$", key, re.I)     # a top-N list: its first rows are the answer
    return {"columns": res.get("columns") or [], "rows": rows, **({"cut": True} if len(rows) >= cap and not limited else {})}


def advance(db, job: ConnectorJob) -> ConnectorJob:
    """Move a connector's audit on: take in finished checks, replay, send what is still missing, or finish."""
    from app.products.dbaba import database as dbagent

    if job.kind != "audit" or job.status != "running":
        return job
    connector = store.connector(db, job.connector_id)
    state = loads(job.payload, {}) or {}
    cache, waiting = state.setdefault("cache", {}), state.setdefault("waiting", [])
    old = _old(connector)
    still = []
    for w in waiting:
        child = store.job(db, w["id"])
        if child is None or child.status in ("failed", "expired"):
            for k in w["keys"]:
                cache[k] = {"error": (child.error if child is not None else None) or "The connector didn't run this check"}
        elif child.status == "done":
            res = (loads(child.result, {}) or {}).get("results") or []
            for i, k in enumerate(w["keys"]):
                cache[k] = _answer(res[i], k, old) if i < len(res) and isinstance(res[i], dict) else {"error": "No answer"}
        else:
            still.append(w)
    state["waiting"] = still
    pending = {k for w in still for k in w["keys"]}
    info = _db_info(connector, None)
    conn = remote(info["type"], cache)
    try:
        report = run(conn, info)
    except Exception as exc:  # noqa: BLE001 - a Miss (or a failure caused by one) until every answer is in
        report = None
        if not conn.missing:
            job.status, job.error, job.finished_at = "failed", f"The audit couldn't finish: {str(exc)[:200]}", utcnow()
            db.commit()
            return job
    todo = [k for k in conn.missing if k not in cache and k not in pending]
    if not conn.missing:
        job.result, job.status, job.finished_at = json.dumps(report, default=str), "done", utcnow()
        job.payload = dumps({"rounds": state.get("rounds", 0)})
        db.commit()
        return job
    late = utcnow() - job.created_at > DEADLINE
    if (state.get("rounds", 0) >= ROUNDS or late) and not still:
        for k in conn.missing:               # stop asking: what's left is reported as not checked
            cache[k] = {"error": "The connector didn't answer this check in time"}
        job.payload = dumps(state)
        db.commit()
        return advance(db, job)
    if todo and not still:
        state["rounds"] = state.get("rounds", 0) + 1
    for k in todo:                           # a statement the read-only check refuses is "not checked", not a stop
        try:
            dbagent.read_only_sql(k)
        except dbagent.DatabaseError as exc:
            cache[k] = {"error": str(exc)}
    todo = [k for k in todo if k not in cache]
    for i in range(0, len(todo), CHUNK):
        keys = todo[i:i + CHUNK]
        try:
            child = dbagent.queue(db, connector, "checks", {"queries": keys, "rows": NEW_ROWS}, agent_id=job.agent_id,
                                  summary="Audit · read-only checks")
        except dbagent.DatabaseError:
            break                            # the connector is busy: the rest goes on the next look
        state["waiting"].append({"id": child.id, "keys": keys})
    job.payload = dumps(state)
    db.commit()
    return job
