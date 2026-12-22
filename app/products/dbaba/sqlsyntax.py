"""Slips that stop a statement before anything else in it can be read: an unclosed quote or bracket, a comma with nothing
after it, a misspelt keyword, GROUP / ORDER without BY, a second WHERE, a comma inside BETWEEN.

Anything else no database could parse is caught by a SQL parser (`parse_error`): it is refused only when the MySQL,
PostgreSQL, SQLite, SQL Server and Oracle grammars all refuse it, so valid SQL of one database is not called broken.

Each is refused by every database, so it is said first. Where only one repair is possible it is made and the repaired
statement is read again by the checker; where the query can't say what was meant (where does the quote close?) the problem
is named and nothing is rewritten. Only plain statements are read: strings, comments and quoted names are masked first.
"""

from __future__ import annotations

import logging
import re

import sqlglot
from sqlglot.errors import ErrorLevel, ParseError

logging.getLogger("sqlglot").setLevel(logging.CRITICAL)          # its warnings would repeat people's SQL in the logs

DIALECTS = ("mysql", "postgres", "sqlite", "tsql", "oracle", None)
OWN_GRAMMAR = re.compile(r"\.\.\.|\$\w*\$|\bq'|/\*[!+]|\{\{|\{%")             # dollar quotes, q'..', hints, templates: not judged
STATEMENT = r"\s*(?:(?:--[^\n]*\n|#[^\n]*\n|/\*.*?\*/)\s*)*\(*\s*(select|with|update|delete|insert|replace)\b"
KEYWORDS = ("select", "from", "where", "group", "order", "having", "limit", "offset", "join", "inner", "left", "right", "union",
            "between", "distinct", "update", "delete", "insert", "into", "values", "and", "like", "null", "set")
DANGLING = r"\b(where|and|or|not|on|by|set|from|join|having|limit|select|update|into|values|like|between|in)"


def parse_error(sql: str):
    """None when some database grammar reads it; else (position, the word there) of the first place it stops."""
    if not sql or len(sql) > 20000 or OWN_GRAMMAR.search(sql) or not re.match(STATEMENT, sql, re.I | re.S):
        return None
    where = None
    for d in DIALECTS:
        try:
            sqlglot.parse(sql, read=d, error_level=ErrorLevel.RAISE)
            return None
        except ParseError as exc:
            if where is None and exc.errors:
                e = exc.errors[0]
                lines = sql.split("\n")
                line = min(max(int(e.get("line") or 1), 1), len(lines))
                at = sum(len(x) + 1 for x in lines[:line - 1]) + max(int(e.get("col") or 1) - 1, 0)
                where = (min(at, max(len(sql) - 1, 0)), str(e.get("highlight") or "").strip()[:30])
        except RecursionError:
            return None
        except Exception:  # noqa: BLE001 - an unreadable quote or character
            where = where or (0, "")
    return where or (0, "")


def unread(sql: str, finding_cls):
    """The plain answer for a statement no database can read, when nothing more exact was found; None when it reads."""
    stop = parse_error(sql)
    if stop is None:
        return None
    at, word = stop
    line = sql.count("\n", 0, at) + 1
    near = f"{word!r} on line {line}" if word else f"line {line}"
    return finding_cls(
        "error", "syntax_slip", f"Syntax error near {near}", f"Line {line} par syntax error" + (f" ({word!r} ke paas)" if word else ""),
        re.sub(r"\s+", " ", sql[max(0, at - 20):at + 30]).strip(),
        "A database stops here and runs nothing. Look at this spot and just before it for a missing comma, bracket, quote "
        "or keyword, then paste it again.",
        "Database yahin ruk jaata hai. Is jagah aur thoda pehle comma, bracket, quote ya keyword check karo, phir dobara paste karo.")


def slip_repair(sql: str, finding_cls):
    """(findings, repaired statement) for misspelt keywords anywhere in an unreadable statement; None when that isn't it."""
    if parse_error(sql) is None:
        return None
    slips = keyword_slips(sql, _mask(sql))
    if not slips:
        return None
    found, out = [], sql
    for a, b, typed, kw in slips:
        found.append(finding_cls(
            "error", "syntax_slip", f"Expected {kw.upper()} instead of {typed}", f"{typed} ki jagah {kw.upper()} chahiye",
            re.sub(r"\s+", " ", sql[max(0, a - 20):a + 30]).strip(),
            f"{typed} isn't a keyword, so the statement can't be read. Write {kw.upper()}.",
            f"{typed} keyword nahi hai, isliye query padhi nahi jaati. {kw.upper()} likho."))
    for a, b, typed, kw in sorted(slips, reverse=True):
        out = out[:a] + _cased(kw, typed) + out[b:]
    return (found, out) if parse_error(out) is None else None


def keyword_slips(sql: str, masked: str) -> list[tuple[int, int, str, str]]:
    """(start, end, typed, meant) for words that are one typing slip from a keyword and, put right, let the statement
    be read."""
    out = []
    for m in re.finditer(r"(?<![\w$.@:])[A-Za-z]{2,9}(?![\w$.(])|(?<![\w$.@:])[A-Za-z]{2,9}(?=\s*\()", masked):
        word = m.group(0)
        if word.lower() in KEYWORDS or re.search(r"\bas\s*$", masked[:m.start()], re.I):
            continue
        for kw in KEYWORDS:
            if slip_of(word, kw) and parse_error(sql[:m.start()] + kw + sql[m.end():]) is None:
                out.append((m.start(), m.end(), word, kw))
                break
        if len(out) > 3:
            break
    return out


VERB_SHAPE = {  # a statement's first word, and what must follow for a near-spelling of it to be read as that word
    "select": r"\bf(?:rom|orm|om|rm|ron|rmo)\b",
    "update": r"\bset\b",
    "delete": r"^\s*\w+\s+from\b",
    "insert": r"^\s*\w+\s+(?:ignore\s+)?into\b",
}


def slip_of(word: str, target: str) -> bool:
    """One typing slip: a letter missing, extra or wrong, or two neighbours swapped."""
    w, t = word.lower(), target
    if w == t or not w.isalpha() or abs(len(w) - len(t)) > 1:
        return False
    if len(w) == len(t):
        diff = [i for i in range(len(t)) if w[i] != t[i]]
        return len(diff) == 1 or (len(diff) == 2 and diff[1] == diff[0] + 1 and w[diff[0]] == t[diff[1]] and w[diff[1]] == t[diff[0]])
    short, long_ = (w, t) if len(w) < len(t) else (t, w)
    return any(long_[:i] + long_[i + 1:] == short for i in range(len(long_)))


def verb_slip(sql: str):
    """(start, end, typed, meant) when the first word is a misspelt SELECT / UPDATE / DELETE / INSERT."""
    m = re.match(r"\s*([A-Za-z]{4,7})\b", sql or "")
    if not m or m.group(1).lower() in VERB_SHAPE:
        return None
    for verb, shape in VERB_SHAPE.items():
        rest = sql if verb in ("delete", "insert") else sql[m.end():]
        if slip_of(m.group(1), verb) and re.search(shape, rest, re.I):
            return m.start(1), m.end(1), m.group(1), verb
    return None


def clause_slip(sql: str):
    """(start, end, typed, meant): DELETE <misspelt FROM> t, INSERT <misspelt INTO> t, and a misspelt SELECT before a
    plain value (ELECT 1). Parsers read some of these as names, so they are looked for directly."""
    for pat, meant in ((r"\s*delete\s+([A-Za-z]{3,5})\s+[\w$.`\"\[\]]+\s+(?:where|using)\b", "from"),
                       (r"\s*insert\s+([A-Za-z]{3,5})\s+[\w$.`\"\[\]]+\s*(?:\(|values\b|select\b)", "into"),
                       (r"\s*([A-Za-z]{5,7})\s+(?=\d|'|\*)", "select")):
        m = re.match(pat, sql or "", re.I)
        if m and slip_of(m.group(1), meant):
            return m.start(1), m.end(1), m.group(1), meant
    return None


def _cased(word: str, typed: str) -> str:
    return word.lower() if typed.islower() else word.upper()


def _mask(sql: str) -> str:
    from app.products.dbaba.sqlcorrect import _mask as mask

    s = mask(sql)
    return re.sub(r"`[^`\n]*`|\[[^\]\n]*\]", lambda m: m.group(0)[0] + "x" * (len(m.group(0)) - 2) + m.group(0)[-1], s)


def check(sql: str, finding_cls) -> tuple[list, str | None] | None:
    """(findings, repaired statement or None) when something here stops the statement; None when nothing does."""
    from app.products.dbaba.sql import _unclosed_quote
    from app.products.dbaba.sqlcorrect import _depths

    head = verb_slip(sql) or clause_slip(sql)
    if not head and not re.match(r"\s*\(?\s*(select|with|update|delete|insert|replace)\b", sql or "", re.I):
        return None
    if OWN_GRAMMAR.search(sql):                             # dollar quotes, Oracle q'..', hints, templates: not read here
        return None
    found: list = []

    def say(title_en, title_hi, at, fix_en, fix_hi):
        ev = re.sub(r"\s+", " ", sql[max(0, at - 20):at + 30]).strip()
        found.append(finding_cls("error", "syntax_slip", title_en, title_hi, ev, fix_en, fix_hi))

    at = _unclosed_quote(re.sub(r"\[[^\]\n]*\]", lambda m: "x" * len(m.group(0)), sql))
    if at is not None:
        q = sql[at]
        say(f"A quote ({q}) is opened and never closed", f"Quote ({q}) khula hai par band nahi hua", at,
            f"Everything after this {q} is read as text, so the database stops with a syntax error. Close it where the value ends.",
            f"Is {q} ke baad sab text maana jata hai, isliye syntax error aata hai. Value jahan khatam ho wahan quote band karo.")
        return found, None
    s = _mask(sql)
    opened: list[int] = []
    for i, c in enumerate(s):
        if c == "(":
            opened.append(i)
        elif c == ")":
            if not opened:
                say("A closing bracket has no opening bracket", "Ek ')' ka '(' nahi hai", i,
                    "Remove the extra ')' or add the '(' it belongs to.", "Extra ')' hatao ya uska '(' lagao.")
                return found, None
            opened.pop()
    if opened:
        say("A bracket is opened and never closed", "Bracket '(' khula hai par band nahi hua", opened[-1],
            "Add the matching ')' where that group ends.", "Jahan ye group khatam ho wahan ')' lagao.")
        return found, None

    edits: list[tuple[int, int, str]] = []
    if head:
        a, b, typed, verb = head
        say(f"Expected {verb.upper()} instead of {typed}", f"{typed} ki jagah {verb.upper()} chahiye", a,
            f"{typed} isn't a keyword, so no database can run this. Write {verb.upper()}.",
            f"{typed} keyword nahi hai. {verb.upper()} likho.")
        edits.append((a, b, _cased(verb, typed)))
    dep = _depths(s)

    for m in re.finditer(r",(?=\s*(?:(?:from|where|group\s+by|order\s+by|having|limit)\b|\)|;|$))", s, re.I):
        say("There is a comma with nothing after it", "Comma ke baad kuch nahi hai", m.start(),
            "The list ends with this comma, so the database expects one more item and stops. Remove the comma "
            "(or add the column you meant to).", "List is comma par khatam hoti hai. Comma hatao (ya jo column chhoot gaya wo likho).")
        edits.append((m.start(), m.end(), ""))

    taken = {"where", "set", "on", "as", "join", "inner", "left", "right", "limit", "group", "order", "having", "union", "values",
             "by", "and", "or", "using"}
    for m in re.finditer(r"\b([A-Za-z]{3,7})(?=\s+by\b)", s, re.I):
        typed = m.group(1)
        for word in ("group", "order"):
            if slip_of(typed, word) and re.search(r"\bfrom\b", s[:m.start()], re.I) and \
                    not re.search(r"(?:,|\bfrom|\bjoin|\bas|\.)\s*$", s[:m.start()], re.I):
                say(f"Expected {word.upper()} BY instead of {typed} BY", f"{typed} BY ki jagah {word.upper()} BY chahiye", m.start(),
                    f"{typed} isn't a keyword. Write {word.upper()} BY.", f"{typed} keyword nahi hai. {word.upper()} BY likho.")
                edits.append((m.start(), m.end(), _cased(word, typed)))
                break
    for m in re.finditer(r"\b(group|order)\b(?=\s+([A-Za-z_][\w$.]*))", s, re.I):
        word, following = m.group(1), m.group(2)
        before = s[:m.start()]
        if following.lower() in taken or not re.search(r"\bfrom\b", before, re.I) or \
                re.search(r"(?:,|\(|\.|\b(?:from|join|as|within|exclude|for|update|into))\s*$", before, re.I):
            continue
        say(f"{word.upper()} needs BY after it", f"{word.upper()} ke baad BY chahiye", m.start(),
            f"The clause is {word.upper()} BY. Without BY the database stops with a syntax error.",
            f"Clause {word.upper()} BY hota hai. BY ke bina syntax error aata hai.")
        edits.append((m.end(), m.end(), " " + _cased("by", word)))

    def top(word):
        return [x for x in re.finditer(rf"\b{word}\b", s, re.I) if dep[x.start()] == 0]

    if not top("where"):
        for m in re.finditer(r"\b([A-Za-z]{4,6})(?=\s+[A-Za-z_][\w$.]*\s*(?:=|<|>|!=|\b(?:like|in|is|between)\b))", s, re.I):
            typed = m.group(1)
            if dep[m.start()] == 0 and slip_of(typed, "where") and \
                    re.search(r"\b(?:from\s+[\w$.`\"\[\]]+(?:\s+(?:as\s+)?\w+)?|set\s+[^;]+?)\s*$", s[:m.start()], re.I):
                say(f"Expected WHERE instead of {typed}", f"{typed} ki jagah WHERE chahiye", m.start(),
                    f"{typed} isn't a keyword, so the condition after it isn't read. Write WHERE.",
                    f"{typed} keyword nahi hai, isliye condition padhi nahi jaati. WHERE likho.")
                edits.append((m.start(), m.end(), _cased("where", typed)))
                break

    wheres = top("where")
    one_statement = len(top("select")) + len(top("update")) + len(top("delete")) <= 1 and ";" not in s.rstrip().rstrip(";")
    if len(wheres) > 1 and one_statement and not any(top(w) for w in ("union", "intersect", "except", "conflict", "insert")):
        first, second = wheres[0], wheres[1]
        tail = re.search(r"\b(?:group\s+by|order\s+by|having|limit)\b|;|$", s[second.end():], re.I)
        end = second.end() + tail.start()
        left, right = sql[first.end():second.start()].strip(), sql[second.end():end].strip()
        if left and right and not re.search(r"\b(?:group|order)\s+by\b", s[first.end():second.start()], re.I):
            say("WHERE is written twice", "WHERE do baar likha hai", second.start(),
                "A statement has one WHERE; further conditions join it with AND (or OR, if either may match).",
                "Ek statement mein ek hi WHERE hota hai; baaki conditions AND (ya OR) se judti hain.")
            if re.search(r"\bor\b", _mask(left), re.I):
                edits.append((first.end(), second.start(), f" ({left}) "))
            word = _cased("and", second.group(0))
            if re.search(r"\bor\b", _mask(right), re.I):
                edits.append((second.start(), end, f"{word} ({right})" + (" " if end < len(sql) and sql[end] != ";" else "")))
            else:
                edits.append((second.start(), second.end(), word))

    value = r"(?:'[^']*'|\"[^\"]*\"|-?\d+(?:\.\d+)?|:\w+|\?|@\w+)"
    for m in re.finditer(rf"\bbetween\s+{value}(\s*,\s*)(?={value})", s, re.I):
        say("BETWEEN takes AND, not a comma", "BETWEEN mein comma nahi, AND lagta hai", m.start(),
            "The form is BETWEEN low AND high.", "BETWEEN chhota AND bada likhte hain.")
        edits.append((m.start(1), m.end(1), " AND "))

    for m in re.finditer(r",(\s*,)+", s):
        say("Two commas in a row", "Do comma ek saath hain", m.start(), "Remove the extra comma (or add the item that is missing).",
            "Extra comma hatao (ya jo item chhoot gaya wo likho).")
        edits.append((m.start() + 1, m.end(), ""))
    for m in re.finditer(r"(?<![\w.])(select|from|where|and|join|on|by|set|into|values|having|limit)(\s+\1)+(?![\w.])", s, re.I):
        word = m.group(1).upper()
        say(f"{word} is written twice", f"{word} do baar likha hai", m.start(), f"Write {word} once.", f"{word} ek hi baar likho.")
        edits.append((m.end(1), m.end(), ""))

    end = re.sub(r"[\s;]+$", "", re.sub(r"--[^\n]*|#[^\n]*", "", s))
    hung = re.search(DANGLING + r"$|(=|<>|<=|>=|!=|<|>|\+)$", end, re.I)
    if hung and parse_error(sql) is not None:
        word = (hung.group(1) or hung.group(2)).upper()
        say(f"{word} has nothing after it", f"{word} ke baad kuch nahi hai", hung.start(),
            f"The statement stops at {word}. Write what comes after it, or remove {word}.",
            f"Statement {word} par ruk jaati hai. Uske baad ki cheez likho ya {word} hatao.")
        return found, None

    if not found:
        return None

    out = sql
    for a, b, new in sorted(edits, reverse=True):
        out = out[:a] + new + out[b:]
    return found, (out if parse_error(out) is None else None)          # never offer a repair that still can't be read
