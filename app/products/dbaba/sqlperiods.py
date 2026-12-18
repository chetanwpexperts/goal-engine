"""Dates in a written query: "per month" / "monthly" (one row per period) and "last month" / "this year" / "last 30 days"
(a date range). Each engine writes these differently, so the engine must be known; with none, the writer says so
instead of guessing. Ranges are half-open on the bare column (col >= start AND col < end), so an index on it still works.
"""
from __future__ import annotations

import re

UNITS = {"day": "day", "din": "day", "date": "day", "daily": "day", "week": "week", "weekly": "week", "hafta": "week",
         "month": "month", "mahina": "month", "mahine": "month", "monthly": "month", "quarter": "quarter",
         "quarterly": "quarter", "year": "year", "saal": "year", "yearly": "year", "annual": "year", "annually": "year"}

# "per month", "for each month", "by month", "har mahine", "monthly", "month-wise", "month by month"
GROUP = re.compile(r"\b(?:(?:per|each|every|by|for each|for every|in each|har|grouped by|group by)\s+(?:the\s+)?"
                   r"(?:(day|date|week|month|quarter|year)\b(?!\s*(?:of|=|is)\b)|(din|hafta|mahin[ae]|saal)\b(?!\s*(?:=|is)\b))"
                   r"|(daily|weekly|monthly|quarterly|yearly|annual(?:ly)?)\b"
                   r"|(day|date|week|month|quarter|year)[- ]?wise\b"
                   r"|(day|week|month|quarter|year) by \5\b)", re.I)

# "last month", "this year", "pichhle mahine", "in the last 30 days", "past 6 months", "today", "yesterday"
RANGE = re.compile(r"\b(?:(?:in\s+)?(?:the\s+)?(?:last|past|previous|pichhle|pichle)\s+(\d+)\s+(days?|weeks?|months?|years?)"
                   r"|(last|this|current|previous|pichhle|pichle|is)\s+(week|month|quarter|year|mahine|mahina|saal|hafte)"
                   r"|(today|yesterday|aaj|kal))\b", re.I)

NEED_ENGINE = "which database it runs on (date grouping and date ranges are written differently in MySQL, PostgreSQL and SQL Server)"


def unit_of(m: re.Match) -> str:
    w = next(g for g in m.groups() if g).lower()
    return UNITS.get(w, w)


def group_expr(engine: str | None, unit: str, col: str) -> str | None:
    """The expression for one row per period, or None when this engine can't write it here."""
    e = (engine or "").lower()
    if e in ("mysql", "mariadb"):
        return {"day": f"DATE({col})", "week": f"DATE_FORMAT({col}, '%x-W%v')", "month": f"DATE_FORMAT({col}, '%Y-%m')",
                "quarter": f"CONCAT(YEAR({col}), '-Q', QUARTER({col}))", "year": f"YEAR({col})"}[unit]
    if e == "postgresql":
        return {"day": f"to_char({col}, 'YYYY-MM-DD')", "week": f"to_char({col}, 'IYYY-\"W\"IW')",
                "month": f"to_char({col}, 'YYYY-MM')", "quarter": f"to_char({col}, 'YYYY-\"Q\"Q')",
                "year": f"to_char({col}, 'YYYY')"}[unit]
    if e == "sqlserver":
        return {"day": f"CONVERT(char(10), {col}, 126)", "month": f"CONVERT(char(7), {col}, 126)",
                "quarter": f"CONCAT(YEAR({col}), '-Q', DATEPART(quarter, {col}))", "year": f"YEAR({col})"}.get(unit)
    if e == "sqlite":
        return {"day": f"date({col})", "month": f"strftime('%Y-%m', {col})",
                "quarter": f"strftime('%Y', {col}) || '-Q' || ((CAST(strftime('%m', {col}) AS INTEGER) + 2) / 3)",
                "year": f"strftime('%Y', {col})"}.get(unit)
    return None


def range_conds(engine: str | None, m: re.Match, col: str) -> tuple[str, str] | None:
    """(condition, what it means) for a date range said in words, or None when this engine can't write it here."""
    e = (engine or "").lower()
    n, nunit, which, unit, day = m.groups()
    if n:                                                     # last 30 days / past 6 months
        k = int(n)
        u = UNITS.get(nunit.rstrip("s").lower(), nunit.rstrip("s").lower())
        start = {"mysql": f"CURRENT_DATE - INTERVAL {k} {u.upper()}", "mariadb": f"CURRENT_DATE - INTERVAL {k} {u.upper()}",
                 "postgresql": f"CURRENT_DATE - INTERVAL '{k} {u}s'",
                 "sqlserver": f"DATEADD({u}, -{k}, CAST(GETDATE() AS date))",
                 "sqlite": f"date('now', '-{k} {u}s')" if u != "week" else f"date('now', '-{k * 7} days')"}.get(e)
        return (f"{col} >= {start}", f"the last {k} {u}s up to today") if start else None
    if day:
        d = day.lower()
        back = 1 if d in ("yesterday", "kal") else 0
        today = {"mysql": "CURRENT_DATE", "mariadb": "CURRENT_DATE", "postgresql": "CURRENT_DATE",
                 "sqlserver": "CAST(GETDATE() AS date)", "sqlite": "date('now')"}.get(e)
        if not today:
            return None
        lo, hi = _shift(e, today, -back, "day"), _shift(e, today, 1 - back, "day")
        return f"{col} >= {lo} AND {col} < {hi}", ("yesterday" if back else "today")
    u = UNITS.get(unit.lower(), unit.lower())
    if unit.lower() == "hafte":
        u = "week"
    last = which.lower() in ("last", "previous", "pichhle", "pichle")
    start = _start_of(e, u)
    if not start:
        return None
    if last:
        lo = _shift(e, start, -1, u)
        return f"{col} >= {lo} AND {col} < {start}", f"the whole of last {u}"
    return f"{col} >= {start} AND {col} < {_shift(e, start, 1, u)}", f"this {u}"


def _start_of(e: str, u: str) -> str | None:
    if e in ("mysql", "mariadb"):
        return {"week": "CURRENT_DATE - INTERVAL WEEKDAY(CURRENT_DATE) DAY",
                "month": "DATE_FORMAT(CURRENT_DATE, '%Y-%m-01')",
                "quarter": "MAKEDATE(YEAR(CURRENT_DATE), 1) + INTERVAL QUARTER(CURRENT_DATE) - 1 QUARTER",
                "year": "MAKEDATE(YEAR(CURRENT_DATE), 1)"}.get(u)
    if e == "postgresql":
        return f"date_trunc('{u}', CURRENT_DATE)" if u in ("week", "month", "quarter", "year") else None
    if e == "sqlserver":
        return {"month": "DATEFROMPARTS(YEAR(GETDATE()), MONTH(GETDATE()), 1)",
                "quarter": "DATEFROMPARTS(YEAR(GETDATE()), (DATEPART(quarter, GETDATE()) - 1) * 3 + 1, 1)",
                "year": "DATEFROMPARTS(YEAR(GETDATE()), 1, 1)"}.get(u)
    if e == "sqlite":
        return {"month": "date('now', 'start of month')", "year": "date('now', 'start of year')"}.get(u)
    return None


def _shift(e: str, base: str, k: int, u: str) -> str:
    """base moved k units (k may be 0)."""
    if k == 0:
        return base
    if e in ("mysql", "mariadb"):
        return f"({base}) {'+' if k > 0 else '-'} INTERVAL {abs(k)} {u.upper()}"
    if e == "postgresql":
        return f"{base} {'+' if k > 0 else '-'} INTERVAL '{abs(k)} {u}'"
    if e == "sqlserver":
        return f"DATEADD({u}, {k}, {base})"
    if e == "sqlite":
        inner = base[len("date("):-1] if base.startswith("date(") else f"{base}"
        return f"date({inner}, '{'+' if k > 0 else '-'}{abs(k)} {u}s')"
    return base


def sqlite_stubs(db) -> None:
    """The empty-copy check runs on SQLite: other engines' date functions get stand-ins there, so the query's shape and
    column names are still checked."""
    for name in ("DATE_FORMAT", "YEAR", "QUARTER", "CONCAT", "to_char", "date_trunc", "MAKEDATE", "WEEKDAY", "DATEADD",
                 "DATEFROMPARTS", "GETDATE", "MONTH", "DATEPART", "CONVERT"):
        db.create_function(name, -1, lambda *a: None)


REPORT_WORDS = re.compile(r"\b(?:total|sum|count|how many|number of|average|avg|mean|sales?|revenue|turnover|income|"
                          r"earnings?|bikri|report|trend|breakdown|summary|kitn[aei]|kul|max|min|highest|lowest|amount)\b", re.I)


def period_group(low: str) -> re.Match | None:
    """'monthly sales', 'total per month', 'har mahine ki sale': one row per period. 'monthly salary above 5000' is a
    column, not a grouping, so a period word counts only beside a total / count / report word."""
    m = GROUP.search(low)
    if not m or not REPORT_WORDS.search(low):
        return None
    if m.group(3) and re.match(r"\s+(?:salary|salaries|pay|rent|fee|fees|budget|limit|plan|subscription)\b", low[m.end():]):
        return None
    words = {w.lower() for w in REPORT_WORDS.findall(low)}
    if words == {"amount"} and m.group(3) and re.match(r"\s+amount\b", low[m.end():]):
        return None                                           # 'monthly amount above 5000': a column, not a grouping
    return m
