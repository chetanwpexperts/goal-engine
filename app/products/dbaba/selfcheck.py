"""DBaba's self-check: the answer it would give today, held to its own promises. Run nightly on the server
(scripts/dbaba_self_check.py) and in the tests, so the checker as deployed, with the rules it has learned, is checked,
not only the code.

Three promises, each checked on every case:
  1. A correct query is left alone: no error or mistake is claimed on it.
  2. A known mistake is found, and its fix is in the corrected query.
  3. The corrected query is final: checked again, it runs, and the checker changes nothing more in it.
     (A fix the answer calls done that a second look would still change is not done.)

The cases are my own small queries on xl_ tables, one per family of mistake; they are not exam or benchmark questions.
"""

from dataclasses import dataclass

ERRORISH = ("error", "wrong")


@dataclass(frozen=True)
class Case:
    name: str
    engine: str
    sql: str
    topic: str = ""                  # "" = a correct query that must stay as it is
    fixed: tuple[str, ...] = ()      # text the corrected query must hold
    gone: tuple[str, ...] = ()       # text the corrected query must not hold


CASES = (
    # ---- correct queries: nothing to claim
    Case("plain_lookup", "mysql", "SELECT id, name FROM xl_users WHERE id = 3"),
    Case("group_count", "mysql", "SELECT city, COUNT(*) AS n FROM xl_users GROUP BY city"),
    Case("left_join_count", "postgresql",
         "SELECT u.id, COUNT(o.id) AS orders FROM xl_users u LEFT JOIN xl_orders o ON o.user_id = u.id GROUP BY u.id"),
    Case("date_range_ok", "mysql", "SELECT o.id FROM xl_orders o WHERE o.made_at >= '2026-01-01' AND o.made_at < '2027-01-01'"),
    Case("is_null_ok", "postgresql", "SELECT name FROM xl_users WHERE email IS NULL ORDER BY name"),
    Case("update_with_where", "mysql", "UPDATE xl_users SET city = 'Pune' WHERE id = 7"),
    Case("exists_ok", "mysql", "SELECT u.name FROM xl_users u WHERE EXISTS (SELECT 1 FROM xl_orders o WHERE o.user_id = u.id)"),
    Case("having_ok", "postgresql", "SELECT region, SUM(total) AS t FROM xl_orders GROUP BY region HAVING SUM(total) > 1000"),
    Case("in_list_ok", "mysql", "SELECT id FROM xl_orders WHERE status IN ('paid', 'sent') ORDER BY id LIMIT 20"),
    Case("top_ok", "sqlserver", "SELECT TOP 10 id, total FROM xl_orders ORDER BY total DESC, id"),
    # ---- known mistakes: found, and fixed in the answer
    Case("equals_null", "mysql", "SELECT * FROM xl_users WHERE email = NULL", "null", ("IS NULL",), ("= NULL",)),
    Case("comma_join_year_pg", "postgresql", "SELECT o.id FROM xl_orders o, xl_users u WHERE YEAR(o.made_at) = 2026",
         "cartesian", ("JOIN xl_users u ON", "o.made_at >= '2026-01-01'", "o.made_at < '2027-01-01'"), ("YEAR(", "EXTRACT(")),
    Case("comma_join_year_my", "mysql", "SELECT o.id FROM xl_orders o, xl_users u WHERE YEAR(o.made_at) = 2026",
         "sargable", ("o.made_at >= '2026-01-01'",), ("YEAR(",)),
    Case("between_last_day", "mysql", "SELECT name FROM xl_users WHERE joined_at BETWEEN '2026-03-01' AND '2026-03-31'",
         "date_range", ("joined_at < '2026-04-01'",), ("BETWEEN",)),
    Case("code_as_number", "mysql", "SELECT id FROM xl_members WHERE zip_code = 560001", "implicit_cast",
         ("zip_code = '560001'",)),
    Case("group_by_key_only", "mysql",
         "SELECT u.id, u.city, COUNT(*) AS n FROM xl_users u JOIN xl_orders o ON o.user_id = u.id GROUP BY u.id",
         "group_key", ("GROUP BY u.id, u.city",)),
    Case("left_join_undone", "postgresql",
         "SELECT u.id, COUNT(o.id) AS n FROM xl_users u LEFT JOIN xl_orders o ON o.user_id = u.id "
         "WHERE o.status = 'paid' GROUP BY u.id", "join"),
    Case("not_in_nulls", "mysql", "SELECT name FROM xl_users WHERE id NOT IN (SELECT user_id FROM xl_orders)", "not_in",
         ("NOT EXISTS",), ("NOT IN",)),
    Case("lower_on_column", "mysql", "SELECT id FROM xl_users WHERE LOWER(email) = 'a@b.com'", "sargable", (), ("LOWER(",)),
    Case("delete_everything", "mysql", "DELETE FROM xl_users", "UPDATE/DELETE without WHERE"),
)


def _topics(res: dict) -> set[str]:
    out = set()
    for f in list(res.get("findings", [])) + list((res.get("correct") or {}).get("findings", [])):
        out.add(f.get("topic") or "")
        out.add(f.get("title_en") or "")
    return out


def _has(topics: set[str], want: str) -> bool:
    return want in topics or any(t.startswith(want) for t in topics if t)


def check_case(case: Case) -> list[str]:
    """-> the promises this case breaks (empty: all kept)."""
    from app.products.dbaba import sqlcorrect
    from app.products.dbaba.sql import analyze_sql

    res = analyze_sql(case.sql, engine=case.engine)
    corr = res.get("correct") or {}
    fixed = corr.get("corrected")
    broken = []
    if not case.topic:
        bad = [f.get("title_en") for f in corr.get("findings", []) if f.get("kind") in ERRORISH]
        if bad:
            broken.append(f"a correct query was called wrong: {bad[0]}")
    else:
        if not _has(_topics(res), case.topic):
            broken.append(f"the mistake ({case.topic}) was not found")
        for want in case.fixed:
            if want not in (fixed or ""):
                broken.append(f"the corrected query is missing {want!r}")
        for not_want in case.gone:
            if fixed is not None and not_want in fixed:
                broken.append(f"the corrected query still has {not_want!r}")
        if case.fixed and fixed is None:
            broken.append("no corrected query was given")
    if fixed:
        again = sqlcorrect.check(fixed, engine=case.engine)
        if any(f.get("kind") == "error" for f in again.get("findings", [])):
            broken.append("the corrected query would not run")
        nxt = again.get("corrected")
        if nxt and " ".join(nxt.split()) != " ".join(fixed.split()):
            broken.append("the corrected query is not final: checked again, it changes once more")
    return broken


def run(cases=CASES) -> dict:
    results = []
    for case in cases:
        try:
            broken = check_case(case)
        except Exception as exc:  # noqa: BLE001 - a crash is a broken promise too
            broken = [f"the check crashed: {type(exc).__name__}"]
        results.append({"name": case.name, "engine": case.engine, "broken": broken})
    failed = [r for r in results if r["broken"]]
    return {"ok": not failed, "total": len(results), "passed": len(results) - len(failed), "failed": failed}
