"""Whole-query repair: after the checker has named the mistakes, write the query out with every safe fix applied, so a person
who pastes a query (with or without a word about it) gets all of it fixed, not only the one line they asked about.

Families, each a general rule (none is tied to one query):
  R1. comma join with no link     -> JOIN ... ON <the WHERE link, or the usual key, said as a guess>
  R2. HAVING on a per-row column  -> moved to WHERE (HAVING keeps only conditions on totals)
  R3. SELECT * with GROUP BY      -> the grouped columns, plus the totals with a name
  R4. ORDER BY <number> over *    -> ORDER BY the total's name (a number counted the columns * expanded into)
  R5. UPPER()/LOWER(col) LIKE     -> the database's own case-insensitive form, so an index on col can be used

Only a plain single SELECT is rewritten (no sub-selects, CTEs or UNION): anything else keeps the checker's own answer.
"""
from __future__ import annotations

import re
from types import SimpleNamespace

from app.products.dbaba.sqlcorrect import AGG, _clauses, _depths, _mask, _split_top

QREF = re.compile(r"\b([A-Za-z_]\w*)\.([A-Za-z_]\w*)\b")
SOURCE = re.compile(r"^\s*([A-Za-z_][\w.]*)(?:\s+(?:as\s+)?([A-Za-z_]\w*))?\s*$", re.I)
EQ = re.compile(r"^\s*\(?\s*([A-Za-z_]\w*)\.([A-Za-z_]\w*)\s*=\s*([A-Za-z_]\w*)\.([A-Za-z_]\w*)\s*\)?\s*$")
CASE_CMP = re.compile(r"\b(upper|lower)\s*\(\s*([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)?)\s*\)\s*(not\s+)?(like|=)\s*('(?:[^']|'')*')", re.I)
RESERVED = {"where", "join", "inner", "left", "right", "full", "cross", "on", "group", "order", "having", "limit", "natural",
            "using", "union", "straight_join"}


def _f(kind, topic, en, hi, evidence, fix_en, fix_hi, applied=True) -> dict:
    return {"kind": kind, "topic": topic, "title_en": en, "title_hi": hi, "evidence": evidence, "fix_en": fix_en,
            "fix_hi": fix_hi, "applied": applied}


def _parts(q: str) -> tuple[str, dict]:
    s = _mask(q)
    return s, _clauses(s, _depths(s))


def _tail(text: str) -> str:
    return re.search(r"\s*$", text).group(0) or "\n"


def _and_parts(text: str) -> list[str] | None:
    """Top-level AND parts of a condition; None when an OR at the top makes them inseparable."""
    s = _mask(text)
    d = _depths(s)
    if any(d[m.start()] == 0 for m in re.finditer(r"\bor\b", s, re.I)):
        return None
    out, prev = [], 0
    for m in re.finditer(r"\band\b", s, re.I):
        if d[m.start()] == 0 and not re.search(r"\bbetween\s+\S+\s*$", s[:m.start()], re.I):
            out.append(text[prev:m.start()].strip())
            prev = m.end()
    out.append(text[prev:].strip().rstrip(";").strip())
    return [p for p in out if p]


def _body(q: str, cl: dict, kw: str) -> str:
    a, b = cl[kw]
    return q[a:b]


def _set_where(q: str, parts: list[str]) -> str:
    """Rewrite (or add, or drop) the WHERE clause with these AND parts, keeping the query's line layout."""
    s, cl = _parts(q)
    text = "\n  AND ".join(parts)
    if "where" in cl:
        a, b = cl["where"]
        kw = s.lower().rfind("where", 0, a)
        if not parts:
            return q[:kw] + q[b:].lstrip(" ")
        return q[:a] + " " + text + _tail(q[a:b]) + q[b:]
    if not parts:
        return q
    nxt = [cl[k][0] for k in ("group by", "having", "order by", "limit") if k in cl]
    if not nxt:
        body = q.rstrip()
        semi = body.endswith(";")
        return body.rstrip(";").rstrip() + "\nWHERE " + text + (";" if semi else "")
    first = min(nxt)
    kw_at = max(s.lower().rfind(k, 0, first) for k in ("group", "having", "order", "limit"))
    return q[:kw_at] + "WHERE " + text + "\n" + q[kw_at:]


def _where_parts(q: str) -> list[str] | None:
    _s, cl = _parts(q)
    return _and_parts(_body(q, cl, "where")) if "where" in cl else []


# ---- R1 ---------------------------------------------------------------------------------------------------------------
def _comma_join(q: str, notes: list, assumptions: list) -> str:
    from app.products.dbaba.sqljoins import _guess_key

    s, cl = _parts(q)
    if "from" not in cl:
        return q
    a, b = cl["from"]
    pieces = _split_top(s[a:b])
    if len(pieces) < 2:
        return q
    srcs = []
    for off, p in pieces:
        m = SOURCE.match(q[a + off:a + off + len(p)].rstrip().rstrip(";"))
        if not m or (m.group(2) or "").lower() in RESERVED:
            return q
        srcs.append(SimpleNamespace(name=m.group(1), alias=m.group(2) or m.group(1).split(".")[-1], has_alias=bool(m.group(2))))
    wparts = _where_parts(q)
    if wparts is None:
        return q
    refs = {(x.lower(), c) for x, c in QREF.findall(q)}
    ons, used = [], set()
    for i, x in enumerate(srcs[1:], 1):
        earlier = {y.alias.lower() for y in srcs[:i]}
        me = x.alias.lower()
        mine = []
        for k, p in enumerate(wparts):
            m = EQ.match(p)
            if k in used or not m:
                continue
            pair = {m.group(1).lower(), m.group(3).lower()}
            if me in pair and len(pair) == 2 and (pair - {me}) <= earlier:
                mine.append(k)
        if mine:
            used |= set(mine)
            ons.append(" AND ".join(wparts[k] for k in mine))
            continue
        key = None
        for y in reversed(srcs[:i]):                      # the nearest table first: a, a_b, b chains link b to a_b
            key = _guess_key(y, x, refs)
            if key:
                break
        if not key:
            return q                                      # no honest link to write: the checker's own answer stands
        ons.append(key[2])
        fk, pk = key[2].split(" = ")
        assumptions.append({
            "en": f"I linked {x.name} with {fk} = {pk}, the usual key. If your column has another name, change that ON line.",
            "hi": f"{x.name} ko {fk} = {pk} se joda (aam key). Aapke column ka naam alag hai to ON wali line badal do."})
    first = srcs[0]
    new_from = first.name + (f" {first.alias}" if first.has_alias else "")
    for x, on in zip(srcs[1:], ons):
        new_from += f"\nJOIN {x.name}" + (f" {x.alias}" if x.has_alias else "") + f" ON {on}"
    q = q[:a] + " " + new_from + _tail(q[a:b]) + q[b:]
    if used:
        q = _set_where(q, [p for k, p in enumerate(wparts) if k not in used])
    notes.append("comma")
    return q


# ---- R2 ---------------------------------------------------------------------------------------------------------------
def _sel_aliases(q: str, cl: dict) -> set:
    if "select" not in cl:
        return set()
    items = _split_top(_mask(q)[cl["select"][0]:cl["select"][1]])
    return {m.group(1).lower() for _o, it in items if (m := re.search(r"\bas\s+([A-Za-z_]\w*)\s*$", it, re.I))}


def _having_rows(q: str, notes: list) -> str:
    s, cl = _parts(q)
    if "having" not in cl or "group by" not in cl:
        return q
    parts = _and_parts(_body(q, cl, "having"))
    if not parts:
        return q
    aliases = _sel_aliases(q, cl)
    rows = [p for p in parts if not AGG.search(p) and QREF.search(p) and
            not ({w.lower() for w in re.findall(r"[A-Za-z_]\w*", _mask(p))} & aliases)]
    if not rows:
        return q
    keep = [p for p in parts if p not in rows]
    a, b = cl["having"]
    kw = s.lower().rfind("having", 0, a)
    q = (q[:a] + " " + "\n   AND ".join(keep) + _tail(q[a:b]) + q[b:]) if keep else q[:kw] + q[b:].lstrip(" ")
    wp = _where_parts(q)
    if wp is None:
        wp = ["(" + _body(q, _parts(q)[1], "where").strip() + ")"]
    q = _set_where(q, wp + rows)
    notes.append("having")
    return q


# ---- R3 / R4 ----------------------------------------------------------------------------------------------------------
def _agg_name(item: str, taken: set) -> str:
    m = re.match(r"\s*(\w+)\s*\(\s*(distinct\s+)?([^)]*)\)", item, re.I)
    fn, arg = (m.group(1).lower(), m.group(3).strip()) if m else ("value", "")
    col = arg.split(".")[-1].strip("`\"[] ") if arg not in ("*", "1", "") else ""
    base = re.sub(r"_?id$", "", col, flags=re.I)
    name = {"count": f"{base}_count" if base else "row_count", "sum": f"total_{col}" if col else "total",
            "avg": f"avg_{col}" if col else "average", "min": f"min_{col}" if col else "smallest",
            "max": f"max_{col}" if col else "largest"}.get(fn, f"{fn}_{col}" if col else fn)
    name = re.sub(r"\W+", "_", name).strip("_").lower() or "total"
    while name in taken:
        name += "_2"
    taken.add(name)
    return name


def _star_group(q: str, findings: list, assumptions: list) -> str:
    s, cl = _parts(q)
    if "group by" not in cl or "select" not in cl:
        return q
    a, b = cl["select"]
    items = _split_top(s[a:b])
    stars = [k for k, (_o, it) in enumerate(items) if re.fullmatch(r"\s*(?:distinct\s+)?(?:[A-Za-z_]\w*\.)?\*\s*", it, re.I)]
    if not stars or not any(AGG.search(it) for _o, it in items):
        return q
    groups = [q[cl["group by"][0] + o:cl["group by"][0] + o + len(g)].strip().rstrip(";").strip()
              for o, g in _split_top(s[cl["group by"][0]:cl["group by"][1]])]
    if not groups or any(re.fullmatch(r"\d+", g) or re.search(r"\b(with\s+rollup|rollup|cube|grouping)\b", g, re.I)
                         for g in groups):
        return q
    real = [q[a + o:a + o + len(it)].strip() for o, it in items]
    shown = {r.lower() for k, r in enumerate(real) if k not in stars}
    taken = set(_sel_aliases(q, cl))
    new, agg_alias = [], []
    for k, r in enumerate(real):
        if k in stars:
            new += [g for g in groups if g.lower() not in shown and g not in new]
        elif AGG.search(r) and not re.search(r"\bas\s+\w+\s*$|\)\s+[A-Za-z_]\w*\s*$", r, re.I):
            name = _agg_name(r, taken)
            new.append(f"{r} AS {name}")
            agg_alias.append(name)
        else:
            new.append(r)
    q2 = q[:a] + " " + ", ".join(new) + _tail(q[a:b]) + q[b:]
    star_txt = ", ".join(real[k] for k in stars)
    findings.append(_f(
        "error", "group", f"SELECT {star_txt} with GROUP BY shows columns that aren't grouped",
        f"GROUP BY ke saath SELECT {star_txt} aise columns dikhata hai jo group nahi hue", f"SELECT {star_txt} ... GROUP BY",
        "With GROUP BY, every column you show must be in GROUP BY or inside a total (COUNT, SUM…). PostgreSQL, SQL Server and "
        "MySQL 5.7+ (ONLY_FULL_GROUP_BY) refuse SELECT * here; MariaDB and older MySQL return one random row's values. "
        "I listed the grouped columns; to show another column, add it to both SELECT and GROUP BY.",
        "GROUP BY ke saath har dikhaya column GROUP BY mein ho ya kisi total (COUNT, SUM…) ke andar. PostgreSQL, SQL Server aur "
        "MySQL 5.7+ yahan SELECT * mana karte hain; MariaDB aur purana MySQL kisi ek random row ki value dete hain. Maine group "
        "wale columns likhe; koi aur column chahiye to use SELECT aur GROUP BY dono mein jodo."))
    # R4: a position in ORDER BY counted the columns * expanded into, so it never meant the total
    s2, cl2 = _parts(q2)
    if "order by" in cl2 and len(agg_alias) == 1:
        oa, ob = cl2["order by"]
        out, changed = [], False
        for o, p in _split_top(s2[oa:ob]):
            raw = q2[oa + o:oa + o + len(p)]
            m = re.fullmatch(r"(\s*)(\d+)(\s+(?:asc|desc))?(\s*;?\s*)", raw, re.I)
            if m and not changed:
                out.append(f"{m.group(1)}{agg_alias[0]}{m.group(3) or ''}{m.group(4)}")
                findings.append(_f(
                    "wrong", "order", f"ORDER BY {m.group(2)} counts the columns of SELECT *, not the total",
                    f"ORDER BY {m.group(2)} SELECT * ke columns ginta hai, total nahi", f"ORDER BY {m.group(2)}",
                    f"A number in ORDER BY is a position in the SELECT list. SELECT * expands into every column first, so "
                    f"{m.group(2)} was one of those columns, not the total. Sort by a name instead of a number.",
                    f"ORDER BY mein number SELECT list ki jagah hai. SELECT * pehle saare columns bana deta hai, isliye "
                    f"{m.group(2)} unmein se ek column tha, total nahi. Number ki jagah naam se sort karo."))
                assumptions.append({"en": f"I took ORDER BY {m.group(2)} to mean the total ({agg_alias[0]}).",
                                    "hi": f"ORDER BY {m.group(2)} ko total ({agg_alias[0]}) samjha."})
                changed = True
            else:
                out.append(raw)
        if changed:
            q2 = q2[:oa] + ",".join(out) + q2[ob:]
    return q2


# ---- R5 ---------------------------------------------------------------------------------------------------------------
def _case_compare(q: str, engine: str | None, findings: list, assumptions: list) -> str:
    from app.products.dbaba.dbknow import engines as E

    fam = E.family(engine) or ("sqlserver" if engine == "sqlserver" else None)
    s = _mask(q)
    out, last, said = [], 0, False
    for m in CASE_CMP.finditer(q):
        if s[m.start()] != q[m.start()] or s[m.start():m.start() + 5].lower() not in ("upper", "lower"):
            continue                                          # inside a string or a comment
        fn, col, neg, op, lit = m.group(1).upper(), m.group(2), m.group(3) or "", m.group(4).lower(), m.group(5)
        lead_pct = lit.startswith("'%")
        new = None
        if fam in ("mysql", "sqlserver"):
            new = f"{col} {neg.upper()}{'LIKE' if op == 'like' else '='} {lit.lower()}"
            if not said:
                coll = "a ..._ci collation" if fam == "mysql" else "a _CI_ collation"
                assumptions.append({"en": f"Dropping {fn}() relies on {col} using the default case-insensitive collation "
                                          f"({coll}); with a case-sensitive one, keep the function.",
                                    "hi": f"{fn}() hataana {col} ke default case-insensitive collation pe tikta hai; "
                                          "case-sensitive collation ho to function rehne do."})
                said = True
        elif fam == "postgresql" and op == "like":
            new = f"{col} {neg.upper()}ILIKE {lit.lower()}"
        why_en = f"{fn}({col}) runs on every row, so an index on {col} can't be used. " + {
            "mysql": f"MySQL/MariaDB compare text case-insensitively by default, so plain {col} gives the same rows.",
            "sqlserver": f"SQL Server's default collation is case-insensitive, so plain {col} gives the same rows.",
            "postgresql": f"PostgreSQL compares case-sensitively: use ILIKE, or an index on {fn}({col})."}.get(
            fam or "", "MySQL and SQL Server: drop the function (their default collation ignores case). PostgreSQL: use ILIKE.")
        why_hi = f"{fn}({col}) har row pe chalta hai, isliye {col} ka index kaam nahi aata. " + {
            "mysql": "MySQL/MariaDB default mein case ignore karte hain, sirf column likhne se wahi rows aati hain.",
            "sqlserver": "SQL Server ka default collation case ignore karta hai, sirf column likhne se wahi rows aati hain.",
            "postgresql": f"PostgreSQL case dekhta hai: ILIKE likho, ya {fn}({col}) pe index banao."}.get(
            fam or "", "MySQL aur SQL Server: function hata do. PostgreSQL: ILIKE likho.")
        if lead_pct:
            why_en += (" A pattern that starts with % can't use an index on any database; if this search runs often, keep that "
                       "part (e.g. the email domain) in its own indexed column.")
            why_hi += (" % se shuru hone wala pattern kisi database pe index use nahi kar sakta; ye search baar baar chalti hai to "
                       "wo hissa (jaise email domain) alag indexed column mein rakho.")
        findings.append(_f("check", "sargable", f"{fn}({col}) keeps an index on {col} from being used",
                           f"{fn}({col}) ki wajah se {col} ka index kaam nahi aata", m.group(0), why_en, why_hi,
                           applied=new is not None))
        if new:
            out.append(q[last:m.start()] + new)
            last = m.end()
    return "".join(out) + q[last:] if out else q


def _scalar_minmax(item: str) -> bool:
    """SQLite's max(a, b) / min(a, b): two or more arguments make it the row-by-row function, not a total."""
    m = re.fullmatch(r"\s*(max|min)\s*\(([\s\S]*)\)(\s+(as\s+)?[A-Za-z_]\w*)?\s*", item, re.I)
    return bool(m) and len(_split_top(m.group(2))) > 1


# ---- R6. a plain column beside a total with no GROUP BY: grouped by that column -------------------------------------
def _missing_group(q: str, findings: list) -> str:
    s, cl = _parts(q)
    if "group by" in cl or "select" not in cl or re.search(r"\bover\s*(\(|[A-Za-z_])", s, re.I):
        return q                                  # a window total (OVER (...) / OVER w) sits beside plain columns fine
    a, b = cl["select"]
    items = [(o, it) for o, it in _split_top(s[a:b])]
    plain, aggs = [], 0
    for o, it in items:
        raw = q[a + o:a + o + len(it)].strip()
        if re.match(r"distinct\b", raw, re.I):
            return q
        if AGG.search(it) and not _scalar_minmax(it):
            aggs += 1
            continue
        expr = re.sub(r"\s+(?:as\s+)?[A-Za-z_]\w*$", "", raw, flags=re.I) if re.search(r"\s", raw) else raw
        if expr == "*" or expr.endswith(".*") or re.fullmatch(r"'.*'|\d+(\.\d+)?", expr):
            return q
        plain.append(expr)
    if not aggs or not plain:
        return q
    cut = min((cl[k][0] for k in ("having", "order by", "limit") if k in cl), default=None)
    group = "GROUP BY " + ", ".join(plain)
    if cut is None:
        body = q.rstrip()
        semi = body.endswith(";")
        q2 = body.rstrip(";").rstrip() + "\n" + group + (";" if semi else "")
    else:
        kw_at = max(s.lower().rfind(k, 0, cut) for k in ("having", "order", "limit"))
        q2 = q[:kw_at] + group + "\n" + q[kw_at:]
    findings.append(_f("error", "group", f"{', '.join(plain)} is shown beside a total but there is no GROUP BY",
                       f"{', '.join(plain)} total ke saath dikhaya hai par GROUP BY nahi hai", "GROUP BY",
                       "A total (COUNT, SUM, MAX…) with a plain column needs GROUP BY on that column: one row per value. "
                       "PostgreSQL, SQL Server and MySQL 5.7+ refuse it without; older MySQL returns one random row.",
                       "Total (COUNT, SUM, MAX…) ke saath saadha column ho to us column pe GROUP BY chahiye: har value ki ek row. "
                       "PostgreSQL, SQL Server aur MySQL 5.7+ iske bina mana karte hain."))
    return q2


# ---- R7. a total inside WHERE with no GROUP BY: the total of the whole table, as a sub-select ------------------------
def _total_in_where(q: str, findings: list) -> str:
    s, cl = _parts(q)
    if "where" not in cl or "group by" in cl or "from" not in cl:
        return q
    fa, fb = cl["from"]
    src = SOURCE.match(q[fa:fb].strip().rstrip(";"))
    if not src or len(_split_top(s[fa:fb])) > 1:
        return q
    table = src.group(1) + (f" {src.group(2)}" if src.group(2) else "")
    wa, wb = cl["where"]
    w = q[wa:wb]
    ms = list(re.finditer(r"\b(avg|sum|min|max|count)\s*\(([^()]*)\)", _mask(w), re.I))
    if not ms:
        return q
    out, last = [], 0
    for m in ms:
        inner = w[m.start():m.end()]
        out.append(w[last:m.start()] + f"(SELECT {inner} FROM {table})")  # nosec B608 - the corrected query shown to the person; never run
        last = m.end()
    nw = "".join(out) + w[last:]
    findings.append(_f("error", "where", "A total (AVG, SUM…) can't be used inside WHERE",
                       "Total (AVG, SUM…) WHERE ke andar nahi chal sakta", w.strip()[:60],
                       "WHERE looks at one row at a time, before any total exists, so every database refuses it. To compare "
                       "each row with the total of the whole table, compute the total in a sub-select.",
                       "WHERE ek row dekhta hai, total banne se pehle, isliye har database mana karta hai. Har row ko poori table "
                       "ke total se milana ho to total ek sub-select mein nikalo."))
    return q[:wa] + nw + q[wb:]


# ---- R8. "text" compared with a column: a string in MySQL, a column name in PostgreSQL and SQL Server ----------------
def _double_quoted(q: str, engine: str | None, findings: list) -> str:
    if engine not in ("postgresql", "sqlserver"):
        return q
    s = _mask(q)
    if re.search(r'"\s*\.|\.\s*"|(?:select|from|join|by)\s+"', s, re.I):
        return q                                          # double quotes used for names in this query: leave them
    rx = re.compile(r'((?:[A-Za-z_]\w*\.)?[A-Za-z_]\w*\s*(?:=|<>|!=|\blike\b|\bin\s*\()\s*)"([^"\n]*)"', re.I)
    if not rx.search(q):
        return q
    q2 = rx.sub(lambda m: m.group(1) + "'" + m.group(2).replace("'", "''") + "'", q)
    name = "PostgreSQL" if engine == "postgresql" else "SQL Server"
    findings.append(_f("error", "quotes", f'"text" in double quotes is a column name in {name}',
                       f'"text" double quotes mein {name} mein column ka naam hota hai', '"..."',
                       f"In {name} double quotes name a column or table; text values go in single quotes ('home'). "
                       "MySQL accepts both, so a query copied from MySQL breaks here.",
                       f"{name} mein double quotes column/table ka naam hote hain; text value single quotes mein ('home'). "
                       "MySQL dono maanta hai, isliye MySQL se copy ki query yahan tootti hai."))
    return q2


def _null_compare(q: str) -> str:
    """'= NULL' / '<> NULL' anywhere in a SELECT (sub-selects too): never true, IS [NOT] NULL is the only reading."""
    s = _mask(q)
    if not re.match(r"\s*(select|with)\b", s, re.I):
        return q
    out, last = [], 0
    for m in re.finditer(r"(!=|<>|=)\s*null\b", s, re.I):
        if re.search(r"\bset\s+[^;]*$", s[:m.start()], re.I):
            continue
        out.append(q[last:m.start()] + ("IS NOT NULL" if m.group(1) in ("!=", "<>") else "IS NULL"))
        last = m.end()
    return "".join(out) + q[last:] if out else q


def _simple(q: str) -> bool:
    s = _mask(q)
    if ";" in s.rstrip().rstrip(";"):
        return False
    return bool(re.match(r"\s*select\b", s, re.I)) and not re.search(r"\(\s*select\b|\bunion\b|\bintersect\b|\bexcept\b", s, re.I)


def repair(sql: str, out: dict, engine: str | None = None) -> dict:
    """Adds the whole-query fixes to a check() result in place: corrected, the new findings, assumptions and what is left."""
    base = out.get("corrected") or sql
    findings, notes, assumptions = [], [], []
    q = _null_compare(base)
    if _simple(q):
        steps = (lambda x: _double_quoted(x, engine, findings), lambda x: _comma_join(x, notes, assumptions),
                 lambda x: _having_rows(x, notes), lambda x: _star_group(x, findings, assumptions),
                 lambda x: _missing_group(x, findings), lambda x: _case_compare(x, engine, findings, assumptions),
                 lambda x: _total_in_where(x, findings))
    else:
        steps = ()
    for step in steps:
        try:
            q = step(q)
        except Exception:  # noqa: BLE001 - one family failing must never lose the checker's own answer
            continue
    if re.sub(r"\s+", " ", q).strip() == re.sub(r"\s+", " ", base).strip() and not findings:
        return out
    have = {(f["topic"], f["title_en"]) for f in out.get("findings", [])}
    out["findings"] = list(out.get("findings", [])) + [f for f in findings if (f["topic"], f["title_en"]) not in have]
    if q != base:
        from app.products.dbaba.sqlcorrect import check

        try:
            again = check(q, _again=True)["findings"]
        except Exception:  # noqa: BLE001
            again = None
        if again is not None and any(f["kind"] == "error" for f in again):
            return out                                    # our rewrite must never leave a query that can't run
        out["corrected"] = q
        out["left"] = [{"title_en": f["title_en"], "title_hi": f["title_hi"]} for f in (again or [])
                       if f["kind"] in ("error", "wrong")]
        if not re.search(r"select\s+(?:distinct\s+)?(?:\w+\.)?\*", _mask(q), re.I):
            for f in out["findings"]:
                if f["topic"] == "star_join":
                    f["applied"] = True
    if assumptions and out.get("corrected") == q:
        out["assumptions"] = list(out.get("assumptions", [])) + assumptions
    order = {"error": 0, "wrong": 1, "check": 2}
    out["findings"].sort(key=lambda f: order.get(f["kind"], 3))
    return out
