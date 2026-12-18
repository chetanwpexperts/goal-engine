"""Portability (night 10 of the curriculum): one SQL language, each database's own words for some things.

The fundamental ('portability'): SQL is a standard, but every database spells some ideas its own way (the first N rows, today's
date, adding days to a date, the position of a text, joining text from many rows, a cast), and some spellings run on several
databases while meaning different things there (date minus date, an interval in weeks, ^, CHAR without a length). A
translation must keep the MEANING (which rows, which value), not just make the text run.

What one engine has, lacks and does differently lives only in its dialect file (app/dbknow/dialects/<engine>.json, 'port'):
the calls it refuses with their rewrite templates, its interval words, its date-format codes and its cast type names. This
file only reasons over them, for the database the person named, chose or that was detected (standing rule A), so each engine
can later become its own sub-agent. Every rule was reproduced on MariaDB 10.11 and PostgreSQL 16
(tests/practice/test_night10.py has the lab table).

Two uses:
- port(): findings for the statement checker. Syntax the chosen database refuses -> 'error' (topic 'dialect') with the
  rewrite in its own words; spellings that run but give other values -> 'wrong' (date_math, interval_unit, cast_char);
  '^' on MySQL/MariaDB -> 'check' (it is XOR there; maybe meant).
- translate(): 'convert this query to PostgreSQL': every rewrite applied, plus the meaning notes a translation must not hide
  (case-sensitive text comparison, integer division, NULL in CONCAT / GREATEST, LENGTH in bytes), and an honest list of what
  couldn't be translated automatically. SQL Server / Oracle targets get notes only (no lab-tested rules yet); SQLite is rewritten (E1).
Returns [(Finding, [edits])], edit = (start, end, new text) on the original statement.
"""

import json
import re
from functools import lru_cache
from pathlib import Path

DIALECTS = Path(__file__).resolve().parent / "dbknow" / "dialects"

# the date parts people write (SQL Server's short names included), in the standard words both engines read
UNITS = {"year": "YEAR", "years": "YEAR", "yy": "YEAR", "yyyy": "YEAR", "quarter": "QUARTER", "quarters": "QUARTER", "qq": "QUARTER",
         "q": "QUARTER", "month": "MONTH", "months": "MONTH", "mm": "MONTH", "m": "MONTH", "week": "WEEK", "weeks": "WEEK",
         "wk": "WEEK", "ww": "WEEK", "day": "DAY", "days": "DAY", "dd": "DAY", "d": "DAY", "hour": "HOUR", "hours": "HOUR",
         "hh": "HOUR", "minute": "MINUTE", "minutes": "MINUTE", "mi": "MINUTE", "n": "MINUTE", "second": "SECOND",
         "seconds": "SECOND", "ss": "SECOND", "s": "SECOND"}
UNIT_WORD = r"(year|quarter|month|week|day|hour|minute|second)s?"
# a column whose name says it holds a date (no time): order_date, hired_on, dob ...
DATE_NAME = re.compile(r"(?:^|_)(?:date|dob|birthday|birth_date)$|_on$|^(?:day|dt)$|date$", re.I)
TIME_NAME = re.compile(r"_at$|_time$|^(?:created|updated|modified|timestamp|ts)$|_ts$|datetime$", re.I)
OPER = (r"(?:(?:date|timestamp)\s*'[^']*'|'(?:[^'\\]|\\.|'')*'|[A-Za-z_][\w$]*(?:\.[A-Za-z_][\w$]*)?(?:\s*\((?:[^()]|\([^()]*\))*\))?|\d+(?:\.\d+)?)")


@lru_cache(maxsize=8)
def dialect(fam: str) -> dict:
    return json.loads((DIALECTS / f"{fam}.json").read_text(encoding="utf-8"))


def spec(fam: str) -> dict:
    return dialect(fam).get("port", {})


def _close(s: str, i: int) -> int:
    from app.products.dbaba.sqlcorrect import _close as c

    return c(s, i)


def _args(text: str) -> list[str]:
    from app.products.dbaba.sqlbasics import _split_args

    return _split_args(text)


def _mask(sql: str) -> str:
    from app.products.dbaba.sqlcorrect import _mask as m

    return m(sql)


def _unit(arg: str) -> str | None:
    return UNITS.get(arg.strip().strip("'\"").lower())


def _int(text: str) -> int | None:
    t = text.strip()
    while t.startswith("(") and t.endswith(")") and _close(t, 0) == len(t) - 1:
        t = t[1:-1].strip()
    return int(t) if re.fullmatch(r"-?\d+", t) else None


def negate(amount: str) -> str:
    """-amount: -7 for 7, 7 for -7, -(n + 1) for an expression."""
    n = _int(amount)
    if n is not None:
        return str(-n)
    a = amount.strip()
    return f"-{a}" if re.fullmatch(r"[A-Za-z_@][\w.$]*", a) else f"-({a})"


def interval(fam: str, amount: str, unit: str) -> str:
    """An interval of `amount` (a number or an expression) `unit`s in this database's own words. PostgreSQL's
    INTERVAL '2' WEEK is 2 SECONDS (lab): its qualifier knows no WEEK or QUARTER, so they are written in days / months."""
    iv = spec(fam).get("interval", {})
    to, k = (iv.get("units", {}).get(unit) or [unit, 1])
    n = _int(amount)
    if n is not None:
        return iv["literal"].format(n=n * k, UNIT=to, unit=to.lower())
    return iv["expr"].format(n=amount.strip(), UNIT=to, unit=to.lower(), k=k)


# ---------------------------------------------------------------- date formats: each engine's codes <-> neutral names
def _fmt_tokens(fam: str) -> list[tuple[str, str]]:
    codes = spec(fam).get("date_codes", {})
    return sorted(codes.items(), key=lambda kv: -len(kv[0]))


def convert_format(fmt: str, src: str, dst: str) -> str | None:
    """A date-format string from one engine's codes to another's ('%d/%m/%Y' -> 'DD/MM/YYYY'), or None when a code has
    no exact twin (then nothing is rewritten: a near miss would print other text)."""
    if not (fmt.startswith("'") and fmt.endswith("'")):
        return None
    body = fmt[1:-1]
    src_codes = _fmt_tokens(src)
    back = {v: k for k, v in spec(dst).get("date_codes", {}).items()}
    out, i = [], 0
    pct = src == "mysql"
    while i < len(body):
        hit = next(((c, n) for c, n in src_codes if body.startswith(c, i)), None)
        if hit:
            if hit[1] not in back:
                return None
            out.append(back[hit[1]])
            i += len(hit[0])
            continue
        ch = body[i]
        if pct and ch == "%":
            return None                                   # a MySQL code we don't know
        if not pct and ch.isalpha():
            return None                                   # a PostgreSQL code (or a word) we don't know
        out.append("%%" if (dst in ("mysql", "sqlite") and ch == "%") else ch)
        i += 1
    return "'" + "".join(out) + "'"


# ---------------------------------------------------------------- the calls a database refuses, and their rewrites
def _calls(fam: str) -> dict:
    out = {}
    for r in spec(fam).get("calls", []):
        out.setdefault(r["fn"].lower(), []).append(r)
    return out


MOD_WORD = {"YEAR": ("years", 1), "QUARTER": ("months", 3), "MONTH": ("months", 1), "WEEK": ("days", 7), "DAY": ("days", 1),
            "HOUR": ("hours", 1), "MINUTE": ("minutes", 1), "SECOND": ("seconds", 1)}


def modifier(amount: str, unit: str, sign: str = "+") -> str:
    """SQLite's way to move a date: a modifier text, '+7 days' / '-3 months' (weeks in days, quarters in months). An amount
    that isn't a plain number is built into the text, (n) || ' days'; never '+' || n, since '+-3 days' gives NULL (lab)."""
    word, k = MOD_WORD[unit]
    n = _int(amount)
    if n is not None:
        v = n * k * (-1 if sign == "-" else 1)
        return f"'{'+' if v >= 0 else ''}{v} {word}'"
    a = amount.strip()
    plain = re.fullmatch(r"[A-Za-z_][\w.$]*|\d+", a) is not None
    a = (f"{a} * {k}" if plain else f"({a}) * {k}") if k != 1 else a
    inner = a if plain and k == 1 else f"({a})"
    return f"{'(-' + inner + ')' if sign == '-' else inner} || ' {word}'"


def date_or_time(op: str, unit: str | None = None) -> str:
    """date() when the value plainly holds a date only (a date-named column, a 'YYYY-MM-DD' text, CURRENT_DATE) and the
    step is days or more; datetime() otherwise, so no time is lost. On SQLite date() of a date and time drops the time
    and datetime() of a date adds 00:00:00 (lab)."""
    o = op.strip()
    if unit in ("HOUR", "MINUTE", "SECOND"):
        return "datetime"
    if re.fullmatch(r"'\d{4}-\d{2}-\d{2}'", o) or re.fullmatch(r"date\s*\([\s\S]*\)", o, re.I):
        return "date"
    return "date" if _is_date(o, o) == "date" else "datetime"


def _render(tpl: str, args: list[str], fam: str, rule: dict) -> str | None:
    """Fill a template: {0} {1} args, {U0} the date part named by arg 0, {IV:a:u} an interval of arg a in the unit of arg u,
    {IVARG1} arg 1's MySQL 'INTERVAL n UNIT' in this database's words, {F1} arg 1's date format in this database's codes."""
    def unit_of(k: int) -> str | None:
        return _unit(args[k]) if k < len(args) else None

    out = tpl
    for m in list(re.finditer(r"\{MOD:(\d+):U(\d+)\}", out)):
        u = unit_of(int(m.group(2)))
        if not u:
            return None
        out = out.replace(m.group(0), modifier(args[int(m.group(1))], u))
    for m in list(re.finditer(r"\{MOD(ARG|NEG)(\d+)\}", out)):
        im = re.fullmatch(r"\s*interval\s+(.+?)\s+" + UNIT_WORD + r"\s*", args[int(m.group(2))], re.I | re.S)
        if not im:
            return None
        amount = im.group(1).strip().strip("'")
        out = out.replace(m.group(0), modifier(amount, UNITS[im.group(2).lower()], "-" if m.group(1) == "NEG" else "+"))
    for m in list(re.finditer(r"\{DT(\d+)\}", out)):
        k = int(m.group(1))
        unit = None
        im = next((re.search(r"\binterval\s+.+?\s+" + UNIT_WORD, a, re.I | re.S) for a in args if re.search(r"\binterval\b", a, re.I)), None)
        if im:
            unit = UNITS[im.group(1).lower()]
        elif rule.get("fn") == "dateadd" and args:
            unit = unit_of(0)
        out = out.replace(m.group(0), date_or_time(args[k], unit) if k < len(args) else "datetime")
    for m in list(re.finditer(r"\{IV:(\d+):U(\d+)\}", tpl)):
        u = unit_of(int(m.group(2)))
        if not u:
            return None
        out = out.replace(m.group(0), interval(fam, args[int(m.group(1))], u))
    for m in list(re.finditer(r"\{IV(ARG|NEG)(\d+)\}", out)):
        im = re.fullmatch(r"\s*interval\s+(.+?)\s+" + UNIT_WORD + r"\s*", args[int(m.group(2))], re.I | re.S)
        if not im:
            return None
        amount = im.group(1).strip()
        if amount.startswith("'") and amount.endswith("'"):
            amount = amount[1:-1]
        if m.group(1) == "NEG":                            # DATE_SUB(d, INTERVAL 7 DAY): the amount goes back
            amount = negate(amount)
        out = out.replace(m.group(0), interval(fam, amount, UNITS[im.group(2).lower()]))
    for m in list(re.finditer(r"\{NEG(\d+)\}", out)):
        k = int(m.group(1))
        if k >= len(args):
            return None
        out = out.replace(m.group(0), negate(args[k]))
    for m in list(re.finditer(r"\{U(\d+)\}", out)):
        u = unit_of(int(m.group(1)))
        if not u:
            return None
        out = out.replace(m.group(0), u)
    for m in list(re.finditer(r"\{F(\d+)\}", out)):
        f = convert_format(args[int(m.group(1))].strip(), rule["fmt_from"], fam)
        if f is None:
            return None
        out = out.replace(m.group(0), f)
    try:
        return re.sub(r"\{(\d+)\}", lambda mm: args[int(mm.group(1))], out)
    except IndexError:
        return None


def _pick(rule: dict, args: list[str]) -> str | None:
    """The template for these arguments: 'by' picks one by an argument's value (a unit, a literal), '*' for the rest."""
    if str(len(args)) in rule.get("by_args", {}):
        return rule["by_args"][str(len(args))]
    if "by" in rule:
        k = rule.get("by_arg", 0)
        key = args[k].strip().lower() if k < len(args) else ""
        if rule.get("by_unit"):
            key = (_unit(args[k]) or "") if k < len(args) else ""
        return rule["by"].get(key, rule["by"].get("*"))
    return rule.get("to")


def _special(fn: str, args: list[str], fam: str, inner: str) -> tuple[bool, str | None]:
    """Calls whose rewrite moves words around: text aggregation (ORDER BY / SEPARATOR inside) and CONVERT (two orders)."""
    if fam == "sqlite":
        done, new = _special_sqlite(fn, args, inner)
        if done:
            return done, new
    if fam == "sqlserver":
        return _special_sqlserver(fn, args, inner)
    if fn == "group_concat" and fam == "postgresql":
        m = re.fullmatch(r"\s*(distinct\s+)?([\s\S]+?)(?:\s+order\s+by\s+([\s\S]+?))?(?:\s+separator\s+('(?:[^'\\]|\\.|'')*'))?\s*", inner, re.I)
        if not m or len(_args(m.group(2))) != 1:
            return True, None                              # several columns joined: written by hand
        sep = m.group(4) or "','"
        dist = "DISTINCT " if m.group(1) else ""
        if dist and m.group(3) and m.group(3).strip().split()[0].lower() != m.group(2).strip().lower():
            return True, None                              # PostgreSQL wants DISTINCT's ORDER BY on the joined value itself
        order = f" ORDER BY {m.group(3).strip()}" if m.group(3) else ""
        return True, f"string_agg({dist}CAST({m.group(2).strip()} AS TEXT), {sep}{order})"
    if fn == "string_agg" and fam == "mysql":
        m = re.fullmatch(r"\s*(distinct\s+)?([\s\S]+?)\s*,\s*('(?:[^'\\]|\\.|'')*')(?:\s+order\s+by\s+([\s\S]+?))?\s*", inner, re.I)
        if not m:
            return True, None
        val = re.sub(r"\s*::\s*(?:text|varchar)\s*$|^\s*cast\s*\(\s*([\s\S]+?)\s+as\s+(?:text|varchar)\s*\)\s*$", lambda x: x.group(1) or "",
                     m.group(2).strip(), flags=re.I)
        order = f" ORDER BY {m.group(4).strip()}" if m.group(4) else ""
        sep = "" if m.group(3) == "','" else f" SEPARATOR {m.group(3)}"
        return True, f"GROUP_CONCAT({'DISTINCT ' if m.group(1) else ''}{val}{order}{sep})"
    if fn == "convert" and len(args) == 2:
        casts = spec(fam).get("cast_types", {})
        t0, t1 = args[0].strip(), args[1].strip()
        ty = re.fullmatch(r"(n?varchar|n?char|int|integer|bigint|smallint|decimal|numeric|date|datetime|datetime2|time|float|real|"
                          r"signed|unsigned|text|double)(\s*\(\s*\d+(?:\s*,\s*\d+)?\s*\))?(\s+integer)?", t0, re.I)
        if ty:                                             # SQL Server: CONVERT(type, value)
            return True, _cast(t1, ty.group(0), fam, casts)
        ty = re.fullmatch(r"(char|signed|unsigned|decimal|date|datetime|time|binary|double|float|integer|int)(\s*\(\s*\d+(?:\s*,\s*\d+)?\s*\))?(\s+integer)?",
                          t1, re.I)
        if ty and fam == "postgresql":                    # MySQL: CONVERT(value, type)
            return True, _cast(t0, ty.group(0), fam, casts)
        return False, None
    return False, None


SQLITE_PART = {"YEAR": "%Y", "MONTH": "%m", "DAY": "%d", "HOUR": "%H", "MINUTE": "%M", "SECOND": "%S"}


def _special_sqlite(fn: str, args: list[str], inner: str) -> tuple[bool, str | None]:
    """SQLite's own words for calls whose rewrite isn't a plain template (each lab-run on SQLite 3.53)."""
    if fn == "position":                                   # POSITION('@' IN email) -> instr(email, '@')
        m = re.fullmatch(r"\s*([\s\S]+?)\s+in\s+([\s\S]+?)\s*", inner, re.I)
        return True, (f"instr({m.group(2).strip()}, {m.group(1).strip()})" if m else None)
    if fn == "extract":                                    # EXTRACT(YEAR FROM d) -> CAST(strftime('%Y', d) AS INTEGER)
        m = re.fullmatch(r"\s*(\w+)\s+from\s+([\s\S]+?)\s*", inner, re.I)
        code = SQLITE_PART.get(UNITS.get(m.group(1).lower(), "")) if m else None
        return True, (f"CAST(strftime('{code}', {m.group(2).strip()}) AS INTEGER)" if code else None)
    if fn in ("greatest", "least") and len(args) >= 2:     # several arguments: SQLite's max() / min() of them
        return True, f"{'max' if fn == 'greatest' else 'min'}({', '.join(a.strip() for a in args)})"
    if fn == "right" and len(args) == 2:                   # the last n characters
        n = _int(args[1])
        return True, f"substr({args[0].strip()}, {-n if n is not None else '-(' + args[1].strip() + ')'})"
    if fn == "group_concat":                               # GROUP_CONCAT(x ORDER BY y SEPARATOR ';') -> group_concat(x, ';' ORDER BY y)
        m = re.fullmatch(r"\s*(distinct\s+)?([\s\S]+?)(?:\s+order\s+by\s+([\s\S]+?))?\s+separator\s+('(?:[^'\\]|\\.|'')*')\s*", inner, re.I)
        if not m:
            return False, None                             # no SEPARATOR: SQLite reads it as it is
        if m.group(1) or len(_args(m.group(2))) != 1:
            return True, None                              # DISTINCT with a separator, or several columns: written by hand
        order = f" ORDER BY {m.group(3).strip()}" if m.group(3) else ""
        return True, f"group_concat({m.group(2).strip()}, {m.group(4)}{order})"
    if fn == "convert" and len(args) == 2:
        casts = spec("sqlite").get("cast_types", {})
        for typ, val in ((args[0], args[1]), (args[1], args[0])):
            base = re.sub(r"\s*\(.*$", "", typ.strip().lower())
            if base in ("date",):
                return True, f"date({val.strip()})"
            if base in ("datetime", "datetime2", "timestamp"):
                return True, f"datetime({val.strip()})"
            if base in casts:
                return True, f"CAST({val.strip()} AS {casts[base]})"
        return True, None
    return False, None


TSQL_PART = {"YEAR": "YEAR", "QUARTER": "QUARTER", "MONTH": "MONTH", "WEEK": "WEEK", "DAY": "DAY", "HOUR": "HOUR", "MINUTE": "MINUTE",
             "SECOND": "SECOND", "DOY": "DAYOFYEAR", "DOW": "WEEKDAY", "EPOCH": None}
SECONDS_IN = {"SECOND": 1, "MINUTE": 60, "HOUR": 3600, "DAY": 86400, "WEEK": 604800}


def _special_sqlserver(fn: str, args: list[str], inner: str) -> tuple[bool, str | None]:
    """SQL Server's own words for calls whose rewrite isn't a plain template (each run on SQL Server 2022, E2 night 2)."""
    if fn == "position":                                   # POSITION('@' IN email) -> CHARINDEX('@', email)
        m = re.fullmatch(r"\s*([\s\S]+?)\s+in\s+([\s\S]+?)\s*", inner, re.I)
        return True, (f"CHARINDEX({m.group(1).strip()}, {m.group(2).strip()})" if m else None)
    if fn == "extract":                                    # EXTRACT(YEAR FROM d) -> DATEPART(YEAR, d)
        m = re.fullmatch(r"\s*(\w+)\s+from\s+([\s\S]+?)\s*", inner, re.I)
        part = (TSQL_PART.get(UNITS.get(m.group(1).lower(), m.group(1).upper())) if m else None)
        return True, (f"DATEPART({part}, {m.group(2).strip()})" if part else None)
    if fn in ("group_concat", "string_agg"):               # -> STRING_AGG(CAST(x AS NVARCHAR(MAX)), ',') WITHIN GROUP (ORDER BY y)
        if fn == "group_concat":
            m = re.fullmatch(r"\s*(distinct\s+)?([\s\S]+?)(?:\s+order\s+by\s+([\s\S]+?))?(?:\s+separator\s+('(?:[^'\\]|\\.|'')*'))?\s*", inner, re.I)
            if not m or len(_args(m.group(2))) != 1:
                return True, None                          # several columns joined: written by hand
            dist, val, order, sep = m.group(1), m.group(2).strip(), m.group(3), m.group(4) or "','"
        else:
            m = re.fullmatch(r"\s*(distinct\s+)?([\s\S]+?)\s*,\s*('(?:[^'\\]|\\.|'')*')(?:\s+order\s+by\s+([\s\S]+?))?\s*", inner, re.I)
            if not m:
                return True, None
            if not m.group(1) and not m.group(4):
                return False, None                         # STRING_AGG(x, ',') is SQL Server's own
            dist, val, order, sep = m.group(1), m.group(2).strip(), m.group(4), m.group(3)
        if dist:
            return True, None                              # STRING_AGG has no DISTINCT: a subquery first, by hand
        val = re.sub(r"^\s*cast\s*\(\s*([\s\S]+?)\s+as\s+(?:text|varchar|nvarchar)(?:\s*\([^()]*\))?\s*\)\s*$", r"\1", val, flags=re.I)
        val = re.sub(r"\s*::\s*(?:text|varchar)\s*$", "", val, flags=re.I)
        within = f" WITHIN GROUP (ORDER BY {order.strip()})" if order else ""
        return True, f"STRING_AGG(CAST({val} AS NVARCHAR(MAX)), {sep}){within}"
    if fn == "convert" and len(args) in (2, 3):
        casts = spec("sqlserver").get("cast_types", {})
        t0, t1 = args[0].strip(), args[1].strip()
        if re.fullmatch(r"(n?varchar|n?char|int|integer|bigint|smallint|tinyint|bit|decimal|numeric|money|date|datetime|datetime2|"
                        r"datetimeoffset|smalldatetime|time|float|real|uniqueidentifier|varbinary|binary)(\s*\(\s*(?:\d+|max)(?:\s*,\s*\d+)?\s*\))?", t0, re.I):
            return False, None                             # CONVERT(type, value [, style]) is SQL Server's own
        ty = re.fullmatch(r"(char|signed|unsigned|decimal|date|datetime|time|binary|double|float|integer|int)(\s*\(\s*\d+(?:\s*,\s*\d+)?\s*\))?(\s+integer)?",
                          t1, re.I)
        if ty and len(args) == 2:                          # MySQL: CONVERT(value, type)
            return True, _cast(t0, ty.group(0), "sqlserver", casts)
        return False, None
    if fn == "timestampdiff" and len(args) == 3:
        unit = _unit(args[0])
        a, b = args[1].strip(), args[2].strip()
        if unit == "DAY" and _is_date(_mask(a), a) == "date" and _is_date(_mask(b), b) == "date":
            return True, f"DATEDIFF(DAY, {a}, {b})"        # two plain dates: the boundaries crossed are the whole days
        if unit in SECONDS_IN:                             # whole units, cut toward zero as MySQL does
            k = SECONDS_IN[unit]
            return True, f"DATEDIFF_BIG(SECOND, {a}, {b})" + (f" / {k}" if k != 1 else "")
        return True, None                                  # whole months / years: by hand (DATEDIFF counts boundaries)
    if fn in ("str_to_date", "to_date") and len(args) == 2:
        fmt = args[1].strip()
        style = spec("sqlserver").get("date_styles", {}).get(fmt[1:-1]) if fmt.startswith("'") else None
        return True, (f"CONVERT(DATE, {args[0].strip()}, {style})" if style else None)
    return False, None


def _cast(value: str, typ: str, fam: str, casts: dict) -> str | None:
    base = re.sub(r"\s+", " ", typ.strip().lower())
    name = re.sub(r"\s*\(.*$", "", base)
    size = re.search(r"\(.*\)", base)
    to = casts.get(base, casts.get(name, name.upper() + (size.group(0) if size else "")))
    if to is None:
        return None
    if "{size}" in to:
        to = to.replace("{size}", size.group(0) if size else "")
    return f"CAST({value} AS {to})"


def rewrite_calls(sql: str, fam: str) -> tuple[str, list[dict]]:
    """Every call this database refuses, rewritten in its own words, innermost first (DATEADD(day, 1, GETDATE()) works out
    GETDATE() before DATEADD). Returns (new text, [{'fn', 'from', 'error', 'evidence', 'new', 'rule'}]) for the outermost
    calls; a call with no safe rewrite keeps its text and has new = None."""
    s = _mask(sql)
    calls = _calls(fam)
    names = "|".join(sorted(set(calls) | {"group_concat", "string_agg", "convert"} | set(spec(fam).get("special", {})), key=len, reverse=True))
    out, pos, found = [], 0, []
    for m in re.finditer(rf"(?<![\w.$])({names})\s*\(", s, re.I):
        if m.start() < pos:
            continue
        a = m.end() - 1
        b = _close(s, a)
        if b <= a:
            continue
        fn = m.group(1).lower()
        inner_raw = sql[a + 1:b]
        inner, sub = rewrite_calls(inner_raw, fam)           # the arguments first
        inner = _regex_rewrites(inner, fam)
        args = _args(inner) if inner.strip() else []
        done, new = _special(fn, args, fam, inner)
        rule = None
        if not done:
            rule = next((r for r in calls.get(fn, []) if len(args) in (r["args"] if isinstance(r["args"], list) else [r["args"]])), None)
            if rule is None:
                continue                                    # this database has it with this many arguments
            tpl = _pick(rule, args)
            new = _render(tpl, args, fam, rule) if tpl else None
            if new is None and rule.get("else"):
                new = _render(rule["else"], args, fam, rule)
        else:
            rule = spec(fam).get("special", {}).get(fn)
            if rule is None:
                continue
        out.append(sql[pos:m.start()])
        out.append(new if new is not None else sql[m.start():a + 1] + inner + ")")
        pos = b + 1
        found.append({"fn": fn, "rule": rule, "evidence": sql[m.start():b + 1], "new": new, "start": m.start(), "end": b + 1})
        found += [{**x, "nested": True} for x in sub]
    out.append(sql[pos:])
    return "".join(out), found


def _one_cast(sql: str) -> str:
    """CAST(CAST(x AS DATE) AS DATE) is CAST(x AS DATE): a rewrite that already casts, inside a CAST the query had, says the same
    thing twice, and MySQL 8's ONLY_FULL_GROUP_BY then sees the SELECT expression and the GROUP BY one as different (error 1055)."""
    while True:
        s = _mask(sql)
        for m in re.finditer(r"(?<![\w.$])CAST\s*\(\s*CAST\s*\(", s, re.I):
            a = s.index("(", m.start())
            b = _close(s, a)
            ia = m.end() - 1
            ib = _close(s, ia)
            if b <= a or ib <= ia:
                continue
            outer_t = re.fullmatch(r"\s*AS\s+(\w+(?:\s*\([^()]*\))?)\s*", s[ib + 1:b], re.I)
            inner_t = re.search(r"\bAS\s+(\w+(?:\s*\([^()]*\))?)\s*$", s[ia + 1:ib], re.I)
            if outer_t and inner_t and outer_t.group(1).replace(" ", "").lower() == inner_t.group(1).replace(" ", "").lower():
                k = m.start() + s[m.start():ia].upper().rfind("CAST")
                sql = sql[:m.start()] + sql[k:ib + 1] + sql[b + 1:]
                break
        else:
            return sql


def _regex_rewrites(text: str, fam: str) -> str:
    """The plain word swaps this database's 'refuses' list rewrites (GETDATE() -> NOW(), CURDATE() -> CURRENT_DATE ...),
    applied inside a call's arguments so the outer rewrite is whole."""
    from app.products.dbaba.sqlbasics import _bare_ident, _refuses

    s = _mask(text)
    edits = []
    for r in _refuses(fam):
        if r.get("to") is None or r.get("after") or (r.get("unless") and re.search(r["unless"], s, re.I)):
            continue
        for m in r["_re"].finditer(s):
            new = _bare_ident(m.group(1)) if r["to"] == "@bare" else m.expand(r["to"])
            if not any(a < m.end() and m.start() < b for a, b, _n in edits):
                edits.append((m.start(), m.end(), new))
    for a, b, new in sorted(edits, reverse=True):
        text = text[:a] + new + text[b:]
    return text


# ---------------------------------------------------------------- what the checker reports
def port(sql: str, s: str, intent: str, F, is_select: bool) -> list:
    from app.products.dbaba.sqlbasics import CHOSEN
    from app.products.dbaba.dbknow import engines as E

    chosen = CHOSEN.get()
    fam = E.syntax_family(chosen)
    out = []
    skip = []
    if fam == "sqlite":                                   # 'NOW() - INTERVAL 7 DAY' is one rewrite, said once
        iv = _sqlite_intervals(sql, s, E.label(chosen), F)
        out += iv
        skip = [(e[0], e[1]) for _f, edits in iv for e in edits]
    if fam == "sqlserver":                                # d - INTERVAL 7 DAY is one DATEADD, said once
        iv = _dateadd_intervals(sql, s, E.label(chosen), F)
        out += iv
        skip = [(e[0], e[1]) for _f, edits in iv for e in edits]
    if fam:
        out += _foreign_calls(sql, fam, E.label(chosen), F, skip)
        if fam == "sqlserver":
            out += _limit_rows(sql, s, E.label(chosen), F)
        else:
            out += _top_rows(sql, s, fam, E.label(chosen), F)
        if fam not in ("sqlite", "sqlserver"):
            out += _intervals(sql, s, fam, E.label(chosen), F)
        out += _casts(sql, s, fam, E.label(chosen), F)
        out += _engine_syntax(sql, s, chosen, E.label(chosen), F)
    out += _date_math(sql, s, fam, E.label(chosen) if fam else "", F)
    out += _power(sql, s, fam, F)
    if fam == "sqlite":                                   # E1 night 2: values compared across types, dates of two shapes
        out += _sqlite_type_compare(sql, s, E.label(chosen), F)
        out += _sqlite_date_shapes(sql, s, E.label(chosen), F)
    merged: dict = {}                                     # YEAR(d) in SELECT and in GROUP BY: one finding, both rewritten
    for f, edits in out:
        key = (f.kind, f.topic, f.evidence)
        if key in merged:
            merged[key][1].extend(e for e in edits if e not in merged[key][1])
        else:
            merged[key] = (f, list(edits))
    return list(merged.values())


def _engine_syntax(sql: str, s: str, eid: str, name: str, F) -> list:
    """Night 15: syntax one engine refuses though its family accepts it (the engine's own 'syntax_refused' facts; MariaDB has
    LAG/LEAD with a default and WITH in front of UPDATE / DELETE / INSERT; MySQL 8 WITH in front of INSERT / REPLACE). The detection
    and the rewrite are general."""
    try:
        facts = dialect(eid).get("syntax_refused") or {}
    except FileNotFoundError:
        return []
    out = []
    if "lag_default" in facts:
        r = facts["lag_default"]
        for m in re.finditer(r"\b(lag|lead)\s*\(", s, re.I):
            op = m.end() - 1
            cl = _close(s, op)
            if cl < 0:
                continue
            args = _args(sql[op + 1:cl])
            if len(args) != 3:
                continue
            om = re.match(r"\s*over\s*(\(|[A-Za-z_]\w*)", s[cl + 1:], re.I)
            if not om:
                continue
            end = (_close(s, cl + 1 + om.end() - 1) + 1) if om.group(1) == "(" else cl + 1 + om.end()
            fn = m.group(1).upper()
            over = sql[cl + 1:end].strip()
            new = f"COALESCE({fn}({args[0].strip()}, {args[1].strip()}) {over}, {args[2].strip()})"
            ev = re.sub(r"\s+", " ", sql[m.start():end])[:90]
            out.append((F("error", "dialect", f"{name} has no default argument in {fn}()", f"{name} mein {fn}() ka default argument nahi",
                          ev, f"{name} refuses it ({r['error']}). {r['says_en']} Write the default outside: {new}. It is the same except "
                          f"when the earlier row exists and its value is itself NULL (COALESCE turns that into the default too).",
                          f"{name} ise mana karta hai ({r['error']}). {r['says_hi']} Default bahar likho: {new}. Farak sirf tab jab "
                          f"pichhli row hai par uski value khud NULL hai (COALESCE use bhi default bana deta hai)."),
                        [(m.start(), end, new)]))
    if "cte_before_change" in facts and re.match(r"\s*with\b", s, re.I):
        from app.products.dbaba import sqlblocks

        ctes, main_at = sqlblocks._ctes(s)
        km = re.match(r"\s*(update|delete|insert|replace)\b", s[main_at:], re.I)
        if ctes and km:
            r = facts["cte_before_change"]
            defs = sql[re.match(r"\s*with\s+", s, re.I).end():main_at].strip().rstrip(",").strip()
            lead = sql[:re.match(r"\s*", s).end()]
            body = sql[main_at:].strip()
            bs = s[main_at:].strip()
            names = [c["name"] for c in ctes]
            new = None
            verb = km.group(1).lower()
            if r.get("verbs") and verb not in r["verbs"]:
                return out                               # MySQL 8: WITH in front of UPDATE / DELETE is fine there
            if verb in ("insert", "replace"):
                sm = re.search(r"\bselect\b", bs, re.I)
                if sm and C_depth(bs, sm.start()) == 0 and not re.search(r"\bvalues\b", bs[:sm.start()], re.I):
                    new = lead + body[:sm.start()] + "WITH " + defs + "\n" + body[sm.start():]
            else:
                subs = []
                for m in re.finditer(r"\(\s*select\b", bs, re.I):
                    cl = _close(bs, m.start())
                    inner = bs[m.start():cl]
                    if any(re.search(rf"\b(from|join)\s+[`\"]?{re.escape(n)}[`\"]?(?![\w$])", inner, re.I) for n in names):
                        if not any(a <= m.start() < b for a, b in subs):
                            subs.append((m.start(), cl))
                outside = list(bs)
                for a, b in subs:
                    outside[a:b] = " " * (b - a)
                outside = "".join(outside)
                if subs and not any(re.search(rf"\b(from|join|update|using)\s+[`\"]?{re.escape(n)}[`\"]?(?![\w$])", outside, re.I)
                                    or re.search(rf",\s*[`\"]?{re.escape(n)}[`\"]?(?![\w$])", outside, re.I) for n in names):
                    text = body
                    for a, _b in sorted(subs, reverse=True):
                        text = text[:a + 1] + "WITH " + defs + " " + text[a + 1:].lstrip()
                    new = lead + text
            ev = re.sub(r"\s+", " ", sql[:main_at].strip())[:60] + " " + km.group(1).upper() + " ..."
            out.append((F("error", "dialect", f"{name} doesn't take WITH in front of {km.group(1).upper()}",
                          f"{name} {km.group(1).upper()} ke aage WITH nahi leta", ev,
                          f"{name} refuses it ({r['error']}). {r['says_en']}" + (" The rewrite does exactly that; the rows changed are the "
                                                                                 "same." if new else " Here the CTE is used outside a "
                                                                                 "subquery: write it as a derived table there."),
                          f"{name} ise mana karta hai ({r['error']}). {r['says_hi']}" + (" Rewrite yahi karta hai; wahi rows badalti hain."
                                                                                         if new else "")),
                        [(0, len(sql), new)] if new else []))
    return out


def C_depth(s: str, i: int) -> int:
    from app.products.dbaba.sqlcorrect import _depths

    return _depths(s)[i] if i < len(s) else 0


def _foreign_calls(sql: str, fam: str, name: str, F, skip=()) -> list:
    _new, found = rewrite_calls(sql, fam)
    out = []
    for c in found:
        if any(a <= c["start"] and c["end"] <= b for a, b in skip):
            continue                                       # already rewritten as part of a wider expression
        r = c["rule"]
        fn = c["fn"].upper()
        ev = re.sub(r"\s+", " ", c["evidence"]).strip()[:90]
        where = r.get("from", "another database")
        if c["new"] is not None:
            fen = f"{r.get('fix_en', 'Write it in ' + name + ' words')} Here: {ev} -> {c['new']}."
            fhi = f"{r.get('fix_hi', name + ' ke shabdon mein likho.')} Yahan: {ev} -> {c['new']}."
        else:
            fen, fhi = r.get("manual_en", r.get("fix_en", "")), r.get("manual_hi", r.get("fix_hi", ""))
        ten = r["title_en"].replace("{db}", name) if r.get("title_en") else f"{name} has no {fn}() (that's {where})"
        thi = r["title_hi"].replace("{db}", name) if r.get("title_hi") else f"{name} mein {fn}() nahi hota (wo {where} ka hai)"
        span = (c["start"], c["end"], c["new"])
        if c["new"] is not None and not c.get("nested"):
            span = _inside_cast(sql, *span)
        out.append((F("error", "dialect", ten, thi, ev,
                      f"{name} refuses it ({r['error']}). " + fen, f"{name} ise mana karta hai ({r['error']}). " + fhi),
                    [span] if c["new"] is not None and not c.get("nested") else []))
    return out


def _inside_cast(sql: str, a: int, b: int, new: str) -> tuple[int, int, str]:
    """A rewrite that is itself CAST(... AS DATE), sitting inside the query's own CAST(... AS DATE), replaces both: one cast,
    written the same way in SELECT and GROUP BY, so MySQL 8's ONLY_FULL_GROUP_BY sees one expression."""
    s = _mask(sql)
    m = re.search(r"(?<![\w.$])CAST\s*\(\s*$", s[:a], re.I)
    if not m:
        return a, b, new
    o = s.index("(", m.start())
    e = _close(s, o)
    if e < b:
        return a, b, new
    wrapped = sql[m.start():a] + new + sql[b:e + 1]
    one = _one_cast(wrapped)
    return (m.start(), e + 1, one) if one != wrapped else (a, b, new)


def _stmt_end(sql: str, s: str, a: int) -> int:
    """Where the statement (or the parenthesised subquery) that starts at a ends: before its closing ')' or a trailing ';'."""
    depth = 0
    for k in range(a, len(s)):
        ch = s[k]
        if ch == "(":
            depth += 1
        elif ch == ")":
            if depth == 0:
                return k
            depth -= 1
        elif ch == ";" and depth == 0:
            return k
    return len(sql.rstrip())


def _top_rows(sql: str, s: str, fam: str, name: str, F) -> list:
    """SQL Server's TOP n and Oracle's ROWNUM <= n: in MySQL/MariaDB/PostgreSQL words, LIMIT n at the end of that SELECT."""
    sp = spec(fam).get("rows", {})
    out = []
    for m in re.finditer(r"\bselect\s+(distinct\s+)?(top\s*(?:\(\s*(\d+)\s*\)|(\d+))(\s+percent)?(\s+with\s+ties)?\s+)", s, re.I):
        n = m.group(3) or m.group(4)
        end = _stmt_end(sql, s, m.end())
        body = s[m.end():end]
        can = not (m.group(5) or m.group(6)) and not re.search(r"\blimit\b|\bfetch\s+(first|next)\b|\bunion\b|\bintersect\b|\bexcept\b",
                                                                re.sub(r"\([^()]*\)", "", body), re.I)
        ev = re.sub(r"\s+", " ", sql[m.start():m.end()]).strip()
        tail = sql[:end].rstrip()
        edits = [(m.start(2), m.end(2), ""), (len(tail), len(tail), f"\nLIMIT {n}")] if can else []
        new = (re.sub(r"\s+", " ", (sql[:m.start(2)] + sql[m.end(2):end]).strip())[:60] + f" ... LIMIT {n}") if can else ""
        out.append((F("error", "dialect", f"{name} has no TOP n (that's SQL Server)", f"{name} mein TOP n nahi hota (wo SQL Server ka hai)", ev,
                      f"{name} refuses it ({sp.get('top_error', 'a syntax error')}). " + (
                          f"Take TOP {n} out and end that SELECT with LIMIT {n} (after its ORDER BY): same rows. " if can else
                          "Take TOP out and end the query with ORDER BY ... LIMIT n" + (
                              " (TOP n PERCENT / WITH TIES have no LIMIT twin: count the rows first, or rank with RANK() and keep "
                              "rank <= n for ties)." if (m.group(5) or m.group(6)) else ".")),
                      f"{name} ise mana karta hai. TOP {n} hatao aur us SELECT ke aakhir mein (ORDER BY ke baad) LIMIT {n} likho."),
                    edits))
        del new
    w = re.search(r"\bwhere\s+(rownum\s*(<=|<|=)\s*(\d+))\s*(and\b\s*)?|\band\s+(rownum\s*(<=|<|=)\s*(\d+))\b", s, re.I)
    if w:
        op, k = (w.group(2), w.group(3)) if w.group(1) else (w.group(6), w.group(7))
        n = int(k) - 1 if op == "<" else (1 if op == "=" and k == "1" else int(k) if op == "<=" else None)
        end = _stmt_end(sql, s, w.start())
        flat = re.sub(r"\([^()]*\)", "", s[w.start():end])
        can = n is not None and not re.search(r"\blimit\b|\bunion\b", flat, re.I)
        if w.group(1):
            cut = (w.start(1), w.end()) if w.group(4) else (w.start(), w.end(1))
        else:
            cut = (w.start(), w.end())
        a0 = cut[0]
        while not w.group(4) and a0 > 0 and sql[a0 - 1] in " \t":
            a0 -= 1                                        # no space left hanging where the condition was
        cut = (a0, cut[1])
        tail = sql[:end].rstrip()
        edits = [(cut[0], cut[1], ""), (len(tail), len(tail), f"\nLIMIT {n}")] if can else []
        ordered = bool(re.search(r"\border\s+by\b", flat, re.I))
        out.append((F("error", "dialect", f"{name} has no ROWNUM (that's Oracle)", f"{name} mein ROWNUM nahi hota (wo Oracle ka hai)",
                      re.sub(r"\s+", " ", sql[w.start():w.end()]).strip(),
                      f"{name} refuses it ({sp.get('rownum_error', 'unknown column rownum')}). "
                      + (f"End the SELECT with LIMIT {n} instead. " if can else "End the SELECT with LIMIT n instead. ")
                      + ("Note: Oracle numbers rows BEFORE its ORDER BY, so ROWNUM <= n there took n arbitrary rows and then sorted "
                         "them; LIMIT takes the first n after the sort, which is what a 'top n' query means." if ordered else ""),
                      f"{name} ise mana karta hai. Iski jagah SELECT ke aakhir mein LIMIT {n if n is not None else 'n'} likho."),
                    edits))
    return out


CLOCK_TSQL = {"now": "GETDATE()", "sysdate": "GETDATE()", "current_timestamp": "GETDATE()", "localtimestamp": "GETDATE()",
              "getdate": "GETDATE()", "curdate": "CAST(GETDATE() AS DATE)", "current_date": "CAST(GETDATE() AS DATE)"}


def _tsql_base(raw: str) -> str:
    """The date being moved, in SQL Server's words: NOW() -> GETDATE(), DATE '2024-01-05' -> CAST('2024-01-05' AS DATE)."""
    w = re.fullmatch(r"(\w+)\s*(?:\(\s*\))?", raw.strip())
    if w and w.group(1).lower() in CLOCK_TSQL:
        return CLOCK_TSQL[w.group(1).lower()]
    lit = re.fullmatch(r"(date|timestamp)\s*('[^']*')", raw.strip(), re.I)
    if lit:
        return f"CAST({lit.group(2)} AS {'DATE' if lit.group(1).lower() == 'date' else 'DATETIME2'})"
    return rewrite_calls(raw.strip(), "sqlserver")[0]


def _dateadd_intervals(sql: str, s: str, name: str, F) -> list:
    """d + INTERVAL 7 DAY (MySQL) / d - INTERVAL '7 days' (PostgreSQL): SQL Server has no INTERVAL (lab: Msg 102 near '7' /
    Msg 207 Invalid column name 'INTERVAL'); it moves a date with DATEADD(unit, amount, date)."""
    out = []
    calls = [(c.start(), _close(s, c.end() - 1)) for c in re.finditer(r"\b(?:date_add|date_sub|adddate|subdate)\s*\(", s, re.I)]
    covered = []
    pat = (rf"({OPER})\s*([-+])\s*interval\s+(?:(\d+|\([^()]*\)|'\s*\d+\s*')\s+{UNIT_WORD}\b|'\s*(\d+)\s*{UNIT_WORD}\s*')")
    t = s
    for q in re.finditer(r"\binterval\s+'[^']*'", sql, re.I):
        if s[q.start()] == sql[q.start()]:
            t = t[:q.start()] + sql[q.start():q.end()] + t[q.end():]
    for m in re.finditer(pat, t, re.I):
        if any(a < m.start() < b for a, b in calls):
            continue
        a_raw, sign = sql[m.start(1):m.end(1)].strip(), m.group(2)
        if m.group(3) is not None:
            amount, unit = sql[m.start(3):m.end(3)].strip().strip("'").strip(), UNITS[m.group(4).lower()]
        else:
            amount, unit = m.group(5), UNITS[m.group(6).lower()]
        n = negate(amount) if sign == "-" else amount.strip()
        new = f"DATEADD({unit}, {n}, {_tsql_base(a_raw)})"
        ev = re.sub(r"\s+", " ", sql[m.start():m.end()]).strip()
        covered.append((m.start(), m.end()))
        out.append((F("error", "dialect", f"{name} has no INTERVAL", f"{name} mein INTERVAL nahi hota", ev,
                      f"{name} refuses it ({spec('sqlserver').get('interval', {}).get('error', 'a syntax error')}). It moves a date with "
                      f"DATEADD(unit, amount, date): {ev} -> {new}."
                      + (" A month past the 31st lands on the month's last day, as on MySQL (lab: DATEADD(MONTH, 1, '2024-01-31') = "
                         "2024-02-29)." if unit in ("MONTH", "QUARTER", "YEAR") else ""),
                      f"{name} ise mana karta hai. DATEADD(unit, amount, date) likho: {ev} -> {new}."),
                    [(m.start(), m.end(), new)]))
    for m in re.finditer(r"\binterval\b", s, re.I):
        if any(a <= m.start() < b for a, b in covered + calls):
            continue
        out.append((F("error", "dialect", f"{name} has no INTERVAL", f"{name} mein INTERVAL nahi hota", sql[m.start():m.start() + 30].strip(),
                      f"{name} refuses it. Move a date with DATEADD(DAY, 7, d) / DATEADD(MONTH, -1, d) instead.",
                      f"{name} ise mana karta hai. DATEADD(DAY, 7, d) jaisa likho."), []))
        break
    return out


def _owner_select(s: str, at: int) -> re.Match | None:
    """The SELECT at the same depth that the clause at `at` belongs to."""
    d = C_depth(s, at)
    best = None
    for m in re.finditer(r"\bselect\b", s[:at], re.I):
        if C_depth(s, m.start()) == d:
            best = m
    return best


def _limit_rows(sql: str, s: str, name: str, F) -> list:
    """LIMIT n (MySQL/PostgreSQL/SQLite) on SQL Server: refused (Msg 102 near 'LIMIT'). LIMIT n -> TOP (n) after SELECT;
    LIMIT n OFFSET m / LIMIT m, n -> OFFSET m ROWS FETCH NEXT n ROWS ONLY, which needs an ORDER BY (lab: Msg 102 without it)."""
    out = []
    err = spec("sqlserver").get("rows", {}).get("limit_error", "a syntax error")
    for m in re.finditer(r"\blimit\s+(\d+|@\w+)(?:\s*,\s*(\d+|@\w+)|\s+offset\s+(\d+|@\w+))?", s, re.I):
        sel = _owner_select(s, m.start())
        stmt_start = s.rfind(";", 0, m.start()) + 1
        lead = re.match(r"\s*(\w+)", s[stmt_start:])
        if lead and lead.group(1).lower() in ("update", "delete"):
            continue                                       # UPDATE/DELETE ... LIMIT: its own entry (limit_change)
        ev = re.sub(r"\s+", " ", sql[m.start():m.end()]).strip()
        if m.group(2):
            off, n = m.group(1), m.group(2)
        else:
            n, off = m.group(1), m.group(3)
        d = C_depth(s, m.start())
        body = s[sel.end():m.start()] if sel else ""
        flat = re.sub(r"\([^()]*\)", "", body)
        while re.search(r"\([^()]*\)", flat):
            flat = re.sub(r"\([^()]*\)", "", flat)
        edits, how = [], ""
        if sel and not re.search(r"\b(union|intersect|except)\b", flat, re.I) and C_depth(s, sel.start()) == d:
            cut = m.start()
            while cut > 0 and sql[cut - 1] in " \t\n":
                cut -= 1
            if off is None:
                dist = re.match(r"\s+distinct\b", s[sel.end():], re.I)
                at = sel.end() + (dist.end() if dist else 0)
                top = n if n.startswith("@") else n
                edits = [(at, at, f" TOP ({top})"), (cut, m.end(), "")]
                how = f"TOP ({n}) right after SELECT takes the same rows"
            else:
                ordered = bool(re.search(r"\border\s+by\b", flat, re.I))
                fetch = ("" if ordered else " ORDER BY (SELECT NULL)") + f" OFFSET {off} ROWS FETCH NEXT {n} ROWS ONLY"
                edits = [(cut, m.end(), fetch)]
                how = (f"OFFSET {off} ROWS FETCH NEXT {n} ROWS ONLY after the ORDER BY skips {off} rows and takes {n}"
                       + ("" if ordered else "; it needs an ORDER BY, so ORDER BY (SELECT NULL) keeps no order: sort by a column "
                                             "if the page must be the same each time"))
        out.append((F("error", "dialect", f"{name} has no LIMIT", f"{name} mein LIMIT nahi hota", ev,
                      f"{name} refuses it ({err}). " + (f"{how}." if how else
                                                        "Take a page with TOP (n) after SELECT, or ORDER BY ... OFFSET m ROWS FETCH NEXT n ROWS ONLY."),
                      f"{name} ise mana karta hai. " + (f"SELECT TOP ({n}) likho." if off is None else
                                                        f"ORDER BY ... OFFSET {off} ROWS FETCH NEXT {n} ROWS ONLY likho.")),
                    edits))
    return out


def _intervals(sql: str, s: str, fam: str, name: str, F) -> list:
    """An interval in the other engine's words: MySQL's INTERVAL 7 DAY on PostgreSQL (refused), PostgreSQL's INTERVAL '7 days'
    on MySQL/MariaDB (refused), and PostgreSQL's INTERVAL '2' WEEK / QUARTER, which it reads as 2 SECONDS (silently)."""
    iv = spec(fam).get("interval", {})
    out = []
    if fam == "postgresql":
        calls = [(c.start(), _close(s, c.end() - 1)) for c in re.finditer(r"\b(?:date_add|date_sub|adddate|subdate)\s*\(", s, re.I)]
        for m in re.finditer(r"\binterval\s+(\d+|\([^()]*\))\s+" + UNIT_WORD + r"\b", s, re.I):
            if any(a < m.start() < b for a, b in calls):
                continue                                   # inside DATE_ADD(...): rewritten with its call
            new = interval(fam, sql[m.start(1):m.end(1)], UNITS[m.group(2).lower()])
            out.append((F("error", "dialect", f"{name} has no INTERVAL n {m.group(2).upper()} (that's MySQL/MariaDB)",
                          f"{name} mein INTERVAL n {m.group(2).upper()} nahi hota", sql[m.start():m.end()],
                          f"{name} refuses it ({iv.get('error', 'a syntax error')}): the amount must be in quotes. Here: "
                          f"{sql[m.start():m.end()]} -> {new} (INTERVAL '7' DAY runs on MySQL/MariaDB too).",
                          f"{name} ise mana karta hai: amount quotes mein chahiye. Yahan: {sql[m.start():m.end()]} -> {new}."),
                        [(m.start(), m.end(), new)]))
        for m in re.finditer(r"\binterval\s+'\s*(\d+)\s*'\s+(week|quarter)s?\b", sql, re.I):
            new = interval(fam, m.group(1), m.group(2).upper())
            unit = m.group(2).upper()
            # in a SELECT list the word after '2' is taken as the column's NAME: INTERVAL '2' alone is 2 seconds (silently);
            # anywhere else (WHERE, inside CAST, before AS) it is a syntax error
            alias = bool(re.match(r"\s*(,|from\b|$)", sql[m.end():], re.I)) and not re.search(r"\bas\s*$", sql[:m.start()], re.I)
            kind = "wrong" if alias else "error"
            out.append((F(kind, "interval_unit",
                          f"INTERVAL '{m.group(1)}' {unit} is {m.group(1)} SECONDS on {name} (and {unit} becomes the column's name)" if alias
                          else f"{name} has no INTERVAL '<n>' {unit}",
                          f"{name} pe INTERVAL '{m.group(1)}' {unit} sirf {m.group(1)} SECOND hai" if alias else
                          f"{name} mein INTERVAL '<n>' {unit} nahi hota", sql[m.start():m.end()],
                          f"{name}'s INTERVAL '<n>' <unit> form knows YEAR, MONTH, DAY, HOUR, MINUTE and SECOND, not {unit}. "
                          + (f"In a SELECT list it reads INTERVAL '{m.group(1)}' as {m.group(1)} seconds and takes {unit} as the column's name "
                             f"(lab: 2024-01-31 + INTERVAL '2' WEEK gave 2024-01-31 00:00:02, in a column called week), with no error. "
                             if alias else "Anywhere else it stops with 42601 (syntax error at or near the unit). ")
                          + f"Write it in days or months: {new} (this runs on MySQL/MariaDB too).",
                          f"{name} {unit} nahi samajhta" + (": SELECT mein '2' ko 2 second aur unit ko column ka naam maan leta hai, bina error. "
                                                             if alias else ": syntax error. ") + f"Din ya mahine mein likho: {new}."),
                        [(m.start(), m.end(), new)]))
    else:
        for m in re.finditer(r"\binterval\s+'\s*(\d+)\s*" + UNIT_WORD + r"\s*'", sql, re.I):
            new = interval(fam, m.group(1), UNITS[m.group(2).lower()])
            out.append((F("error", "dialect", f"{name} has no INTERVAL '{m.group(1)} {m.group(2)}s' (that's PostgreSQL)",
                          f"{name} mein INTERVAL '{m.group(1)} {m.group(2)}s' nahi hota", sql[m.start():m.end()],
                          f"{name} refuses it ({iv.get('error', 'a syntax error')}): the number and the unit are separate words there. "
                          f"Here: {sql[m.start():m.end()]} -> {new}.",
                          f"{name} ise mana karta hai: number aur unit alag likhe jaate hain. Yahan: {sql[m.start():m.end()]} -> {new}."),
                        [(m.start(), m.end(), new)]))
    return out


def _casts(sql: str, s: str, fam: str, name: str, F) -> list:
    """CAST(x AS <type>) with a type name this database doesn't have (TEXT / BIGINT / TIMESTAMP on MySQL/MariaDB, SIGNED /
    DATETIME on PostgreSQL), and CAST(x AS CHAR) on PostgreSQL, which is CHAR(1): it silently keeps the first character."""
    casts = spec(fam).get("cast_types", {})
    refused = spec(fam).get("cast_refused", [])
    out = []
    for m in re.finditer(r"\bcast\s*\(", s, re.I):
        a = m.end() - 1
        b = _close(s, a)
        am = None
        for am in re.finditer(r"\s+as\s+", s[a + 1:b], re.I):
            pass
        if am is None:
            continue
        t0 = a + 1 + am.end()
        typ = re.sub(r"\s+", " ", sql[t0:b].strip()).lower()
        base = re.sub(r"\s*\(.*$", "", typ)
        if fam == "sqlite" and base in ("date", "datetime", "timestamp", "datetime2"):
            inner = sql[a + 1:a + 1 + am.start()].strip()
            fn = "date" if base == "date" else "datetime"
            out.append((F("wrong", "cast_date", f"CAST(... AS {base.upper()}) gives only the year on {name}",
                          f"{name} pe CAST(... AS {base.upper()}) sirf saal deta hai", re.sub(r"\s+", " ", sql[m.start():b + 1])[:90],
                          f"{name} has no date type: a {base.upper()} cast is read as a number, so only the leading digits stay "
                          f"(lab: CAST('2024-01-05' AS DATE) gave 2024), with no error. {fn}(x) gives the "
                          + ("YYYY-MM-DD text." if fn == "date" else "YYYY-MM-DD HH:MM:SS text.") + f" Here: {fn}({inner}).",
                          f"{name} mein date type nahi: cast number ban jaata hai aur sirf saal bachta hai (lab: 2024), bina error. "
                          f"{fn}({inner}) likho."),
                        [(m.start(), b + 1, f"{fn}({inner})")]))
            continue
        if fam == "postgresql" and typ == "char":
            out.append((F("wrong", "cast_char", f"CAST(... AS CHAR) keeps only the first character on {name}",
                          f"{name} pe CAST(... AS CHAR) sirf pehla akshar rakhta hai", re.sub(r"\s+", " ", sql[m.start():b + 1])[:90],
                          f"On {name} CHAR with no length is CHAR(1), so CAST(order_date AS CHAR) gave '2' in the lab (MySQL/MariaDB give "
                          f"the whole text). Cast to VARCHAR (or TEXT) for the whole value.",
                          f"{name} pe bina length ka CHAR, CHAR(1) hai: lab mein '2' aaya. Poori value ke liye VARCHAR likho."),
                        [(t0, b, "VARCHAR")]))
            continue
        silent = spec(fam).get("cast_silent", {})
        if typ in silent and "(" not in typ:
            to = silent[typ]["to"]
            out.append((F("wrong", "cast_size", f"CAST(... AS {typ.upper()}) is not what it looks like on {name}",
                          f"{name} pe CAST(... AS {typ.upper()}) alag kaam karta hai", re.sub(r"\s+", " ", sql[m.start():b + 1])[:90],
                          f"On {name} it runs with no error but {silent[typ]['lab']}. Write CAST(... AS {to}).",
                          f"{name} pe ye bina error chalta hai par value badal jaati hai. CAST(... AS {to}) likho."),
                        [(t0, b, to)]))
            continue
        if base in refused or typ in refused:
            to = casts.get(typ, casts.get(base))
            new = (to.replace("{size}", re.search(r"\(.*\)", typ).group(0) if "(" in typ else "") if to else None)
            out.append((F("error", "dialect", f"{name} can't CAST to {typ.upper()}", f"{name} {typ.upper()} mein CAST nahi karta",
                          re.sub(r"\s+", " ", sql[m.start():b + 1])[:90],
                          f"{name} refuses it ({spec(fam).get('cast_error', 'a syntax error')}). "
                          + (f"Its word for that type is {new}: CAST(... AS {new})." if new else
                             spec(fam).get("cast_manual_en", "Use one of its own cast types.")),
                          f"{name} ise mana karta hai. " + (f"Iska type {new} hai: CAST(... AS {new})." if new else "Iske apne cast type likho.")),
                        [(t0, b, new)] if new else []))
    return out


def _is_date(op: str, sql_op: str) -> str | None:
    """'date' / 'time' when the operand plainly holds a date (a date-named column, CURRENT_DATE, DATE '...', CAST(.. AS DATE))
    or a date and time (a *_at column, NOW()), else None. Read from the text only: a column's name is a strong hint, not a
    proof (the checker says so)."""
    o = op.strip()
    if re.fullmatch(r"(?:current_date|curdate\s*\(\s*\)|date\s*'[^']*'|cast\s*\([\s\S]+\bas\s+date\s*\)|date\s*\([\s\S]+\))", o, re.I):
        return "date"
    if re.fullmatch(r"(?:now\s*\(\s*\)|current_timestamp(?:\s*\(\s*\))?|sysdate\s*\(\s*\)|localtimestamp)", o, re.I):
        return "time"
    if re.fullmatch(r"[A-Za-z_][\w$]*(?:\.[A-Za-z_][\w$]*)?", o):
        col = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", o.split(".")[-1])   # DisbursedOn / movedAt read like disbursed_on
        if DATE_NAME.search(col):
            return "date"
        if TIME_NAME.search(col):
            return "time"
    return None


def _date_math(sql: str, s: str, fam: str | None, name: str, F) -> list:
    """date - date and date +/- a number: PostgreSQL gives days and a date; MySQL/MariaDB turn both dates into numbers
    (2024-02-03 -> 20240203) and subtract those, silently (lab: 9 days came out as 78; 2024-03-01 - 1 as 20240300)."""
    if fam == "postgresql":
        return []
    if fam == "sqlite":
        return _sqlite_date_math(sql, s, name, F)
    if fam == "sqlserver":
        return _tsql_date_math(sql, s, name, F)
    out = []
    for m in re.finditer(rf"({OPER})\s*([-+])\s*({OPER})", s, re.I):
        before = s[:m.start()].rstrip()
        after = s[m.end():].lstrip()
        if before.endswith(("*", "/", "%", "-", "+", "^")) or after.startswith(("*", "/", "(")) or \
                re.search(r"\binterval\s*$", before, re.I) or re.match(r"interval\b", after, re.I):
            continue
        a_raw, op, b_raw = sql[m.start(1):m.end(1)], m.group(2), sql[m.start(3):m.end(3)]
        if re.match(r"interval\b", b_raw, re.I) or re.fullmatch(r"(?:date|interval)", a_raw.strip(), re.I):
            continue
        ka, kb = _is_date(m.group(1), a_raw), _is_date(m.group(3), b_raw)
        num = re.fullmatch(r"\d+", b_raw.strip())
        if ka == "date" and kb == "date" and op == "-":
            new = f"DATEDIFF({a_raw.strip()}, {b_raw.strip()})"
            title, what = "date - date is not a number of days on MySQL/MariaDB", "days between the two dates"
        elif ka == "date" and num:
            new = f"{a_raw.strip()} {op} INTERVAL {b_raw.strip()} DAY"
            title, what = f"date {op} {b_raw.strip()} is not a date on MySQL/MariaDB", f"the date {b_raw.strip()} day(s) {'later' if op == '+' else 'earlier'}"
        elif ka and kb and op == "-" and "time" in (ka, kb):
            new = None
            title, what = "date/time - date/time is not a duration on MySQL/MariaDB", "the time between them"
        else:
            continue
        ev = re.sub(r"\s+", " ", sql[m.start():m.end()]).strip()
        why = ("both dates are read as numbers (2024-02-03 -> 20240203) and subtracted: 9 days came out as 78 in the lab"
               if op == "-" and kb else "the date is read as a number (2024-03-01 -> 20240301) and the 1 is subtracted: 20240300 in the lab")
        if fam is None:
            out.append((F("check", "date_math", title, "MySQL/MariaDB pe date ka hisaab number jaisa hota hai", ev,
                          f"On PostgreSQL {ev} gives {what}. On MySQL/MariaDB {why}, with no error. There write "
                          + (f"{new}." if new else "TIMESTAMPDIFF(MINUTE, start, end) (or SECOND / HOUR) for the time between them.")
                          + " Tell me the database and I'll write it for that one.",
                          f"PostgreSQL pe {ev} sahi deta hai; MySQL/MariaDB pe dates number ban jaati hain aur galat number aata hai, "
                          f"bina error. Wahan {new or 'TIMESTAMPDIFF(MINUTE, start, end)'} likho."),
                        []))
            continue
        out.append((F("wrong" if new else "check", "date_math", title, "MySQL/MariaDB pe date ka hisaab number jaisa hota hai", ev,
                      f"On {name} {why}, with no error. " + (f"For {what} write {new}." if new else
                                                              "For the time between them write TIMESTAMPDIFF(MINUTE, start, end) "
                                                              "(or SECOND / HOUR / DAY): the unit is yours to choose."),
                      f"{name} pe dates number ban jaati hain aur galat number aata hai, bina error. "
                      + (f"Sahi: {new}." if new else "TIMESTAMPDIFF(MINUTE, start, end) likho.")),
                    [(m.start(), m.end(), new)] if new else []))
    return out


def _tsql_date_math(sql: str, s: str, name: str, F) -> list:
    """date - date and date +/- n on SQL Server: on DATE values refused (lab: Msg 8117 / Msg 206); on DATETIME, n is days and
    datetime - datetime gives a 1900 date, silently."""
    out = []
    for m in re.finditer(rf"({OPER})\s*([-+])\s*({OPER})", s, re.I):
        before = s[:m.start()].rstrip()
        after = s[m.end():].lstrip()
        if before.endswith(("*", "/", "%", "-", "+", "^")) or after.startswith(("*", "/", "(")) or \
                re.search(r"\binterval\s*$", before, re.I) or re.match(r"interval\b", after, re.I):
            continue
        a_raw, op, b_raw = sql[m.start(1):m.end(1)].strip(), m.group(2), sql[m.start(3):m.end(3)].strip()
        if re.match(r"interval\b", b_raw, re.I) or re.fullmatch(r"(?:date|interval)", a_raw, re.I):
            continue
        ka, kb = _is_date(m.group(1), a_raw), _is_date(m.group(3), b_raw)
        num = re.fullmatch(r"\d+", b_raw)
        if ka and kb and op == "-":
            unit = "DAY" if ka == kb == "date" else "MINUTE"
            new = f"DATEDIFF({unit}, {_tsql_base(b_raw)}, {_tsql_base(a_raw)})"
            title = f"date - date is not a number of days on {name}"
            why = ("on DATE columns it is refused (Msg 8117: Operand data type date is invalid for subtract operator); on DATETIME it "
                   "runs and gives a date in 1900 (lab: 9 days came out as 1900-01-10), with no error")
            tip = "" if unit == "DAY" else " (MINUTE here: change the unit to the one you need; DATEDIFF counts the boundaries crossed)"
        elif ka == "date" and num:
            new = f"DATEADD(DAY, {b_raw if op == '+' else '-' + b_raw}, {_tsql_base(a_raw)})"
            title = f"date {op} {b_raw} doesn't work on DATE values on {name}"
            why = "on DATE columns it is refused (Msg 206: Operand type clash: date is incompatible with int)"
            tip = ""
        else:
            continue
        ev = re.sub(r"\s+", " ", sql[m.start():m.end()]).strip()
        out.append((F("error", "date_math", title, f"{name} pe date ka hisaab DATEADD / DATEDIFF se hota hai", ev,
                      f"On {name} {why}. Write {new}{tip}.",
                      f"{name} pe date mein seedha jodna/ghatana nahi chalta. {new} likho."),
                    [(m.start(), m.end(), new)]))
    return out


DATE_LIT = re.compile(r"'(\d{4}-\d{2}-\d{2})( \d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?)?'")
NOW_WORDS = re.compile(r"(?:now\s*\(\s*\)|current_timestamp(?:\s*\(\s*\))?|getdate\s*\(\s*\)|sysdate(?:\s*\(\s*\))?|localtimestamp|"
                       r"curdate\s*\(\s*\)|current_date(?:\s*\(\s*\))?)", re.I)


def _sqlite_kind(raw: str) -> str | None:
    """'date' / 'time' for a SQLite operand: a 'YYYY-MM-DD' text, a date-named column, a date() / datetime() call ..."""
    o = raw.strip()
    m = DATE_LIT.fullmatch(o)
    if m:
        return "time" if m.group(2) else "date"
    if re.fullmatch(r"date\s*\([\s\S]*\)", o, re.I):
        return "date"
    if re.fullmatch(r"datetime\s*\([\s\S]*\)|julianday\s*\([\s\S]*\)", o, re.I):
        return "time"
    return _is_date(o, o)


def _sqlite_intervals(sql: str, s: str, name: str, F) -> list:
    """d + INTERVAL 7 DAY (MySQL) / d - INTERVAL '7 days' (PostgreSQL): SQLite has no INTERVAL (lab: 'near "7": syntax error' /
    'no such column: INTERVAL'); it moves a date with a modifier, date(d, '+7 days'). NOW() / CURRENT_DATE on the left
    become SQLite's 'now'."""
    out = []
    calls = [(c.start(), _close(s, c.end() - 1)) for c in re.finditer(r"\b(?:date_add|date_sub|adddate|subdate)\s*\(", s, re.I)]
    covered = []
    pat = (rf"({OPER})\s*([-+])\s*interval\s+(?:(\d+|\([^()]*\)|'\s*\d+\s*')\s+{UNIT_WORD}\b|'\s*(\d+)\s*{UNIT_WORD}\s*')")
    t = s
    for q in re.finditer(r"\binterval\s+'[^']*'", sql, re.I):  # INTERVAL '7 days': its own text is read, other strings stay masked
        if s[q.start()] == sql[q.start()]:
            t = t[:q.start()] + sql[q.start():q.end()] + t[q.end():]
    for m in re.finditer(pat, t, re.I):
        if any(a < m.start() < b for a, b in calls):
            continue
        a_raw, sign = sql[m.start(1):m.end(1)].strip(), m.group(2)
        if m.group(3) is not None:
            amount, unit = sql[m.start(3):m.end(3)].strip().strip("'").strip(), UNITS[m.group(4).lower()]
        else:
            amount, unit = m.group(5), UNITS[m.group(6).lower()]
        if NOW_WORDS.fullmatch(a_raw):
            fn = "date" if re.match(r"cur(?:date|rent_date)", a_raw, re.I) and unit not in ("HOUR", "MINUTE", "SECOND") else "datetime"
            base = "'now'"
        else:
            lit = re.fullmatch(r"(?:date|timestamp)\s*('[^']*')", a_raw, re.I)
            base = lit.group(1) if lit else rewrite_calls(a_raw, "sqlite")[0]
            k = _sqlite_kind(base)
            fn = "datetime" if unit in ("HOUR", "MINUTE", "SECOND") or k == "time" else "date" if k == "date" else "datetime"
        new = f"{fn}({base}, {modifier(amount, unit, sign)})"
        ev = re.sub(r"\s+", " ", sql[m.start():m.end()]).strip()
        covered.append((m.start(), m.end()))
        month = unit in ("MONTH", "QUARTER", "YEAR")
        out.append((F("error", "dialect", f"{name} has no INTERVAL", f"{name} mein INTERVAL nahi hota", ev,
                      f"{name} refuses it ({spec('sqlite').get('interval', {}).get('error', 'a syntax error')}). It moves a date with a modifier "
                      f"text: {ev} -> {new}." + (" date() keeps the date only; datetime() keeps the time too." if fn == "date" else
                                                 " datetime() keeps the time (use date() when the column holds dates only).")
                      + (MONTH_NOTE if month else "") + (" 'now' is UTC on SQLite ('localtime' gives the computer's time)." if base == "'now'" else ""),
                      f"{name} ise mana karta hai. Date ko modifier se badhao: {ev} -> {new}."),
                    [(m.start(), m.end(), new)]))
    for m in re.finditer(r"\binterval\b", s, re.I):          # any other INTERVAL: refused, written by hand
        if any(a <= m.start() < b for a, b in covered + calls):
            continue
        out.append((F("error", "dialect", f"{name} has no INTERVAL", f"{name} mein INTERVAL nahi hota", sql[m.start():m.start() + 30].strip(),
                      f"{name} refuses it. Move a date with a modifier instead: date(d, '+7 days'), datetime(d, '-2 hours'), date(d, '+1 months').",
                      f"{name} ise mana karta hai. date(d, '+7 days') jaisa modifier likho."), []))
        break
    return out


MONTH_NOTE = (" Month-ends differ: MySQL keeps the month (2024-01-31 + 1 month = 2024-02-29), SQLite rolls over (2024-03-02) unless "
              "the 'floor' modifier is added (SQLite 3.46+).")


def _sqlite_date_math(sql: str, s: str, name: str, F) -> list:
    """Dates are text on SQLite, so date - date and date + n do arithmetic on the leading number (the year), silently (lab:
    '2024-02-03' - '2024-01-25' = 0, '2024-02-03' + 1 = 2025). julianday() turns a date into a day number; a modifier moves it."""
    out = []
    for m in re.finditer(rf"({OPER})\s*([-+])\s*({OPER})", s, re.I):
        before = s[:m.start()].rstrip()
        after = s[m.end():].lstrip()
        if before.endswith(("*", "/", "%", "-", "+", "^", "||")) or after.startswith(("*", "/", "(")) or \
                re.search(r"\binterval\s*$", before, re.I) or re.match(r"interval\b", after, re.I):
            continue
        a_raw, op, b_raw = sql[m.start(1):m.end(1)].strip(), m.group(2), sql[m.start(3):m.end(3)].strip()
        if re.match(r"interval\b", b_raw, re.I) or re.fullmatch(r"(?:date|interval)", a_raw, re.I) or re.match(r"julianday\s*\(", a_raw, re.I):
            continue
        ka, kb = _sqlite_kind(a_raw), _sqlite_kind(b_raw)
        num = re.fullmatch(r"\d+", b_raw)
        ev = re.sub(r"\s+", " ", sql[m.start():m.end()]).strip()
        if ka and kb and op == "-":
            new = f"(julianday({a_raw}) - julianday({b_raw}))"
            unit = "days" if ka == kb == "date" else "days, with the time as a fraction of a day (* 24 for hours)"
            out.append((F("wrong", "date_math", f"date - date is not a number of days on {name}", f"{name} pe date - date din nahi deta", ev,
                          f"On {name} dates are text, so - subtracts their leading numbers (the years): lab '2024-02-03' - '2024-01-25' gave 0, "
                          f"with no error. julianday() makes each one a day number: {new} gives the {unit}.",
                          f"{name} pe dates text hain, - sirf saal ghatata hai (lab: 0), bina error. {new} likho."),
                        [(m.start(), m.end(), new)]))
        elif ka and num:
            fn = "date" if ka == "date" else "datetime"
            new = f"{fn}({a_raw}, '{op}{b_raw} days')"
            out.append((F("wrong", "date_math", f"date {op} {b_raw} is not a date on {name}", f"{name} pe date {op} {b_raw} date nahi deta", ev,
                          f"On {name} the date text is read as its leading number (the year) and {b_raw} is {'added' if op == '+' else 'subtracted'}: "
                          f"lab '2024-02-03' + 1 gave 2025, with no error. A modifier moves the date: {new}.",
                          f"{name} pe date ka saal hi number banta hai (lab: 2025), bina error. {new} likho."),
                        [(m.start(), m.end(), new)]))
    return out


# ---------------------------------------------------------------- SQLite: every value carries its own type (E1 night 2)
# A column's type is only a preference (its affinity): comparing a column with a literal converts the literal to the column's
# affinity ('2' = 2 finds the row in a TEXT column). An EXPRESSION has no affinity, so text from strftime / substr / trim ... is
# never equal to a number (an INTEGER or REAL always sorts below any TEXT): strftime('%Y', d) = 2024 finds nothing and
# strftime('%Y', d) >= 2025 finds everything, with no error. The facts and the lab are in sqlite.json's query_rules.
TEXT_FNS = r"(?:strftime|substr|substring|trim|ltrim|rtrim|upper|lower|replace|printf|format|hex|quote|char)"
NUM_FNS = r"(?:abs|length|octet_length|instr|unicode|julianday|unixepoch|count|round)"
NUM_LIT = r"-?\d+(?:\.\d+)?"
CMP = r"(?:==|=|<>|!=|<=|>=|<|>)"
PADDED = {"%m", "%d", "%H", "%M", "%S", "%W", "%j", "%U"}


def _rule(name: str) -> dict:
    return dialect("sqlite").get("query_rules", {}).get(name, {})


def _after_call(s: str, end: int) -> re.Match | None:
    """What a call is compared with, right after its ')': '= 2024', 'BETWEEN 1 AND 3', 'IN (1, 2)', or a quoted value."""
    return re.match(rf"\s*(?:(?P<op>{CMP})\s*(?P<lit>{NUM_LIT}|'[^']*')(?!\s*(?:[-+*/%|]|\.\w|\())|"
                    rf"(?:not\s+)?between\s+(?P<lo>{NUM_LIT})\s+and\s+(?P<hi>{NUM_LIT})(?!\s*[-+*/%|])|"
                    rf"(?:not\s+)?in\s*\((?P<lst>\s*{NUM_LIT}(?:\s*,\s*{NUM_LIT})*\s*)\))", s[end:], re.I)


def _sqlite_type_compare(sql: str, s: str, name: str, F) -> list:
    out = []
    note = _rule("type_compare").get("lab_en", "")
    for m in re.finditer(rf"\b({TEXT_FNS}|{NUM_FNS})\s*\(", s, re.I):
        if re.search(r"\bcast\s*\(\s*$", s[:m.start()], re.I):
            continue                                       # CAST(strftime(...) AS INTEGER): already a number
        end = _close(s, m.end() - 1) + 1
        call = sql[m.start():end]
        after = _after_call(s, end)
        fn = m.group(1).lower()
        ph = re.match(r"\s*(?:==|=)\s*(\?\d*|[:@$][A-Za-z_]\w*)(?![\w(])", s[end:])
        if not after and ph and re.fullmatch(TEXT_FNS, fn, re.I):  # a value the app binds: a number from the app never matches
            ev = re.sub(r"\s+", " ", sql[m.start():end + ph.end()]).strip()
            out.append((F("check", "type_compare", f"{fn}(...) gives text: if the app binds a number to {ph.group(1)}, nothing matches",
                          f"{fn}(...) text deta hai: app {ph.group(1)} mein number bheje to kuch match nahi hoga", ev,
                          f"On {name} {fn}() returns TEXT and an expression has no column type, so a parameter bound as a number (2024 "
                          f"from Python / PHP / Java ints) is never equal to it ({note}). Bind it as text ('2024'), or compare numbers: "
                          f"CAST({sql[m.start():end]} AS INTEGER) = {ph.group(1)} (and then bind a number: text would not match that).",
                          f"{name} pe {fn}() TEXT deta hai: app number bheje to kabhi barabar nahi. Text bhejo ya CAST(... AS INTEGER) "
                          f"likho."), []))                 # which one is right depends on how the app binds it: not rewritten
            continue
        if not after:
            continue
        lit = sql[end + after.start("lit"):end + after.end("lit")] if after.group("op") else None   # (s has its strings blanked)
        quoted = lit is not None and lit.startswith("'")
        a, b = end + after.start(), end + after.end()
        ev = re.sub(r"\s+", " ", sql[m.start():b]).strip()
        if re.fullmatch(TEXT_FNS, fn, re.I):
            if quoted:                                     # strftime('%m', d) = '3': the text is '03'
                fmt = re.match(r"strftime\s*\(\s*'(%\w)'", call, re.I)
                val = sql[a:b][sql[a:b].find("'") + 1:sql[a:b].rfind("'")]
                if fmt and fmt.group(1) in PADDED and re.fullmatch(r"\d", val):
                    q = a + sql[a:b].find("'")
                    out.append((F("wrong", "type_compare", f"{call} gives '0{val}', never '{val}', on {name}",
                                  f"{name} pe {call} '0{val}' deta hai, '{val}' kabhi nahi", ev,
                                  f"strftime pads {fmt.group(1)} to two digits, so it is text like '0{val}' and the text '{val}' never "
                                  f"matches ({note}). Compare with '0{val}', or compare numbers: CAST({call} AS INTEGER) = {val}.",
                                  f"strftime {fmt.group(1)} ko do digit mein deta hai ('0{val}'), '{val}' kabhi match nahi hota. "
                                  f"'0{val}' likho."), [(q, q + len(val) + 2, f"'0{val}'")]))
                continue
            nums = [lit] if lit else re.findall(NUM_LIT, after.group(0))
            typ = "REAL" if any("." in x for x in nums if x) else "INTEGER"
            new = f"CAST({call} AS {typ})"
            what = "never equal to" if after.group("op") in ("=", "==") or after.group("lst") else "compared as text with"
            out.append((F("wrong", "type_compare", f"{fn}(...) gives text: {what} a number on {name}",
                          f"{name} pe {fn}(...) text deta hai: number se {('kabhi barabar nahi' if what.startswith('never') else 'text ki tarah compare')}",
                          ev,
                          f"On {name} a value keeps its own type, and {fn}() returns TEXT. A column would convert the number to its own "
                          f"type, but an expression has no column type, so text is compared with a number as it is: they are never equal, "
                          f"and any number sorts below any text ({note}). No error, just the wrong rows. Make the text a number first: "
                          f"{new}.",
                          f"{name} pe {fn}() TEXT deta hai, aur expression ka column type nahi hota, isliye number se kabhi barabar nahi "
                          f"hota aur har number text se chhota maana jaata hai: bina error galat rows. {new} likho."),
                        [(m.start(), end, new)]))
        elif quoted and re.fullmatch(NUM_LIT, lit.strip("'")):
            out.append((F("wrong", "type_compare", f"{fn}(...) gives a number: never equal to the text {lit} on {name}",
                          f"{name} pe {fn}(...) number deta hai: text {lit} se kabhi barabar nahi", ev,
                          f"On {name} {fn}() returns a number, and an expression has no column type to convert the quoted {lit}, so the "
                          f"number and the text never match ({note}). Write the number without quotes: {lit.strip(chr(39))}.",
                          f"{name} pe {fn}() number deta hai, quote wala {lit} text hai: kabhi match nahi. Bina quote likho."),
                        [(a + sql[a:b].find("'"), a + sql[a:b].rfind("'") + 1, lit.strip("'"))]))
    return out


DATE_YMD = re.compile(r"(\d{4})([-/.])(\d{1,2})\2(\d{1,2})(?:([ T])(\d{1,2}):(\d{2})(?::(\d{2}))?)?")
DATE_DMY = re.compile(r"(\d{1,2})([-/.])(\d{1,2})\2(\d{4})")
ISO = re.compile(r"\d{4}-\d{2}-\d{2}(?: \d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?)?")


def _iso_of(text: str) -> tuple[str | None, list[str]]:
    """(the 'YYYY-MM-DD[ HH:MM:SS]' a literal means, or None; the readings when it could be either day or month first)."""
    m = DATE_YMD.fullmatch(text)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(3)), int(m.group(4))
        if not (1 <= mo <= 12 and 1 <= d <= 31):
            return None, []
        tail = ""
        if m.group(6):
            tail = f" {int(m.group(6)):02d}:{m.group(7)}" + (f":{m.group(8)}" if m.group(8) else "")
        return f"{y:04d}-{mo:02d}-{d:02d}{tail}", []
    m = DATE_DMY.fullmatch(text)
    if m:
        a, b, y = int(m.group(1)), int(m.group(3)), int(m.group(4))
        dm = f"{y:04d}-{b:02d}-{a:02d}" if 1 <= b <= 12 and 1 <= a <= 31 else None
        md = f"{y:04d}-{a:02d}-{b:02d}" if 1 <= a <= 12 and 1 <= b <= 31 else None
        if dm and md and dm != md:
            return None, [dm, md]
        return dm or md, []
    return None, []


def _sqlite_date_shapes(sql: str, s: str, name: str, F) -> list:
    """A date written in another shape ('2024-3-1', '15/06/2024', '2024/03/09') compared with a date column. SQLite keeps dates
    as text and compares them letter by letter, so only the one shape 'YYYY-MM-DD' sorts like time: '2024-03-09' >= '2024-3-1'
    is false ('0' < '3'), and date('2024-3-1') is NULL. MySQL/MariaDB and PostgreSQL read such a literal as a date first."""
    out = []
    note = _rule("date_shape").get("lab_en", "")
    for lm in re.finditer(r"'(x+)'", s):
        raw = sql[lm.start() + 1:lm.end() - 1]
        if ISO.fullmatch(raw) or not (DATE_YMD.fullmatch(raw) or DATE_DMY.fullmatch(raw)):
            continue
        base = max(0, lm.start() - 300)
        before = s[base:lm.start()]
        ctx = re.search(rf"({OPER})\s*{CMP}\s*$", before, re.I) or re.search(rf"({OPER})\s+(?:not\s+)?between\s+$", before, re.I) or \
            re.search(rf"({OPER})\s+(?:not\s+)?between\s+'[^']*'\s+and\s+$", before, re.I)
        inside = re.search(r"\b(?:date|datetime|julianday|unixepoch)\s*\(\s*$", before, re.I)
        right = re.match(rf"\s*{CMP}\s*({OPER})", s[lm.end():], re.I)
        operand = None
        if ctx:
            operand = sql[base + ctx.start(1):base + ctx.end(1)]
        elif right:
            operand = sql[lm.end() + right.start(1):lm.end() + right.end(1)]
        if not inside and not (operand and (_sqlite_kind(operand) or re.match(r"(?:date|datetime|strftime)\s*\(", operand, re.I))):
            continue
        iso, both = _iso_of(raw)
        if not iso and not both:
            continue
        lit = f"'{raw}'"
        why = (f"{name} has no date type: dates are text, compared letter by letter, so only 'YYYY-MM-DD' (zero-padded, dashes) sorts "
               f"like time, and the date functions read only that shape ({note}).")
        if iso:
            out.append((F("wrong", "date_shape", f"{lit} is not in SQLite's date shape: it is compared as text", f"{lit} SQLite ki date shape mein "
                          f"nahi: text ki tarah compare hota hai", lit,
                          why + f" No error, just the wrong rows. Write it as '{iso}'.",
                          f"{name} mein date text hai, akshar se akshar compare hoti hai: sirf 'YYYY-MM-DD' sahi sort hota hai. '{iso}' likho."),
                        [(lm.start(), lm.end(), f"'{iso}'")]))
        else:
            out.append((F("wrong", "date_shape", f"{lit} is not in SQLite's date shape, and could be two dates", f"{lit} SQLite ki date shape "
                          f"mein nahi, aur do dates ho sakti hai", lit,
                          why + f" It reads as '{both[0]}' (day first) or '{both[1]}' (month first): write the one you mean.",
                          f"{name} pe sirf 'YYYY-MM-DD' sahi chalta hai. Ye '{both[0]}' (din pehle) ya '{both[1]}' (mahina pehle) hai: "
                          f"jo matlab hai wo likho."), []))
    return out


def _power(sql: str, s: str, fam: str | None, F) -> list:
    """a ^ b: a power on PostgreSQL (2 ^ 3 = 8), a bitwise XOR on MySQL/MariaDB (2 ^ 3 = 1), with no error; SQLite refuses it."""
    if fam == "postgresql":
        return []
    if fam == "sqlite":
        out = []
        for m in re.finditer(rf"({OPER})\s*\^\s*({OPER})", s, re.I):
            a, b = sql[m.start(1):m.end(1)].strip(), sql[m.start(2):m.end(2)].strip()
            ev = sql[m.start():m.end()]
            out.append((F("error", "dialect", "SQLite has no ^ operator", "SQLite mein ^ operator nahi hota", ev,
                          f"SQLite refuses it (unrecognized token: \"^\"). It was a power on PostgreSQL and a bitwise XOR on MySQL/MariaDB: "
                          f"for the power write power({a}, {b}) (SQLite 3.35+ with its math functions built in, 2 ^ 3 = 8.0); for the XOR "
                          f"write (({a}) | ({b})) - (({a}) & ({b})) (2 XOR 3 = 1).",
                          f"SQLite ise mana karta hai. Power ke liye power({a}, {b}), XOR ke liye (({a}) | ({b})) - (({a}) & ({b})) likho."), []))
        return out
    out = []
    if fam == "sqlserver":
        for m in re.finditer(rf"({OPER})\s*\^\s*({OPER})", s, re.I):
            a, b = sql[m.start(1):m.end(1)].strip(), sql[m.start(2):m.end(2)].strip()
            ev = sql[m.start():m.end()]
            out.append((F("check", "power_xor", f"{ev} is a bitwise XOR on SQL Server, not a power",
                          f"SQL Server pe {ev} XOR hai, power nahi", ev,
                          f"On SQL Server ^ compares the bits (2 ^ 3 = 1 in the lab), with no error. If you meant the power, write "
                          f"POWER({a}, {b}) (POWER(2, 3) = 8).",
                          f"SQL Server pe ^ bits ka XOR hai (2 ^ 3 = 1). Power chahiye to POWER({a}, {b}) likho."), []))
        return out
    for m in re.finditer(rf"({OPER})\s*\^\s*({OPER})", s, re.I):
        a, b = sql[m.start(1):m.end(1)].strip(), sql[m.start(2):m.end(2)].strip()
        ev = sql[m.start():m.end()]
        new = f"POWER({a}, {b})"
        out.append((F("check", "power_xor", f"{ev} is a bitwise XOR on MySQL/MariaDB, not a power", f"MySQL/MariaDB pe {ev} XOR hai, power nahi", ev,
                      f"On MySQL/MariaDB ^ compares the bits (2 ^ 3 = 1 in the lab); on PostgreSQL it raises to a power (8). "
                      f"If you meant the power, write {new} (the same on both).",
                      f"MySQL/MariaDB pe ^ bits ka XOR hai (2 ^ 3 = 1); PostgreSQL pe power (8). Power chahiye to {new} likho."),
                    [(m.start(), m.end(), new)] if fam == "mysql" else []))
    return out


# ---------------------------------------------------------------- translation
PORT_TOPICS = {"dialect", "date_math", "cast_size", "cast_date", "type_compare", "date_shape", "interval_unit", "cast_char", "power_xor", "update_join_syntax", "delete_join_syntax",
               "set_qualified", "upsert_syntax", "change_limit", "ddl_dialect", "limit_in_subquery", "in_limit", "derived_alias",
               "null_fn", "concat", "quotes", "having_alias", "sum_bool", "count_multi"}


def target_of(text: str) -> tuple[str | None, str | None]:
    """(target, source) named in a translation request: 'convert this mysql query to postgres' -> ('postgresql', 'mysql');
    'ye query postgres mein badlo' -> ('postgresql', None). The target is the database after to / into / for, or before
    mein / me / में / wala / version; the other named one is the source."""
    from app.products.dbaba.dbknow import engines as E

    q, words = split_request(text)
    words = words if q else (text or "")
    hits = []
    for eid in E.ORDER:
        for rx in E._rx(eid, "named"):
            for m in rx.finditer(words):
                hits.append((m.start(), m.end(), eid))
    hits.sort()
    target = source = None
    for a, b, eid in hits:
        before, after = words[max(0, a - 14):a].lower(), words[b:b + 22].lower()
        if re.search(r"\b(to|into|for|in|on|as)\s+(?:a\s+|the\s+)?$", before) or \
                re.match(r"\s*(mein|me|main|में|ke liye|के लिए|wala|wali|version|syntax|style|format|compatible)(?=[\s:,.;!?]|$)", after):
            if not re.search(r"\b(from)\s+$", before):
                target = eid
                continue
        source = source or eid
    if target == source:
        source = None
    return target, source


TRANSLATE_WORDS = re.compile(r"\b(convert\w*|translat\w*|port|migrat\w*|rewrite|re-write|change|switch|turn|make|badl\w*|badal\w*|"
                             r"likh\w*|bana\w*|kar\s*do|karo)\b|बदल|लिख|बना|कन्वर्ट", re.I)


def split_request(text: str) -> tuple[str | None, str]:
    """(the query, the person's words around it). The query may follow a lead-in on the same line ('convert to postgres:
    SELECT ...') or come first with the words after a ';'."""
    from app.products.shared.core import query_in
    from app.products.dbaba.sql import _split_tail

    q = query_in(text)
    if q:
        query, tail = _split_tail(q)
        words = text.replace(q, " ") + " " + tail
        return query.strip(), words.strip()
    m = re.search(r"(?is)(?<![\w])(select\b[\s\S]+?\bfrom\b|select\s+\S|with\s+\w+\s+as\s*\(|update\s+\S+\s+set\b|delete\s+from\b|"
                  r"insert\s+into\b)[\s\S]*", text or "")
    if not m:
        return None, text or ""
    query, tail = _split_tail(m.group(0))
    return query.strip(), ((text or "")[:m.start()] + " " + tail).strip()


def _words_only(text: str) -> str:
    """The person's words without the pasted query (a query naming a 'postgres' table is not a request)."""
    return split_request(text)[1]


def is_followup(text: str) -> bool:
    """'now convert it to PostgreSQL' / 'ise postgres mein likho' after a query was checked: that query, translated."""
    q, words = split_request(text)
    if q or len(words) > 160:
        return False
    t, _s = target_of(text)
    return bool(t and TRANSLATE_WORDS.search(words) and
                re.search(r"\b(it|this|that|query|same|ise|isko|isse|ye|yeh|wahi|usko|use)\b|इसे|इसको|ये|यह|क्वेरी", words, re.I))


def is_request(text: str) -> bool:
    """A query plus words asking for it in another database's words."""
    q, words = split_request(text)
    if not q or not re.search(r"\b(from|set|values|into)\b|^\s*select\b", q, re.I):
        return False
    t, _s = target_of(text)
    return bool(t and TRANSLATE_WORDS.search(words))


MEANING = [   # (id, pattern on the masked query, source family, target family, en, hi)
    ("case", r"(?:=|<>|!=|\blike|\bin\s*\()\s*'[^']*[A-Za-z]", "mysql", "postgresql",
     "Text comparisons: MySQL/MariaDB's usual _ci collation ignores case ('Delhi' = 'delhi' is true), PostgreSQL doesn't ('a' = 'A' "
     "was false in the lab). If the data's case varies, compare LOWER(col) = LOWER('...') or use ILIKE.",
     "Text compare: MySQL/MariaDB case ignore karte hain, PostgreSQL nahi. Case alag ho sakta hai to LOWER(col) = LOWER('...') ya ILIKE."),
    ("case", r"(?:=|<>|!=|\blike|\bin\s*\()\s*'[^']*[A-Za-z]", "postgresql", "mysql",
     "Text comparisons: PostgreSQL matched case exactly; MySQL/MariaDB's usual _ci collation ignores case, so 'DELHI' now matches "
     "'delhi' too. For an exact match compare with BINARY (col = BINARY 'Delhi') or use a _bin collation.",
     "Text compare: PostgreSQL case dekhta tha, MySQL/MariaDB ignore karte hain. Exact match ke liye BINARY lagao."),
    ("division", r"(?<![\w.])[A-Za-z_][\w.]*\s*/\s*[A-Za-z_][\w.]*(?![\w.(])", "mysql", "postgresql",
     "Division: on PostgreSQL an integer / an integer drops the fraction (7 / 2 = 3; MySQL/MariaDB gave 3.5). If both columns are "
     "integers, write col * 1.0 / other (or CAST(col AS DECIMAL)) to keep it.",
     "Bhaag: PostgreSQL pe integer / integer fraction hata deta hai (7/2 = 3, MySQL/MariaDB 3.5). col * 1.0 / other likho."),
    ("concat_null", r"\bconcat\s*\(", "mysql", "postgresql",
     "CONCAT with a NULL part: MySQL/MariaDB return NULL, PostgreSQL skips the NULL part (CONCAT('a', NULL) = 'a').",
     "CONCAT mein NULL: MySQL/MariaDB NULL dete hain, PostgreSQL NULL wala hissa chhod deta hai."),
    ("concat_null", r"\bconcat\s*\(", "postgresql", "mysql",
     "CONCAT with a NULL part: PostgreSQL skipped it, MySQL/MariaDB return NULL for the whole text. Wrap parts that can be empty "
     "in COALESCE(part, '') or use CONCAT_WS.",
     "CONCAT mein NULL: PostgreSQL chhodta tha, MySQL/MariaDB poora NULL dete hain. COALESCE(part, '') lagao."),
    ("greatest", r"\b(greatest|least)\s*\(", "*", "*",
     "GREATEST / LEAST with a NULL argument: MySQL/MariaDB return NULL, PostgreSQL ignores the NULL (GREATEST(1, NULL, 3) = 3 there, "
     "NULL on MariaDB in the lab). Wrap arguments that can be NULL in COALESCE.",
     "GREATEST/LEAST mein NULL: MySQL/MariaDB NULL dete hain, PostgreSQL NULL ko chhod deta hai. COALESCE lagao."),
    ("length", r"\blength\s*\(", "mysql", "postgresql",
     "LENGTH: bytes on MySQL/MariaDB ('ñab' = 4), characters on PostgreSQL (3). If the old query meant bytes, write OCTET_LENGTH; "
     "CHAR_LENGTH counts characters on both.",
     "LENGTH: MySQL/MariaDB pe bytes, PostgreSQL pe characters. Characters ke liye CHAR_LENGTH dono pe."),
    ("regexp", r"\b(regexp|rlike)\b|~", "*", "*",
     "Regular expressions: MySQL/MariaDB's REGEXP ignores case with a _ci collation; PostgreSQL's ~ matches case, ~* ignores it.",
     "REGEXP: MySQL/MariaDB case ignore karta hai; PostgreSQL ka ~ case dekhta hai, ~* nahi."),
    ("group_concat", r"\bstring_agg\s*\(", "postgresql", "mysql",
     "GROUP_CONCAT stops at group_concat_max_len (1024 bytes by default on MySQL/MariaDB), with only a warning; raise it "
     "(SET SESSION group_concat_max_len = 100000) for long lists.",
     "GROUP_CONCAT 1024 bytes pe kat jaata hai (sirf warning); lambi list ke liye group_concat_max_len badhao."),
    ("case", r"(?:=|<>|!=|\blike|\bin\s*\()\s*'[^']*[A-Za-z]", "postgresql", "sqlserver",
     "Text comparisons: PostgreSQL matched case exactly; SQL Server's usual collation ignores case ('a' = 'A' was true in the lab) "
     "and spaces at the end ('ab' = 'ab  ' was true). For an exact match add COLLATE Latin1_General_CS_AS to the comparison.",
     "Text compare: PostgreSQL case dekhta tha, SQL Server case aur aakhir ke spaces ignore karta hai. Exact ke liye COLLATE Latin1_General_CS_AS."),
    ("division", r"(?<![\w.])[A-Za-z_][\w.]*\s*/\s*[A-Za-z_][\w.]*(?![\w.(])", "mysql", "sqlserver",
     "Division: on SQL Server an integer / an integer drops the fraction (7 / 2 = 3 in the lab; MySQL/MariaDB gave 3.5). If both "
     "columns are integers, write col * 1.0 / other to keep it.",
     "Bhaag: SQL Server pe integer / integer fraction hata deta hai (7/2 = 3). col * 1.0 / other likho."),
    ("concat_null", r"\bconcat\s*\(", "mysql", "sqlserver",
     "CONCAT with a NULL part: MySQL/MariaDB returned NULL, SQL Server skips the NULL part (CONCAT('a', NULL, 'b') = 'ab' in the lab). "
     "Text joined with + gives NULL if any part is NULL.",
     "CONCAT mein NULL: MySQL/MariaDB NULL dete the, SQL Server NULL wala hissa chhod deta hai ('ab'). + se jodne pe NULL aata hai."),
    ("plus_null", r"\|\|", "postgresql", "sqlserver",
     "Text joined with + is NULL when any part is NULL (as || was on PostgreSQL). CONCAT(a, ' ', b) skips NULL parts instead.",
     "+ se joda text kisi bhi NULL hisse pe NULL ho jaata hai. NULL chhodna ho to CONCAT likho."),
    ("greatest", r"\b(greatest|least)\s*\(", "mysql", "sqlserver",
     "GREATEST / LEAST with a NULL argument: MySQL/MariaDB returned NULL, SQL Server 2022 ignores the NULL (GREATEST(1, NULL, 3) = 3 "
     "in the lab).",
     "GREATEST/LEAST mein NULL: MySQL/MariaDB NULL dete the, SQL Server NULL chhod deta hai."),
    ("length", r"\b(?:length|char_length|character_length)\s*\(", "*", "sqlserver",
     "LEN counts characters and leaves out spaces at the end (LEN('ab  ') = 2 in the lab); DATALENGTH counts bytes with them.",
     "LEN aakhir ke spaces nahi ginta (LEN('ab  ') = 2); bytes ke liye DATALENGTH."),
    ("nulls_order", r"\border\s+by\b", "postgresql", "sqlserver",
     "Sorting: NULLs come first in ascending order on SQL Server and came last on PostgreSQL. If the column can be NULL, say where "
     "they go (ORDER BY CASE WHEN col IS NULL THEN 1 ELSE 0 END, col puts them last).",
     "Sort: SQL Server pe NULL pehle (ASC), PostgreSQL pe aakhir mein the. CASE WHEN col IS NULL THEN 1 ELSE 0 END, col likho."),
    ("nulls_order", r"\border\s+by\b", "*", "*",
     "Sorting: NULLs come first in ascending order on MySQL/MariaDB and last on PostgreSQL. If the column can be NULL, say where "
     "they go (ORDER BY col IS NULL, col works on both).",
     "Sort: MySQL/MariaDB pe NULL pehle (ASC), PostgreSQL pe aakhir mein. ORDER BY col IS NULL, col dono pe ek jaisa."),
]


def translate(sql: str, target: str, source: str | None = None) -> dict:
    """The query in the target database's words: {'sql', 'changes' [(evidence, new, why)], 'also' [definite mistakes fixed on
    the way], 'left' [what couldn't be translated automatically], 'notes' [meaning notes], 'notes_only': bool}."""
    from app.products.dbaba import sqlcorrect
    from app.products.dbaba.dbknow import engines as E

    fam = E.syntax_family(target)
    if source is None:
        shown, _why = E.shown(sql)
        source = shown
    src_fam = E.family(source) or ("mysql" if source in ("sqlserver", "oracle", "sqlite") else None)
    if not fam:
        return {"sql": None, "changes": [], "also": [], "left": [], "notes": notes_for(target, sql), "notes_only": True,
                "target": target, "source": source}
    cur, changes, also, left = sql, [], [], []
    seen = set()
    for _round in range(4):
        res = sqlcorrect.check(cur, engine=target)
        fs = [f for f in res["findings"] if f["kind"] in ("error", "wrong")]
        new_fs = [f for f in fs if (f["topic"], f["evidence"]) not in seen]
        for f in new_fs:
            seen.add((f["topic"], f["evidence"]))
            (changes if f["topic"] in PORT_TOPICS else also).append(f)
        nxt = res.get("corrected")
        if not nxt or nxt == cur or not new_fs:
            break
        cur = nxt
    final = sqlcorrect.check(cur, engine=target)
    for f in final["findings"]:
        if f["kind"] == "error" and f["topic"] in PORT_TOPICS:
            left.append(f)
    if src_fam == "postgresql" and fam == "mysql":
        cur = re.sub(r"(?<![\w.])length\s*\(", "CHAR_LENGTH(", cur, flags=re.I)   # PostgreSQL's LENGTH counts characters
    notes = []
    s = _mask(cur)
    s0 = _mask(sql)
    for _id, pat, frm, to, en, hi in MEANING:
        if fam == "sqlserver" and to == "*":
            continue                                      # the MySQL-vs-PostgreSQL wording; SQL Server has its own lines
        if (frm in ("*", src_fam) and to in ("*", fam) and src_fam != fam and src_fam is not None
                and (re.search(pat, s0, re.I) or re.search(pat, s, re.I))):
            if (en, hi) not in notes:
                notes.append((en, hi))
    return {"sql": cur if cur != sql else sql, "changed": cur != sql, "changes": changes, "also": also, "left": left, "notes": notes,
            "notes_only": False, "target": target, "source": source}


def notes_for(eid: str, sql: str = "") -> list[tuple[str, str]]:
    """The notes of a notes-only database (SQL Server, Oracle, SQLite) that speak to what this query uses (LIMIT, IFNULL,
    NOW() ...), from its dialect file's 'notes' and 'note_marks'; all of them when nothing matches."""
    from app.products.dbaba.dbknow import engines as E

    d = E.dialect(eid)
    notes, marks = d.get("notes", {}), d.get("note_marks", {})
    s = _mask(sql or "")
    hit = [k for k, p in marks.items() if k in notes and re.search(p, s, re.I)]
    keys = hit or list(notes)
    return [(notes[k], notes[k]) for k in keys]


HEADS = {
    "en": {"blind": "I don't have lab-tested {name} rules yet, so I won't rewrite it blind. What to change by hand for {name} "
                    "(from its docs, not lab-tested):",
           "same": "This query already runs on {name} as it is.", "words": "The query in {name}'s words", "from": " (from {src})",
           "changed": "What changed:", "also": "Also fixed (a mistake on every database):",
           "left": "Couldn't translate automatically (write these by hand):", "notes": "Same text, different meaning (check these):",
           "lab": "Rewrites checked on MariaDB 10.11 and PostgreSQL 16."},
    "hinglish": {"blind": "{name} ke lab-tested rules abhi mere paas nahi hain, isliye andaze se nahi badlunga. {name} ke liye haath se ye "
                          "badlo (docs se, lab mein test nahi):",
                 "same": "Ye query {name} pe waise hi chalti hai.", "words": "{name} ke shabdon mein query", "from": " ({src} se)",
                 "changed": "Kya badla:", "also": "Ye galti bhi theek ki (har database pe galat):",
                 "left": "Ye apne aap nahi badal saka (haath se likho):", "notes": "Text same, matlab alag (ye dekh lo):",
                 "lab": "Badlaav MariaDB 10.11 aur PostgreSQL 16 pe jaanche gaye."},
    "hindi": {"blind": "{name} के लैब में जाँचे नियम अभी मेरे पास नहीं हैं, इसलिए अंदाज़े से नहीं बदलूँगा। {name} के लिए हाथ से ये बदलिए "
                       "(docs से, लैब में जाँचा नहीं गया):",
              "same": "यह query {name} पर वैसे ही चलती है।", "words": "{name} के शब्दों में query", "from": " ({src} से)",
              "changed": "क्या बदला:", "also": "यह गलती भी ठीक की (हर database पर गलत):",
              "left": "ये अपने-आप नहीं बदल सका (हाथ से लिखिए):", "notes": "Text वही, मतलब अलग (ये जाँच लीजिए):",
              "lab": "बदलाव MariaDB 10.11 और PostgreSQL 16 पर जाँचे गए।"},
}


def translation_text(sql: str, t: dict, lang: str) -> str:
    """The chat reply for a translation, in the language asked (finding titles in English, or Hinglish for both others)."""
    from app.products.dbaba.dbknow import engines as E

    name = E.label(t["target"])
    src = E.label(t["source"]) if t.get("source") else ""
    H = {k: v.replace("{name}", name).replace("{src}", src) for k, v in HEADS.get(lang, HEADS["en"]).items()}
    en = lang == "en"
    if t["notes_only"]:
        return "\n".join([H["blind"]] + [f"- {n[0]}" for n in t["notes"]])
    lines = []
    if not t["changed"]:
        lines.append(H["same"])
    else:
        lines.append(H["words"] + (H["from"] if src else "") + ":")
        lines += ["", t["sql"].strip()]
        if t["changes"]:
            lines += ["", H["changed"]]
            for f in t["changes"]:
                lines.append(f"- {f['title_en' if en else 'title_hi']}: {f['evidence']}")
        if t["also"]:
            lines += ["", H["also"]]
            lines += [f"- {f['title_en' if en else 'title_hi']}" for f in t["also"]]
    if t["left"]:
        lines += ["", H["left"]]
        lines += [f"- {f['title_en' if en else 'title_hi']}: {f['fix_en' if en else 'fix_hi']}" for f in t["left"]]
    if t["notes"]:
        lines += ["", H["notes"]]
        lines += [f"- {n[0] if en else n[1]}" for n in t["notes"]]
    lab = H["lab"]
    if t.get("target") == "sqlite":                       # its rewrites were run on SQLite, not on the two servers
        lab = {"en": "Rewrites checked on SQLite 3.53.", "hinglish": "Badlaav SQLite 3.53 pe jaanche gaye.",
               "hindi": "बदलाव SQLite 3.53 पर जाँचे गए।"}.get(lang, "Rewrites checked on SQLite 3.53.")
    if t.get("target") == "sqlserver":                    # E2 night 2: each rewrite run on SQL Server 2022
        lab = {"en": "Rewrites checked on SQL Server 2022.", "hinglish": "Badlaav SQL Server 2022 pe jaanche gaye.",
               "hindi": "बदलाव SQL Server 2022 पर जाँचे गए।"}.get(lang, "Rewrites checked on SQL Server 2022.")
    lines += ["", lab]
    return "\n".join(lines).strip()
