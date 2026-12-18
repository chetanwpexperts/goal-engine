"""Whole-query repair: after the checker has named the mistakes, write the query out with every safe fix applied, so a person
who pastes a query (with or without a word about it) gets all of it fixed, not only the one line they asked about.

Families, each a general rule (none is tied to one query):
  R1. comma join with no link     -> JOIN ... ON <the WHERE link, or the usual key, said as a guess>
  R2. HAVING on a per-row column  -> moved to WHERE (HAVING keeps only conditions on totals)
  R3. SELECT * with GROUP BY      -> the grouped columns, plus the totals with a name
  R4. ORDER BY <number> over *    -> ORDER BY the total's name (a number counted the columns * expanded into)
  R5. UPPER()/LOWER(col) LIKE     -> the database's own case-insensitive form, so an index on col can be used
  R6. x.k IN (SELECT key FROM t WHERE c) with t already joined on x.k = t.key -> c said on the joined t (one lookup, not two)
  R7. ORDER BY RAND() with an OFFSET -> the OFFSET dropped (any page of a random order is a random page)
  R8. SELECT * across a join      -> the first table's columns and the other tables' columns the query itself uses,
                                     only when another fix already changes the result (else same rows, same columns)
  R9. LIKE '%x' / '%x%'           -> said, with the index that can serve it (a query alone can't)
  R10. col BETWEEN 'day' AND 'day' -> col >= first day AND col < the day after (whole last day on a DATETIME, same rows on a DATE)
  R11. code/phone/PIN column = 123 -> the value in quotes (right on a text column and on a number column alike)
  R12. GROUP BY t.key beside other t columns -> those columns added (same groups when it is the key; SQL Server needs it)

Only a plain single SELECT is rewritten (no CTEs or UNION, and no sub-select outside its WHERE): anything else keeps the
checker's own answer.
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


# ---- R6 ---------------------------------------------------------------------------------------------------------------
def _in_joined(q: str, findings: list, assumptions: list) -> str:
    s, cl = _parts(q)
    if "from" not in cl or "where" not in cl:
        return q
    a, b = cl["from"]
    joined = {}
    for m in re.finditer(r"\bjoin\s+([A-Za-z_][\w.]*)(?:\s+(?:as\s+)?([A-Za-z_]\w*))?\s+on\s+(.*?)(?=\bjoin\b|$)", q[a:b], re.I | re.S):
        al = m.group(2) if m.group(2) and m.group(2).lower() not in RESERVED else m.group(1).split(".")[-1]
        joined[al.lower()] = (m.group(1).split(".")[-1].lower(), al, m.group(3))
    parts = _where_parts(q)
    if not parts or not joined:
        return q
    out, changed = [], False
    for p in parts:
        m = re.match(r"^\(?\s*([A-Za-z_]\w*)\.([A-Za-z_]\w*)\s+in\s*\(\s*select\s+([A-Za-z_]\w*)\s+from\s+([A-Za-z_][\w.]*)"
                     r"(?:\s+(?:as\s+)?([A-Za-z_]\w*))?\s+where\s+(.+?)\s*\)\s*\)?$", p, re.I | re.S)
        hit = None
        if m and not re.search(r"\b(?:select|join|group|having|limit|union|or)\b", _mask(m.group(6)), re.I):
            for al, (tname, alias, on) in joined.items():
                if tname != m.group(4).split(".")[-1].lower():
                    continue
                eq = rf"\b{re.escape(m.group(1))}\.{re.escape(m.group(2))}\s*=\s*{re.escape(alias)}\.{re.escape(m.group(3))}\b|" \
                     rf"\b{re.escape(alias)}\.{re.escape(m.group(3))}\s*=\s*{re.escape(m.group(1))}\.{re.escape(m.group(2))}\b"
                if re.search(eq, on, re.I):
                    hit = alias
        if not hit:
            out.append(p)
            continue
        inner_al = m.group(5) if m.group(5) and m.group(5).lower() not in RESERVED else None
        cond = m.group(6)
        if inner_al:
            cond = re.sub(rf"\b{re.escape(inner_al)}\.", f"{hit}.", cond)
        cond = re.sub(r"(?<![\w.'])([A-Za-z_]\w*)(?=\s*(?:!=|<>|=|<|>|\bis\b|\bin\b|\blike\b|\bbetween\b|\bnot\b))",
                      lambda x: x.group(1) if x.group(1).lower() in ("not", "and", "null") else f"{hit}.{x.group(1)}", cond, flags=re.I)
        out.append(cond.strip())
        changed = True
        findings.append(_f("check", "in_joined", f"{m.group(4)} is read twice: once joined, once in the IN (SELECT ...)",
                           f"{m.group(4)} do baar padhi ja rahi hai: ek baar JOIN mein, ek baar IN (SELECT ...) mein",
                           re.sub(r"\s+", " ", p)[:90],
                           f"The JOIN already brings the {m.group(4)} row whose {m.group(3)} = {m.group(1)}.{m.group(2)}, so the "
                           f"sub-select's condition can be checked on that row ({cond.strip()}) instead of searching "
                           f"{m.group(4)} a second time. Same rows when {m.group(3)} is {m.group(4)}'s key.",
                           f"JOIN pehle se {m.group(4)} ki wo row laata hai jiska {m.group(3)} = {m.group(1)}.{m.group(2)}, isliye "
                           f"sub-select wali condition usi row pe lagao ({cond.strip()}), {m.group(4)} dobara mat padho. "
                           f"Rows wahi rahengi jab {m.group(3)} {m.group(4)} ki key ho."))
    return _set_where(q, out) if changed else q


# ---- R7 ---------------------------------------------------------------------------------------------------------------
RANDOM = r"(?:rand|random|newid)\s*\(\s*\)"


def _random_offset(q: str, findings: list) -> str:
    s, cl = _parts(q)
    if "order by" not in cl or not re.fullmatch(rf"\s*{RANDOM}\s*(?:asc|desc)?\s*;?\s*", s[cl["order by"][0]:cl["order by"][1]], re.I):
        return q
    fn = re.search(RANDOM, s[cl["order by"][0]:cl["order by"][1]], re.I).group(0)
    findings.append(_f("check", "random_sort", f"ORDER BY {fn} gives every row a random number and sorts them all",
                       f"ORDER BY {fn} har row ko random number deke sab sort karta hai", f"ORDER BY {fn}",
                       f"To pick a few random rows, ORDER BY {fn} still reads and sorts every row that passes the WHERE, so it "
                       f"slows down as the table grows. For a few random rows from a big table, pick random key values instead "
                       f"(for example WHERE id >= a random number between MIN(id) and MAX(id), ORDER BY id LIMIT n), or keep "
                       f"{fn} only on a small filtered set. If you didn't mean random rows, sort by a real column.",
                       f"Kuch random rows ke liye bhi ORDER BY {fn} WHERE se bachi har row padh ke sort karta hai, isliye table "
                       f"badhne pe slow hota hai. Badi table se kuch random rows chahiye to random key value chuno (jaise id >= "
                       f"MIN(id) aur MAX(id) ke beech ka random number, ORDER BY id LIMIT n). Random nahi chahiye tha to asli "
                       f"column se sort karo.", applied=False))
    lim = re.search(r"\blimit\s+(\d+)\s*,\s*(\d+)|\blimit\s+(\d+)\s+offset\s+(\d+)", s, re.I)
    off = re.search(r"\boffset\s+(\d+)\s+rows?\b(?:\s+fetch\s+(?:next|first)\s+(\d+)\s+rows?\s+only)?", s, re.I)
    if lim:
        n, skip = (lim.group(2), lim.group(1)) if lim.group(1) else (lim.group(3), lim.group(4))
        q = q[:lim.start()] + f"LIMIT {n}" + q[lim.end():]
    elif off and off.group(2):
        skip, n = off.group(1), off.group(2)
        q = q[:off.start()] + f"OFFSET 0 ROWS FETCH NEXT {n} ROWS ONLY" + q[off.end():]
    else:
        return q
    findings.append(_f("check", "random_offset", f"OFFSET {skip} after a random order adds nothing",
                       f"Random order ke baad OFFSET {skip} kuch nahi deta", f"OFFSET {skip}",
                       f"Rows in random order are random at any position, so skipping {skip} of them gives {n} random rows just "
                       f"like the first {n} do, after reading {skip} more. The OFFSET is dropped.",
                       f"Random order mein har jagah ki rows random hi hain, isliye {skip} chhod ke bhi {n} random rows hi milti "
                       f"hain, bas {skip} rows zyada padh ke. OFFSET hata diya."))
    return q


# ---- R8 ---------------------------------------------------------------------------------------------------------------
def _star_join(q: str, assumptions: list) -> str:
    s, cl = _parts(q)
    if "select" not in cl or "from" not in cl or "group by" in cl:
        return q
    sa, sb = cl["select"]
    if not re.fullmatch(r"\s*(?:distinct\s+)?\*\s*", s[sa:sb], re.I):
        return q
    a, b = cl["from"]
    srcs = [(m.group(1), m.group(2)) for m in re.finditer(
        r"(?:^|,|\bjoin)\s*([A-Za-z_][\w.]*)(?:\s+(?:as\s+)?(?!on\b|join\b|inner\b|left\b|right\b|where\b)([A-Za-z_]\w*))?",
        q[a:b], re.I)]
    if len(srcs) < 2 or any(not al for _t, al in srcs) or re.search(r"\(\s*select\b", q[a:b], re.I):
        return q
    first = srcs[0][1]
    keys = set()
    for m in re.finditer(r"\b(\w+)\.(\w+)\s*=\s*(\w+)\.(\w+)", q[a:b]):
        keys |= {(m.group(1).lower(), m.group(2).lower()), (m.group(3).lower(), m.group(4).lower())}
    extra = []
    for t, al in srcs[1:]:
        for qq, c in QREF.findall(q[b:]):
            if qq.lower() == al.lower() and (al.lower(), c.lower()) not in keys and f"{al}.{c}" not in extra:
                extra.append(f"{al}.{c}")
    distinct = "DISTINCT " if re.match(r"\s*distinct\b", s[sa:sb], re.I) else ""
    q = q[:sa] + f" {distinct}{first}.*" + (", " + ", ".join(extra) if extra else "") + _tail(q[sa:sb]) + q[sb:]
    others = ", ".join(t for t, _al in srcs[1:])
    assumptions.append({
        "en": f"I listed every column of {srcs[0][0]}" + (f" and {', '.join(extra)}" if extra else "") +
              f" instead of SELECT *, which also returned every column of {others} (and two columns named id). Add the "
              f"columns of {others} you really use.",
        "hi": f"SELECT * ki jagah {srcs[0][0]} ke saare columns" + (f" aur {', '.join(extra)}" if extra else "") +
              f" likhe; * {others} ke saare columns bhi laata tha (aur id naam ke do columns). {others} ke jo columns "
              f"sach mein chahiye wo jod do."})
    return q


# ---- R9 ---------------------------------------------------------------------------------------------------------------
def _leading_wildcard(q: str, engine: str | None, findings: list) -> str:
    _s, cl = _parts(q)
    if "where" not in cl:                         # a LIKE in the SELECT list (a CASE label) reads no index: nothing to say
        return q
    a, b = cl["where"]
    m = re.search(r"([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)?)\s+like\s+'%([^'%_]+)(%?)'", q[a:b], re.I)
    if not m:
        return q
    col, text, contains = m.group(1), m.group(2), bool(m.group(3))
    bare = col.split(".")[-1]
    e = (engine or "").lower()
    if contains:
        how_en = ("a FULLTEXT index with MATCH ... AGAINST (whole words only)" if e in ("mysql", "mariadb") else
                  "a trigram index (CREATE EXTENSION pg_trgm; CREATE INDEX ... USING gin (" + bare + " gin_trgm_ops))"
                  if e == "postgresql" else "a full-text index, or a search column filled when the row is written")
        how_hi = how_en
    else:
        val = text.lstrip("@") if text.startswith("@") else text
        if e in ("mysql", "mariadb"):
            gen = (f"ALTER TABLE <table> ADD COLUMN {bare}_end VARCHAR(255) AS (SUBSTRING_INDEX({bare}, '@', -1)) STORED, "
                   f"ADD INDEX ({bare}_end); then WHERE {bare}_end = '{val}'") if text.startswith("@") else \
                  (f"ALTER TABLE <table> ADD COLUMN {bare}_rev VARCHAR(255) AS (REVERSE({bare})) STORED, ADD INDEX ({bare}_rev); "
                   f"then WHERE {bare}_rev LIKE '{text[::-1]}%'")
        elif e == "postgresql":
            gen = (f"CREATE INDEX ON <table> (split_part({bare}, '@', 2)); then WHERE split_part({bare}, '@', 2) = '{val}'"
                   if text.startswith("@") else f"CREATE INDEX ON <table> (reverse({bare}) text_pattern_ops); then WHERE "
                   f"reverse({bare}) LIKE '{text[::-1]}%'")
        else:
            gen = f"a column that holds the end of {bare} (filled when the row is written), with an index, compared with ="
        how_en = how_hi = gen
    findings.append(_f("check", "leading_wildcard", f"LIKE '%{text}{'%' if contains else ''}' reads every {bare}",
                       f"LIKE '%{text}{'%' if contains else ''}' har {bare} padhta hai", m.group(0),
                       f"An index on {bare} is sorted from the first letter, and this pattern starts with %, so no index on "
                       f"{bare} can be used and every row is checked. The query alone can't fix that; what can: {how_en}.",
                       f"{bare} ka index pehle akshar se sorted hai aur ye pattern % se shuru hota hai, isliye index kaam nahi "
                       f"aata aur har row check hoti hai. Sirf query badalne se ye theek nahi hoga; ye karo: {how_hi}.",
                       applied=False))
    return q


# ---- R10. BETWEEN 'day' AND 'day': the last day whole, whatever the column holds ---------------------------------------
DATE_BETWEEN = re.compile(r"(?<![\w$.:`\"])(not\s+)?([`\"]?[A-Za-z_][\w$]*[`\"]?(?:\.[`\"]?[A-Za-z_][\w$]*[`\"]?)?)\s+(not\s+)?between\s+"
                          r"(date\s+)?'(\d{4}-\d{2}-\d{2})'\s+and\s+(date\s+)?'(\d{4}-\d{2}-\d{2})'", re.I)


def _date_end(q: str, findings: list, assumptions: list) -> str:
    """col BETWEEN '2026-12-01' AND '2026-12-18' stops at 00:00 on the 18th when col holds a time; col >= first day AND
    col < the day after the last gives the whole last day on a DATETIME / TIMESTAMP, and exactly the same rows on a DATE."""
    import datetime as _dt

    from app.products.dbaba.sqlverify import column_family

    s = _mask(q)
    dep = _depths(s)
    _s, cl = _parts(q)
    wparts_ok = "where" in cl and _where_parts(q) is not None
    out, last = [], 0
    for m in DATE_BETWEEN.finditer(q):
        if s[m.start(2)] != q[m.start(2)] or m.group(1) or m.group(3):
            continue                                      # inside a string or comment, or NOT BETWEEN: left as it is
        col = m.group(2)
        if col.lower() in RESERVED or col.lower() in ("and", "or", "not", "date", "between"):
            continue
        qual, name = (col.split(".", 1) if "." in col else (None, col))
        fam = column_family(qual.strip('`"') if qual else None, name.strip('`"'))
        if fam in ("date", "number"):
            continue                                      # the schema says a plain day (same rows) or not a date at all
        try:
            nxt = (_dt.date.fromisoformat(m.group(7)) + _dt.timedelta(days=1)).isoformat()
            if _dt.date.fromisoformat(m.group(5)) > _dt.date.fromisoformat(m.group(7)):
                continue                                  # high before low: the checker's own BETWEEN rule says it
        except ValueError:
            continue
        lo, hi = (m.group(4) or "") + f"'{m.group(5)}'", (m.group(6) or "") + f"'{nxt}'"
        new = f"{col} >= {lo} AND {col} < {hi}"
        whole_part = wparts_ok and dep[m.start()] == 0 and cl["where"][0] <= m.start() < cl["where"][1]
        if not whole_part:
            new = f"({new})"
        out.append(q[last:m.start()] + new)
        last = m.end()
        short = name.strip('`"')
        findings.append(_f("check", "date_range", f"BETWEEN ... AND '{m.group(7)}' stops at 00:00 on {m.group(7)}",
                           f"BETWEEN ... AND '{m.group(7)}' {m.group(7)} ko 00:00 pe ruk jata hai", m.group(0),
                           f"If {short} stores a time too (DATETIME / TIMESTAMP), '{m.group(7)}' means {m.group(7)} 00:00:00, so "
                           f"everything later that day is left out, with no error. {new.strip('()')} covers the whole last day, and "
                           f"gives exactly the same rows if {short} is a plain DATE, so it is right either way.",
                           f"Agar {short} mein time bhi hai (DATETIME / TIMESTAMP) to '{m.group(7)}' ka matlab {m.group(7)} 00:00:00 "
                           f"hai, aur us din ka baaki hissa bina error chhoot jata hai. {new.strip('()')} poora aakhri din leta hai, "
                           f"aur {short} DATE ho to bhi wahi rows deta hai."))
    if not out:
        return q
    assumptions.append({"en": "I took the date range to include the whole last day, as BETWEEN with dates usually means.",
                        "hi": "Date range mein aakhri poora din shaamil maana, jaise BETWEEN dates ka aam matlab hota hai."})
    return "".join(out) + q[last:]


# ---- R11. a code-like column (code, phone, PIN, zip, SKU ...) compared with a bare number: the value in quotes ---------
CODE_WORDS = {"code", "phone", "mobile", "zip", "zipcode", "pin", "pincode", "postal", "postcode", "sku", "isbn", "aadhaar",
              "aadhar", "barcode", "ean", "upc", "imei", "msisdn", "gstin", "ifsc", "telephone", "tel", "cell"}
NOT_CODE_END = {"id", "count", "type", "qty", "amount", "len", "length", "total", "flag", "status", "level", "len"}
CODE_CMP = re.compile(r"(?<![\w$.:`\"'])([`\"]?[A-Za-z_][\w$]*[`\"]?(?:\.[`\"]?[A-Za-z_][\w$]*[`\"]?)?)\s*(=|<>|!=)\s*(\d+)(?![\w.'])"
                      r"|(?<![\w$.:`\"'])([`\"]?[A-Za-z_][\w$]*[`\"]?(?:\.[`\"]?[A-Za-z_][\w$]*[`\"]?)?)\s+(not\s+)?in\s*\("
                      r"(\s*\d+(?:\s*,\s*\d+)*\s*)\)", re.I)


def _code_words(name: str) -> list[str]:
    name = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name.strip('`"'))
    return [w for w in re.split(r"[_$\d]+", name.lower()) if w]


def _code_number(q: str, findings: list, assumptions: list) -> str:
    """EmployeeCode = 10492: a code is text in most tables. A bare number makes MySQL/MariaDB turn every row's text into a
    number (no index, and '010492' matches too), PostgreSQL refuses it and SQL Server fails on any code with a letter. In
    quotes it is right on both kinds of column: on a number column every database reads '10492' as 10492."""
    from app.products.dbaba.sqlverify import column_family

    s = _mask(q)
    out, last, cols = [], 0, []
    for m in CODE_CMP.finditer(q):
        col = m.group(1) or m.group(4)
        at = m.start(1) if m.group(1) else m.start(4)
        if s[at] != q[at]:
            continue                                      # inside a string or a comment
        qual, name = (col.split(".", 1) if "." in col else (None, col))
        words = _code_words(name)
        if not words or not (set(words) & CODE_WORDS) or words[-1] in NOT_CODE_END:
            continue
        if column_family(qual.strip('`"') if qual else None, name.strip('`"')) == "number":
            continue                                      # the schema says it is a number column: nothing to change
        if m.group(1):
            new = f"{col} {m.group(2)} '{m.group(3)}'"
        else:
            vals = ", ".join(f"'{v.strip()}'" for v in m.group(6).split(","))
            new = f"{col} {(m.group(5) or '').upper()}IN ({vals})"
        out.append(q[last:m.start()] + new)
        last = m.end()
        cols.append(name.strip('`"'))
        findings.append(_f("check", "implicit_cast", f"{name.strip(chr(96) + chr(34))} looks like a code but is compared with a number",
                           f"{name.strip(chr(96) + chr(34))} code jaisa hai par number se compare ho raha hai", m.group(0),
                           f"Codes, phone numbers and PINs are usually stored as text. If {name.strip(chr(96) + chr(34))} is text, a bare "
                           "number makes MySQL/MariaDB turn every row's value into a number: the index can't be used, and values like "
                           "'010492' or '10492 ' match too. PostgreSQL refuses it (error 42883) and SQL Server fails on the first value "
                           "that isn't a number. In quotes it is right on both kinds of column: on a number column the database reads "
                           f"the quoted value as a number. Fixed: {new}.",
                           f"Code, phone aur PIN aksar text mein rakhe jaate hain. {name.strip(chr(96) + chr(34))} text ho to bina quotes "
                           "ke number se MySQL/MariaDB har row ko number banate hain: index kaam nahi aata aur '010492' jaisi values bhi "
                           "mil jaati hain. PostgreSQL error deta hai aur SQL Server pehli non-number value pe fail hota hai. Quotes mein "
                           f"dono tarah ke column pe sahi hai. Theek kiya: {new}."))
    if not out:
        return q
    who = ", ".join(dict.fromkeys(cols))
    assumptions.append({"en": f"I put the value for {who} in quotes. If your codes are saved with leading zeros (like 010492), "
                              "write the code exactly as it is saved.",
                        "hi": f"{who} ki value quotes mein likhi. Aapke codes aage zero ke saath save hain (jaise 010492) to code "
                              "bilkul waise hi likho jaise save hai."})
    return "".join(out) + q[last:]


# ---- R12. GROUP BY the key with other columns of that table beside it: those columns grouped too ---------------------
def _partial_group(q: str, out: dict, findings: list, assumptions: list, engine: str | None = None) -> str:
    """SELECT u.id, u.dept, COUNT(*) ... GROUP BY u.id: MySQL 5.7+ and PostgreSQL accept it only when u.id really is the
    table's key; SQL Server refuses it always. Adding u.dept to GROUP BY gives the same groups when u.id is the key, and
    runs on every engine. When the checker already called a column ungrouped (the GROUP BY column isn't plainly the key),
    the same fix is made and said as a choice: one row per combination, every shown column grouped."""
    seen = [f for f in (out.get("findings") or []) + findings if f.get("topic") == "group"]
    ungrouped = [f for f in seen if f.get("title_en") == "Columns in SELECT that aren't grouped"]
    if any(f not in ungrouped and " is multiplied by " not in f.get("title_en", "") for f in seen):
        return q                                          # (a total repeated by a join is its own matter: neither helps nor hurts)
    s, cl = _parts(q)
    if "group by" not in cl or "select" not in cl or re.search(r"\bover\s*(\(|[A-Za-z_])", s, re.I):
        return q
    ga, gb = cl["group by"]
    while gb > ga and (s[gb - 1].isspace() or s[gb - 1] == ";"):
        gb -= 1                                           # the body without its trailing ';' and spaces
    gtext = s[ga:gb]
    if re.search(r"\b(rollup|cube|grouping\s+sets)\b", gtext, re.I) or re.search(r"\bdistinct\b", s[:cl["select"][1]], re.I):
        return q
    groups = [x.strip() for _o, x in _split_top(gtext)]
    if any(g.isdigit() for g in groups):
        return q
    gnorm = {re.sub(r"[\s`\"]", "", g).lower() for g in groups}
    gcols = {g.split(".")[-1] for g in gnorm}
    a, b = cl["select"]
    add, aggs = [], 0
    for o, it in _split_top(s[a:b]):
        raw = q[a + o:a + o + len(it)].strip()
        if AGG.search(it) and not _scalar_minmax(it):
            aggs += 1
            continue
        alias = re.search(r"\s(?:as\s+)?([A-Za-z_]\w*)$", raw, re.I)
        expr = re.sub(r"\s+(?:as\s+)?[A-Za-z_]\w*$", "", raw, flags=re.I) if re.search(r"\s", raw) else raw
        if expr == "*" or expr.endswith(".*"):
            return q
        if re.fullmatch(r"'.*'|\d+(\.\d+)?|null|true|false", expr, re.I):
            continue
        n = re.sub(r"[\s`\"]", "", expr).lower()
        if n in gnorm or (alias and alias.group(1).lower() in gnorm):
            continue
        if re.fullmatch(r"[a-z_]\w*", n) and n in gcols:
            continue                                      # a bare name that GROUP BY has with its table in front
        if "." not in n and re.fullmatch(r"[a-z_]\w*", n) is None:
            return q                                      # an expression: left to the checker
        add.append(expr)
    if not add or not aggs:
        return q
    if ungrouped:
        for f in ungrouped:
            f["applied"] = True
        assumptions.append({"en": f"I added {', '.join(add)} to GROUP BY, so there is one row for each "
                                  f"{', '.join(groups + add)} and every column you show is grouped. If you wanted one row per "
                                  f"{', '.join(groups)}, take {', '.join(add)} out of SELECT instead.",
                            "hi": f"{', '.join(add)} ko GROUP BY mein joda, ab har {', '.join(groups + add)} ki ek row. Har "
                                  f"{', '.join(groups)} ki ek row chahiye thi to {', '.join(add)} ko SELECT se hata do."})
        return q[:ga] + " " + q[ga:gb].strip() + ", " + ", ".join(add) + q[gb:]
    if len(add) > 2 and engine != "sqlserver":
        return q        # a wide report grouped by its key runs as written on MySQL/PostgreSQL: not forced into a long GROUP BY
    findings.append(_f("check", "group_key", f"{', '.join(add)} is shown but not in GROUP BY",
                       f"{', '.join(add)} dikhaya hai par GROUP BY mein nahi hai", "GROUP BY " + q[ga:gb].strip(),
                       f"MySQL 5.7+ and PostgreSQL accept this only when {', '.join(groups)} is the table's own key (then each group has "
                       f"one {', '.join(add)}). If it isn't, MySQL stops with error 1055 and MariaDB shows any one value; SQL Server "
                       f"refuses it always. Grouping by {', '.join(groups + add)} gives the same rows when it is the key, and runs on "
                       "every database.",
                       f"MySQL 5.7+ aur PostgreSQL ise tabhi maante hain jab {', '.join(groups)} table ki apni key ho. Nahi to MySQL "
                       f"error 1055 deta hai aur MariaDB koi bhi ek value dikhata hai; SQL Server hamesha mana karta hai. "
                       f"{', '.join(groups + add)} se group karo: key ho to wahi rows, aur har database pe chalta hai."))
    return q[:ga] + " " + q[ga:gb].strip() + ", " + ", ".join(add) + q[gb:]


def _from_plain(q: str) -> bool:
    """A single SELECT whose only sub-selects sit in its WHERE: the top-level clauses can still be rewritten."""
    s, cl = _parts(q)
    if ";" in s.rstrip().rstrip(";") or not re.match(r"\s*select\b", s, re.I) or \
            re.search(r"\bunion\b|\bintersect\b|\bexcept\b", s, re.I) or "where" not in cl:
        return False
    a, b = cl["where"]
    outside = s[:a] + s[b:]
    return not re.search(r"\(\s*select\b", outside, re.I)


def _simple(q: str) -> bool:
    s = _mask(q)
    if ";" in s.rstrip().rstrip(";"):
        return False
    return bool(re.match(r"\s*select\b", s, re.I)) and not re.search(r"\(\s*select\b|\bunion\b|\bintersect\b|\bexcept\b", s, re.I)


def _mark_done(out: dict) -> dict:
    """A 'to check' finding whose evidence the corrected query no longer holds was put right in it: say so."""
    c = re.sub(r"\s+", " ", out.get("corrected") or "").lower()
    if c:
        for f in out.get("findings") or []:
            ev = re.sub(r"\s+", " ", f.get("evidence") or "").strip().lower()
            if f["kind"] == "check" and f.get("applied") is None and len(ev) > 6 and ev not in c:
                f["applied"] = True
    return out


def _rows_change(out: dict, findings: list) -> bool:
    """True when a fix already applied changes what the query returns (a wrong result put right). Only then may the
    column list change too; a query that only gets faster must give exactly the same rows and columns."""
    return any(f.get("kind") == "wrong" and f.get("applied") is not False
               for f in list(out.get("findings") or []) + findings)


def repair(sql: str, out: dict, engine: str | None = None) -> dict:
    """Adds the whole-query fixes to a check() result in place: corrected, the new findings, assumptions and what is left."""
    return _mark_done(_repair(sql, out, engine))


def _repair(sql: str, out: dict, engine: str | None = None) -> dict:
    base = out.get("corrected") or sql
    findings, notes, assumptions = [], [], []
    q = _null_compare(base)
    tail = (lambda x: _in_joined(x, findings, assumptions), lambda x: _random_offset(x, findings),
            lambda x: _star_join(x, assumptions) if _rows_change(out, findings) else x,
            lambda x: _leading_wildcard(x, engine, findings), lambda x: _date_end(x, findings, assumptions),
            lambda x: _code_number(x, findings, assumptions))
    if _simple(q):
        steps = (lambda x: _double_quoted(x, engine, findings), lambda x: _comma_join(x, notes, assumptions),
                 lambda x: _having_rows(x, notes), lambda x: _star_group(x, findings, assumptions),
                 lambda x: _missing_group(x, findings), lambda x: _partial_group(x, out, findings, assumptions, engine),
                 lambda x: _case_compare(x, engine, findings, assumptions),
                 lambda x: _total_in_where(x, findings)) + tail
    elif _from_plain(q):
        steps = (lambda x: _comma_join(x, notes, assumptions),) + tail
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
            for f in findings:                            # our rewrite must never leave a query that can't run, and a fix
                if f.get("applied"):                      # that isn't in the answer must not be called done
                    f["applied"] = None
            return out
        out["corrected"] = q
        out["left"] = [{"title_en": f["title_en"], "title_hi": f["title_hi"]} for f in (again or [])
                       if f["kind"] in ("error", "wrong")]
        if not re.search(r"select\s+(?:distinct\s+)?\*", _mask(q), re.I):
            for f in out["findings"]:
                if f["topic"] == "star_join":
                    f["applied"] = True
        if not re.search(r"\boffset\b|\blimit\s+\d+\s*,", _mask(q), re.I) or re.search(r"\boffset\s+0\s+rows\b", _mask(q), re.I):
            for f in out["findings"]:
                if f["topic"] == "keyset":
                    f["applied"] = True
        if "comma" in notes:
            for f in out["findings"]:
                if f["topic"] == "cartesian":
                    f["applied"] = True
    if assumptions and out.get("corrected") == q:
        out["assumptions"] = list(out.get("assumptions", [])) + assumptions
    order = {"error": 0, "wrong": 1, "check": 2}
    out["findings"].sort(key=lambda f: order.get(f["kind"], 3))
    return out
