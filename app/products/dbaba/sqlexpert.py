"""Expert SQL questions (the senior-DBA kind: sessions from event gaps, deadlocks, SKIP LOCKED queues, JSON_TABLE, LATERAL ...).

A long question that names an advanced topic gets that topic's answer, written for the person's own tables and columns
(read from 'user_events(user_id, event_ts)' in the question) and the database it names. Every pattern here was run on
MySQL 8.4, MariaDB 10.11, PostgreSQL 16 and SQL Server 2022 by tests/practice/expert/lab.py. A long question on an advanced
topic that isn't taught yet gets an honest 'not yet' (and is kept to learn), never a lesson picked by one passing word, a
made-up query or a list of 'likely causes'.
"""

import re

ENGINE_RX = {
    "mysql": r"\bmy\s?sql\b|\binnodb\b",
    "mariadb": r"\bmaria\s?db\b",
    "postgresql": r"\bpostgre(?:s|sql)?\b|\bpg\b|\bjsonb\b|\bpsql\b",
    "sqlserver": r"\bsql\s?server\b|\bmssql\b|\bt-?sql\b",
}
LABEL = {"mysql": "MySQL 8", "mariadb": "MariaDB", "postgresql": "PostgreSQL", "sqlserver": "SQL Server"}

# words that mark a question as advanced, whether or not its topic is taught yet
EXPERT_CUE = re.compile(
    r"deadlock|isolation|repeatable read|serializ|snapshot|phantom|write skew|mvcc|skip locked|nowait|for update|"
    r"json_table|jsonb?|jsonpath|openjson|\bgin\b|exclusion constraint|tsrange|recursive|hierarch|circular|\bcycle\b|lateral|"
    r"cross apply|outer apply|distinct on|grouping sets|\brollup\b|\bcube\b|\bfilter\s*\(|system.versioning|temporal|"
    r"connect by|sequence|gtid|replication|percentile|median|semi.?join|materiali[sz]ation|without overlaps|for portion of|"
    r"intersect|except|\bmerge\b|scd|slowly changing|relational division|gap.and.island|islands?\b|sessioni[sz]|rolling|"
    r"moving window|sliding|on duplicate key|on conflict|upsert|\bxmax\b|statistics|cardinality|selectivity|partial index|"
    r"filtered index|pivot|cross.?tab|interval|overlapping|three.valued|\b3vl\b|not in\b|logical (query )?processing|"
    r"last_value|first_value|window frame|anti.?join|sarg|leftmost|composite index|covering index|index (range )?seek|"
    r"auto.?increment|optimi[sz]er|execution plan|data.modifying|returning|hand back|give back|removed rows?|deleted rows?|"
    r"every removed|every deleted|generated column|virtual column|top.?n|"
    r"\bper (department|group|category|customer|user|class)\b|lock waits?|concurren|job queue|workers?\b|"
    r"rows between|range between|unbounded|default frame|soft.?delet|null.safe|nulls not distinct|"
    r"possess\w* every|has every|having all|for all\b|every \w+ listed|planner|estimat|"
    r"vacuum|wraparound|visibility map|\bhot updates?\b|\bbloat|fillfactor|shard|partitioning|partitioned table|"
    r"partition pruning|keyset|pagination|failover|point.in.time|\bpitr\b|binlog|\bwal\b|checkpoint|buffer pool|"
    r"query store|parameter sniffing|latch|tempdb|online ddl|zero.downtime|row.level security|encrypt|"
    r"overlap|tstzrange|daterange|exclusion|at most one\b[^.]{0,40}\bnull|unique\b[^.]{0,80}\bnull|"
    r"logical order|order of (evaluation|execution)|evaluation order|column alias|not exists|nullable|"
    r"left (outer )?join\b.{0,60}\bis null|idle|inactiv|anomal|\bcycles?\b|loops? forever|never ends|infinite loop|in a circle|"
    r"in (what|which) order|\balias\b|running (balance|total)|cumulative",
    re.I)
TASK_WORD = re.compile(  # prose asking for work or an explanation (SQL keywords are upper case, so 'CREATE' is not 'Create')
    r"(?-i:\b(?:[Ww]rite|[Ee]xplain|[Aa]naly[sz]e|[Dd]esign|[Cc]reate|[Cc]ompare|[Ll]ist|[Rr]ewrite|[Cc]ompute|[Cc]alculate|"
    r"[Ff]ind|[Gg]enerate|[Ii]mplement|[Uu]se|[Uu]sing|[Pp]rovide|[Ss]how|[Gg]iven|[Ww]hat|[Ww]hy|[Hh]ow|[Ww]hich|[Bb]uild|"
    r"[Ff]etch|[Rr]eturn|[Aa]ssign|[Dd]escribe|[Ss]pecify|[Rr]emove|[Mm]ake|[Dd]efine|[Pp]rint|[Mm]ark|[Pp]urge|"
    r"[Hh]and back|[Gg]ive|[Gg]et|[Aa]dd|[Mm]erge|[Cc]ombine|[Ll]oad|[Cc]ount|[Cc]an|[Ss]hould|[Dd]oes|[Nn]eed)\b)")
DB_WORD = re.compile(r"\b(sql|mysql|mariadb|postgres\w*|innodb|query|queries|table|tables|index|transaction|cte|select|insert|"
                     r"update|delete|join|database|ddl|row|rows|column)\b", re.I)


def _flat(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


PASTE_START = re.compile(
    r"^\s*(?:select\s+(?:\*|distinct\b|top\b|all\b|[\w.]+\s*(?:,|\bfrom\b|\bas\b)|[\w.]+\s*\()|with\s+(?:recursive\s+)?\w+\s*"
    r"(?:\(|as\b)|insert\s+into|update\s+[\w.`\"]+\s+set|delete\s+from|(?:create|alter|drop)\s+(?:or\s+replace\s+|unique\s+|"
    r"temporary\s+|temp\s+|materialized\s+)?(?:table|index|view|database|schema|sequence|procedure|function|trigger|user|"
    r"extension|type|role)\b|explain\s+(?:analy[sz]e|select|format|\(|update|delete|insert|with)|merge\s+into|--|/\*|#|"
    r"error\s*[\d:(]|msg \d|warning\s*[\d:(]|-{3,}|\*{3}|={3,}|mysql>|mariadb \[|psql:|\w+=[#>]|sqlstate|ora-\d|"
    r"latest detected)", re.I)
CODE_LINE = re.compile(r"^\s*(?:select|from|where|join|left|right|inner|outer|cross|group|order|having|with|and|or|on|union|"
                       r"case|when|then|else|end|insert|update|set|values|limit|\)|,|--|\*\*\*|[a-z_]+\.[a-z_]+\s*[,=<>])",
                       re.I)


def is_paste(text: str) -> bool:
    """A query, error or server report pasted as it is: that goes to the checker and the diagnoser, not here."""
    lines = [ln for ln in (text or "").splitlines() if ln.strip()]
    if not lines or PASTE_START.match(lines[0]):
        return True
    code = sum(1 for ln in lines if CODE_LINE.match(ln))
    return len(lines) >= 8 and code / len(lines) > 0.6


def is_expert(text: str) -> bool:
    """A long, exam- or work-style question about an advanced database topic (not a bare pasted query or error)."""
    t = _flat(text)
    return (len(t) >= 120 and bool(TASK_WORD.search(t)) and bool(DB_WORD.search(t) or tables(text)[0])
            and bool(EXPERT_CUE.search(t)) and not is_paste(text))


# ---------------------------------------------------------------- reading the person's tables and words
NOT_TABLE = {"count", "sum", "avg", "min", "max", "lag", "lead", "year", "month", "date", "coalesce", "now", "values", "in",
             "exists", "over", "concat", "cast", "json_table", "json_value", "row_number", "rank", "dense_rank", "using",
             "decimal", "varchar", "char", "numeric", "int", "bigint", "e", "i", "ie", "eg", "returns", "returning", "as",
             "upper", "lower", "and", "or", "not", "filter", "within", "percentile_cont", "timestampdiff", "datediff"}
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*$")
# functions that take one column and have an underscore, so "name(col)" alone isn't read as a one-column table
ONE_ARG_FN = {"row_number", "json_extract", "json_unquote", "json_keys", "json_length", "json_type", "json_valid",
              "json_arrayagg", "json_agg", "jsonb_agg", "array_agg", "string_agg", "group_concat", "to_char", "to_date",
              "to_json", "row_to_json", "jsonb_array_elements", "json_array_elements", "unix_timestamp", "from_unixtime",
              "char_length", "octet_length", "bit_length", "last_insert_id", "date_format", "str_to_date", "is_null",
              "current_date", "current_timestamp", "sys_connect_by_path", "approx_count_distinct", "first_value",
              "last_value", "percent_rank", "cume_dist", "json_object", "json_array", "json_query", "string_split",
              "try_cast", "try_convert", "datalength", "object_id", "db_name", "user_name", "next_value"}
SKIP_PART = {"PRIMARY", "UNIQUE", "KEY", "INDEX", "CONSTRAINT", "PERIOD", "FOREIGN", "CHECK"}


def _paren(text: str, i: int) -> int:
    """The index just past the ')' closing the '(' before i."""
    depth, j = 1, i
    while j < len(text) and depth:
        depth += {"(": 1, ")": -1}.get(text[j], 0)
        j += 1
    return j


def _split(inner: str) -> list[str]:
    parts, depth, cur = [], 0, ""
    for ch in inner:
        depth += {"(": 1, ")": -1}.get(ch, 0)
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    return parts + [cur]


def tables(text: str) -> tuple[dict, dict]:
    """({table: [columns]}, {index: [columns]}) from 'user_events(user_id, event_ts)' and 'index idx (a, b)' in the words."""
    tabs, idx = {}, {}
    for m in re.finditer(r"(?<![.\w])([A-Za-z_][A-Za-z0-9_]*)\s*\(", text or ""):
        name = m.group(1)
        if name.lower() in NOT_TABLE or (name.isupper() and len(name) > 1 and name not in ("A", "B", "C")):
            continue
        end = _paren(text, m.end())
        cols = []
        for p in _split(text[m.end():end - 1]):
            w = p.strip().split()
            if not w:
                cols = []
                break
            if w[0].upper() in SKIP_PART:
                continue
            if not IDENT.match(w[0]) or w[0].lower() in ("e", "g") or (len(w) > 1 and not TYPE_WORD.match(w[1])):
                cols = []   # "(A reports to B, B to A)" is prose, not a column list
                break
            cols.append(w[0])
        if not cols:
            continue
        before = text[max(0, m.start() - 30):m.start()].lower()
        if re.search(r"\b(index|key)\s*$", before) or re.search(r"\bindex\s+$", before):
            idx[name] = cols
        elif re.search(r"\bindex\s+on\s+$", before):   # "an index on bookings(hotel_id, check_in_date)"
            idx.setdefault(f"idx_{name}_" + "_".join(cols), cols)
            tabs.setdefault(name, cols)
        elif len(cols) >= 2 or re.search(r"\btables?\s*$", before) or ("_" in name and name.lower() not in ONE_ARG_FN) or (
                name.islower() and name not in ONE_ARG_FN and re.search(r"(^id$|_id$|_no$|_code$|_key$)", cols[0])):
            tabs.setdefault(name, cols)
    for name, cols in _prose_tables(text or "").items():   # tables named in words or in inline SQL, after the (a, b) ones
        if name not in tabs and name not in idx:
            tabs[name] = cols
        elif name in tabs:
            tabs[name] += [c for c in cols if c not in tabs[name]]
    return tabs, idx


TYPE_WORD = re.compile(r"(int|integer|bigint|smallint|tinyint|serial|bigserial|varchar|nvarchar|char|text|date|datetime|"
                       r"datetime2|time|timestamp|timestamptz|json|jsonb|decimal|numeric|money|float|double|real|bool|boolean|"
                       r"bit|uuid|blob|enum|primary|not|null|unique|references|default|auto_increment|generated|identity|"
                       r"unsigned|signed|check|collate|tstzrange|tsrange|daterange|inet|bytea|interval|array|period)\b",
                       re.I)
_SQLWORD = {"select", "from", "where", "and", "or", "not", "null", "set", "update", "delete", "insert", "into", "values", "join",
            "on", "as", "in", "is", "by", "group", "order", "having", "limit", "true", "false", "now", "exists", "between",
            "like", "case", "when", "then", "else", "end", "distinct", "count", "sum", "max", "min", "avg", "the", "a", "an",
            "each", "every", "all", "one", "my", "our", "this", "that", "it", "them", "same", "table", "column", "row", "rows",
            "for", "with", "to", "of", "only", "some", "any", "new", "old", "date", "year", "interval", "day", "using",
            "top", "percent", "ties"}


def _word_ok(w: str) -> bool:
    return bool(IDENT.match(w)) and w.lower() not in _SQLWORD and w.lower() not in NOT_TABLE and len(w) > 1


def _prose_tables(text: str) -> dict:
    """Tables a person names without a column list: 'UPDATE wallets SET bal = ... WHERE wallet_no = 7', 'carts.items',
    'the email column in users', 'FROM user_sessions WHERE expires_at < NOW()'. Columns come from dotted names, SET and
    WHERE comparisons near the table. Only names with an underscore, or right after a SQL keyword, count."""
    out: dict = {}
    alias = {m.group(2): m.group(1) for m in re.finditer(           # FROM authors AS a: a.id is authors.id
        r"\b(?:FROM|JOIN|UPDATE)\s+([a-z_]\w*)\s+(?:AS\s+)?([a-z]\w{0,2})\b(?!\s*[=(.])", text)
        if m.group(2).lower() not in _SQLWORD and _word_ok(m.group(1))}
    for m in re.finditer(r"(?<![\w.])([A-Za-z_]\w*)\.([a-z_]\w*)\b", text):          # carts.items, dropouts.student_no
        t, c = alias.get(m.group(1), m.group(1)), m.group(2)
        if _word_ok(t) and _word_ok(c) and not t[0].isupper() and not re.match(r"\d", c):
            out.setdefault(t, [])
            if c not in out[t]:
                out[t].append(c)
    for m in re.finditer(r"\b(?:FROM|INTO|UPDATE|JOIN|TABLE)\s+([a-z_]\w*)(?:\s+(?:AS\s+)?([a-z]\w*))?", text):
        t, alias = m.group(1), m.group(2)
        if not _word_ok(t):
            continue
        cols = out.setdefault(t, [])
        tail = text[m.end():m.end() + 160]
        tail = re.split(r"\b(?:FROM|INTO|UPDATE|JOIN)\b|[;\n]", tail)[0]
        for c in re.findall(r"(?:\bSET|\bWHERE|\bAND|,)\s+(?:\w+\.)?([a-z_]\w*)\s*(?:=|<>|!=|<|>|(?:\bNOT\s+)?\bIN\b|\bIS\b|\bLIKE\b)",
                            tail):
            if _word_ok(c) and c != alias and c not in cols:
                cols.append(c)
    for m in re.finditer(r"\bthe ([a-z_]\w*) column (?:in|of) ([a-z_]\w*)", text):          # the email column in users
        c, t = m.group(1), m.group(2)
        if _word_ok(c) and _word_ok(t):
            out.setdefault(t, [])
            if c not in out[t]:
                out[t].append(c)
    return {t: c for t, c in out.items() if c or "_" in t}


ROLE = {
    "time": r"(_ts|_at|_time|time|date|_on|timestamp|_dt|^ts$|^dt$|^day$|when|run_after|after|scheduled|due)$",
    "num": r"amount|amt|salary|price|qty|quantity|total|cost|revenue|rev\b|score|latency|stock|balance|hits?|hit_count|"
           r"value|pct|marks|points|sales|budget|fare|pay",
    "parent": r"manager|parent|boss|reports_to|supervisor|mgr|lead_id|head",
    "status": r"status|state",
    "prio": r"priority|prio|rank|weight|urgency",
    "user": r"user|customer|cust|client|member|account|player|visitor|session_user|device|student|emp",
}


def pick(cols: list[str], role: str, avoid=()) -> str | None:
    for c in cols:
        if c not in avoid and re.search(ROLE[role], c, re.I):
            return c
    return None


def key_col(cols: list[str], avoid=()) -> str | None:
    """An entity key: 'user_id' over a bare 'id'."""
    for c in cols:
        if c not in avoid and re.search(r"_id$|^id_", c, re.I):
            return c
    for c in cols:   # user_ref, member_no, item_code
        if c not in avoid and re.search(r"_(ref|no|num|code|key)$", c, re.I):
            return c
    return next((c for c in cols if c not in avoid and c.lower() == "id"), None)


def engine(text: str) -> str | None:
    """The database the question is about: the one it names most, a name after 'unlike' or 'than' not counting."""
    t = text or ""
    score = {}
    for eid, rx in ENGINE_RX.items():
        for m in re.finditer(rx, t, re.I):
            before = t[max(0, m.start() - 25):m.start()].lower()
            if re.search(r"\b(unlike|than|instead of|vs\.?|versus|not)\s+(?:in\s+)?$", before):
                continue
            score[eid] = score.get(eid, 0) + 1
    if not score:
        return None
    if "mysql" in score and "mariadb" in score and score["mariadb"] >= score["mysql"]:
        return "mariadb"
    return max(score, key=lambda k: score[k])


def _num(rx: str, text: str, default):
    m = re.search(rx, text or "", re.I)
    got = next((g for g in m.groups() if g is not None), None) if m else None
    return type(default)(got) if got is not None else default


# ---------------------------------------------------------------- the taught topics
TOPICS = []


def topic(tid, cues, need, must=(), avoid=None, only=None):
    """cues: regex groups; a topic is picked when at least `need` of them are in the question, every cue numbered in `must`
    among them, and nothing matching `avoid` (a neighbouring topic's words). `only`: the engines the feature exists on
    (None: all four)."""
    def wrap(fn):
        TOPICS.append({"id": tid, "cues": [re.compile(c, re.I) for c in cues], "need": need, "must": must,
                       "avoid": re.compile(avoid, re.I) if avoid else None, "build": fn, "only": only})
        return fn
    return wrap


def _t(en, hinglish, hindi):
    return {"en": en, "hinglish": hinglish, "hindi": hindi}


@topic("sessions_from_gaps", [r"session|\bvisits?\b|\bstints?\b|bursts? of activity", r"\bgap|idle|inactiv|exceed|more than|longer than|apart",
                              r"\d+\s*(?:-\s*)?(second|sec|minute|min|hour|hr)s?\b",
                              r"consecutive|previous|lag|island|per user|each user|sequential"], 3)
def _sessions(text, tabs, idx, eng):
    t, cols = next(iter(tabs.items()), ("events", ["user_id", "event_ts"]))
    ts = pick(cols, "time") or "event_ts"
    u = pick(cols, "user", avoid=(ts,)) or key_col(cols, avoid=(ts,)) or "user_id"
    m = re.search(r"(\d+)\s*(?:-\s*)?(second|sec|minute|min|hour|hr)s?\b", text, re.I)
    n, unit = (int(m.group(1)), m.group(2).lower()) if m else (30, "minute")
    secs = n * (3600 if unit.startswith("h") else 60 if unit.startswith("m") else 1)
    win = f"OVER (PARTITION BY {u} ORDER BY {ts})"
    gap = {
        "mysql": f"TIMESTAMPDIFF(SECOND, LAG({ts}) {win}, {ts}) <= {secs}",
        "postgresql": f"{ts} - LAG({ts}) {win} <= INTERVAL '{secs} seconds'",
        "sqlserver": f"DATEDIFF(SECOND, LAG({ts}) {win}, {ts}) <= {secs}",
    }
    gap["mariadb"] = gap["mysql"]
    sql = (f"WITH marked AS (\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"  SELECT {u}, {ts},\n"
           f"         CASE WHEN {gap[eng]} THEN 0 ELSE 1 END AS new_session\n"
           f"  FROM {t}\n)\n"
           f"SELECT {u}, {ts},\n"
           f"       SUM(new_session) OVER (PARTITION BY {u} ORDER BY {ts}\n"
           f"                              ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS session_id\n"
           f"FROM marked\nORDER BY {u}, {ts};")
    return {
        "title": _t("Sessions from gaps between events", "Events ke beech ke gap se sessions", "Events के बीच के gap से sessions"),
        "points": _t(
            [f"LAG() puts each event next to the one before it for the same {u}.",
             f"An event starts a new session (1) when it is the first one, or when the gap is over {n} {unit}s; otherwise 0.",
             f"A running SUM of those 1s per {u} is the session number: 1, 2, 3 ..."],
            [f"LAG() har event ke saath usi {u} ka pichla event rakhta hai.",
             f"Pehla event, ya {n} {unit} se zyada gap ke baad wala event, naya session shuru karta hai (1); baaki 0.",
             f"Har {u} ke un 1s ka running SUM hi session number hai: 1, 2, 3 ..."],
            [f"LAG() हर event के साथ उसी {u} का पिछला event रखता है।",
             f"पहला event, या {n} {unit} से ज़्यादा gap के बाद वाला event, नया session शुरू करता है (1); बाकी 0।",
             f"हर {u} के उन 1 का running SUM ही session number है: 1, 2, 3 ..."]),
        "sql": sql,
        "mistake": _t(
            "Comparing whole minutes (TIMESTAMPDIFF(MINUTE, ...) > 30) cuts off the seconds, so a gap of 30 min 40 s "
            "wrongly stays in the same session. Compare seconds, as above.",
            "Poore minute compare karna (TIMESTAMPDIFF(MINUTE, ...) > 30) seconds kaat deta hai, to 30 min 40 sec ka gap "
            "galti se usi session mein reh jaata hai. Upar ki tarah seconds compare karo.",
            "पूरे minute compare करना (TIMESTAMPDIFF(MINUTE, ...) > 30) seconds काट देता है, तो 30 min 40 sec का gap "
            "गलती से उसी session में रह जाता है। ऊपर की तरह seconds compare कीजिए।"),
    }


@topic("deadlock_order", [r"deadlock", r"innodb|lock|for update|transaction|tx\s*\d|concurren"], 2)
def _deadlock(text, tabs, idx, eng):
    key = "id"
    ups = re.findall(r"(?:--\s*)?(Tx\s*\d+|T\d+|Transaction\s*\w+)\s*:\s*(UPDATE\s+(\w+)\s+SET\s+.+?\s+WHERE\s+(\w+)\s*=\s*(\d+))\s*;",
                     text or "", re.I)
    blocks = []
    if ups:
        table, key = ups[0][2], ups[0][3]
        order = []
        by_tx = {}
        for tx, stmt, _t2, _k, val in ups:
            name = re.sub(r"\s+", "", tx)
            if name not in by_tx:
                order.append(name)
            by_tx.setdefault(name, []).append((stmt, int(val)))
        cols = (tabs.get(table) or [])
        for name in order:
            ids = sorted({v for _s, v in by_tx[name]})
            lock = (f"SELECT {key} FROM {table} WHERE {key} IN ({', '.join(map(str, ids))}) ORDER BY {key} FOR UPDATE;"  # nosec B608 - SQL text shown to the person, never run by the app
                    if eng != "sqlserver" else
                    f"SELECT {key} FROM {table} WITH (UPDLOCK, ROWLOCK) WHERE {key} IN ({', '.join(map(str, ids))});")  # nosec B608 - SQL text shown to the person, never run by the app
            begin = "BEGIN TRANSACTION;" if eng == "sqlserver" else "START TRANSACTION;" if eng in ("mysql", "mariadb") else "BEGIN;"
            body = "\n".join(s + ";" for s, _v in by_tx[name])
            blocks.append(f"-- {name}\n{begin}\n{lock}   -- every row it will change, lowest {key} first\n{body}\nCOMMIT;")
        del cols
    elif (pm := re.search(r"UPDATE\s+(\w+)\s+SET\s+(\w+\s*=\s*\w+\s*[-+]\s*\d+)\s+WHERE\s+(\w+)\s*=\s*(\d+)", text or "",
                          re.I)):
        table, setx, key = pm.group(1), pm.group(2), pm.group(3)
        ids = [int(v) for v in re.findall(rf"\b{key}\s*=\s*(\d+)|\bthen\s+(?:{key}\s*=\s*)?(\d+)", text[pm.start():], re.I)
               for v in v if v][:4]
        ids = list(dict.fromkeys(ids)) or [int(pm.group(4))]
        begin = "BEGIN TRANSACTION;" if eng == "sqlserver" else "START TRANSACTION;" if eng in ("mysql", "mariadb") else "BEGIN;"
        lock = (f"SELECT {key} FROM {table} WHERE {key} IN ({', '.join(map(str, sorted(ids)))}) ORDER BY {key} FOR UPDATE;"  # nosec B608 - SQL text shown to the person, never run by the app
                if eng != "sqlserver" else
                f"SELECT {key} FROM {table} WITH (UPDLOCK, ROWLOCK) WHERE {key} IN ({', '.join(map(str, sorted(ids)))});")  # nosec B608 - SQL text shown to the person, never run by the app
        body = "\n".join(f"UPDATE {table} SET {setx} WHERE {key} = {v};" for v in ids)  # nosec B608 - SQL text shown to the person, never run by the app
        blocks.append(f"-- every worker, whatever order its own steps come in\n{begin}\n{lock}   -- lowest {key} first\n"
                      f"{body}\nCOMMIT;")
    else:
        blocks.append("START TRANSACTION;\nSELECT id FROM accounts WHERE id IN (1, 2) ORDER BY id FOR UPDATE;\n"
                      "UPDATE accounts SET balance = balance - 100 WHERE id = 1;\n"
                      "UPDATE accounts SET balance = balance + 100 WHERE id = 2;\nCOMMIT;")
    how = {
        "mysql": _t(
            ["InnoDB checks for a deadlock the moment a transaction has to wait for a row lock (a wait-for graph; "
             "innodb_deadlock_detect is ON by default). It does not wait for a timeout.",
             "When it finds a cycle, it rolls back one whole transaction: the smaller one, meaning the one that has "
             "inserted, updated or deleted fewer rows. That one gets error 1213 (SQLSTATE 40001); the other goes on. "
             "In your example both have changed 1 row; on MySQL 8.4 and MariaDB the lab rolled back Tx2, the one whose "
             "lock request closed the cycle.",
             "With innodb_deadlock_detect=OFF, a waiting transaction gives up after innodb_lock_wait_timeout (50 s) with "
             "error 1205, and by default only that statement is rolled back, not the transaction.",
             "The fix: each transaction locks every row it will change up front, in one fixed order (lowest id first), "
             "then changes them. Two transfers then queue instead of crossing. Keep a retry on 1213 in the app anyway."],
            ["InnoDB deadlock tabhi check karta hai jab koi transaction row lock ke liye rukta hai (wait-for graph; "
             "innodb_deadlock_detect default ON). Timeout ka intezaar nahi karta.",
             "Cycle milne par woh ek poora transaction rollback karta hai: chhota wala, yaani jisne kam rows "
             "insert/update/delete ki hain. Use error 1213 (SQLSTATE 40001) milta hai; doosra chalta rehta hai. Aapke "
             "example mein dono ne 1-1 row badli hai; MySQL 8.4 aur MariaDB pe lab mein Tx2 rollback hua, jiski lock "
             "request ne cycle poora kiya.",
             "innodb_deadlock_detect=OFF ho to rukne wala transaction innodb_lock_wait_timeout (50 s) ke baad error 1205 "
             "deta hai, aur default mein sirf woh statement rollback hota hai.",
             "Fix: har transaction pehle hi un sab rows ko lock kare jo woh badlega, ek fixed order mein (chhoti id "
             "pehle), phir badle. Tab do transfer cross nahi karte, line mein lagte hain. App mein 1213 pe retry rakho."],
            ["InnoDB deadlock तभी जाँचता है जब कोई transaction row lock के लिए रुकता है (wait-for graph; "
             "innodb_deadlock_detect default ON)। Timeout का इंतज़ार नहीं करता।",
             "Cycle मिलने पर वह एक पूरा transaction rollback करता है: छोटा वाला, यानी जिसने कम rows insert/update/delete "
             "की हैं। उसे error 1213 (SQLSTATE 40001) मिलता है; दूसरा चलता रहता है। आपके उदाहरण में दोनों ने 1-1 row "
             "बदली है; MySQL 8.4 और MariaDB पर lab में Tx2 rollback हुआ, जिसकी lock request ने cycle पूरा किया।",
             "innodb_deadlock_detect=OFF हो तो रुकने वाला transaction innodb_lock_wait_timeout (50 s) के बाद error 1205 "
             "देता है, और default में सिर्फ़ वह statement rollback होता है।",
             "Fix: हर transaction पहले ही उन सब rows को lock करे जिन्हें वह बदलेगा, एक तय क्रम में (छोटी id पहले), फिर "
             "बदले। तब दो transfer cross नहीं करते, line में लगते हैं। App में 1213 पर retry रखिए।"]),
    }
    how["postgresql"] = _t(
        ["PostgreSQL waits deadlock_timeout (1 s by default) after a transaction starts waiting for a lock, then checks for a "
         "cycle. The transaction whose check finds the cycle is cancelled with error 40P01 (deadlock detected); the other goes "
         "on. Which one that is depends on timing, so the app must be ready to retry either.",
         "The fix: each transaction locks every row it will change up front, in one fixed order (lowest id first) with "
         "SELECT ... ORDER BY id FOR UPDATE, then changes them. Two transfers then queue instead of crossing. Keep a retry on "
         "40P01 anyway."],
        ["PostgreSQL lock ke liye rukne ke deadlock_timeout (default 1 s) baad cycle check karta hai. Jis transaction ka check "
         "cycle pakadta hai woh error 40P01 (deadlock detected) ke saath cancel hota hai; doosra chalta hai. Kaunsa, yeh timing "
         "pe depend karta hai, isliye app dono ke liye retry rakhe.",
         "Fix: har transaction pehle hi apni sab rows ek fixed order mein lock kare (chhoti id pehle), "
         "SELECT ... ORDER BY id FOR UPDATE se, phir badle. Tab do transfer line mein lagte hain. 40P01 pe retry rakho."],
        ["PostgreSQL lock के लिए रुकने के deadlock_timeout (default 1 s) बाद cycle जाँचता है। जिस transaction की जाँच cycle "
         "पकड़ती है वह error 40P01 (deadlock detected) के साथ cancel होता है; दूसरा चलता है। कौन सा, यह timing पर निर्भर है, "
         "इसलिए app दोनों के लिए retry रखे।",
         "Fix: हर transaction पहले ही अपनी सब rows एक तय क्रम में lock करे (छोटी id पहले), SELECT ... ORDER BY id FOR UPDATE "
         "से, फिर बदले। तब दो transfer line में लगते हैं। 40P01 पर retry रखिए।"])
    how["sqlserver"] = _t(
        ["SQL Server's lock monitor looks for cycles in the background (every 5 s, more often while deadlocks are being found). "
         "It picks a victim: the session with the lower DEADLOCK_PRIORITY, and if they're equal the one cheaper to roll back. "
         "The victim's whole transaction is rolled back with error 1205; the other goes on.",
         "The fix: each transaction first reads every row it will change WITH (UPDLOCK, ROWLOCK), so it holds them before "
         "changing any, then updates. Two transfers then queue instead of crossing. Keep a retry on 1205 anyway."],
        ["SQL Server ka lock monitor background mein cycle dhoondhta hai (har 5 s, deadlock milte rahein to jaldi). Victim "
         "chunta hai: kam DEADLOCK_PRIORITY wala session, barabar ho to jise rollback karna sasta ho. Victim ka poora transaction "
         "error 1205 ke saath rollback hota hai; doosra chalta hai.",
         "Fix: har transaction pehle apni sab rows WITH (UPDLOCK, ROWLOCK) se padh ke pakad le, phir badle. Tab do transfer "
         "line mein lagte hain. 1205 pe retry rakho."],
        ["SQL Server का lock monitor background में cycle ढूँढता है (हर 5 s, deadlock मिलते रहें तो जल्दी)। Victim चुनता है: "
         "कम DEADLOCK_PRIORITY वाला session, बराबर हों तो जिसे rollback करना सस्ता हो। Victim का पूरा transaction error 1205 के "
         "साथ rollback होता है; दूसरा चलता है।",
         "Fix: हर transaction पहले अपनी सब rows WITH (UPDLOCK, ROWLOCK) से पढ़कर पकड़ ले, फिर बदले। तब दो transfer line में "
         "लगते हैं। 1205 पर retry रखिए।"])
    pts = how.get(eng, how["mysql"])
    if not ups:   # the lab sentence about "your example" is only true for two Tx lines of one row each
        pts = {lg: [re.sub(r" (In your example both|Aapke example mein dono|आपके उदाहरण में दोनों) .*?"
                           r"(closed the cycle\.|cycle poora kiya\.|cycle पूरा किया।)", "", x) for x in lst]
               for lg, lst in pts.items()}
    if key != "id":
        swap = {"lowest id first": f"lowest {key} first", "chhoti id pehle": f"chhoti {key} pehle",
                "छोटी id पहले": f"छोटी {key} पहले", "ORDER BY id FOR UPDATE": f"ORDER BY {key} FOR UPDATE"}
        pts = {lg: [re.sub("|".join(map(re.escape, swap)), lambda m: swap[m.group(0)], x) for x in lst]
               for lg, lst in pts.items()}
    inno = eng in ("mysql", "mariadb")
    return {
        "title": _t("Deadlocks: how InnoDB finds them, and locking in one order",
                    "Deadlock: InnoDB kaise pakadta hai, aur ek order mein lock",
                    "Deadlock: InnoDB कैसे पकड़ता है, और एक क्रम में lock") if inno else
        _t("Deadlocks: how the database finds them, and locking in one order",
           "Deadlock: database kaise pakadta hai, aur ek order mein lock",
           "Deadlock: database कैसे पकड़ता है, और एक क्रम में lock"),
        "points": pts, "sql": "\n\n".join(blocks),
        "mistake": _t("Locking rows in the order the app happens to touch them. For a queue of jobs, use "
                      "FOR UPDATE SKIP LOCKED so workers don't wait on each other at all.",
                      "Rows ko us order mein lock karna jismein app unhe chhoota hai. Jobs ki queue ke liye "
                      "FOR UPDATE SKIP LOCKED lo, taaki workers ek doosre ka intezaar hi na karein.",
                      "Rows को उस क्रम में lock करना जिसमें app उन्हें छूता है। Jobs की queue के लिए FOR UPDATE SKIP LOCKED "
                      "लीजिए, ताकि workers एक दूसरे का इंतज़ार ही न करें।") if eng != "sqlserver" else
        _t("Locking rows in the order the app happens to touch them. For a queue of jobs, use WITH (READPAST, UPDLOCK) so "
           "workers don't wait on each other at all.",
           "Rows ko us order mein lock karna jismein app unhe chhoota hai. Jobs ki queue ke liye WITH (READPAST, UPDLOCK) lo, "
           "taaki workers ek doosre ka intezaar na karein.",
           "Rows को उस क्रम में lock करना जिसमें app उन्हें छूता है। Jobs की queue के लिए WITH (READPAST, UPDLOCK) लीजिए, ताकि "
           "workers एक दूसरे का इंतज़ार न करें।"),
    }


FN_ON_COL = re.compile(r"\b(YEAR|MONTH|DATE|LOWER|UPPER|DATE_FORMAT|SUBSTR(?:ING)?|LEFT|CAST|CONVERT|TRIM|ABS|IFNULL|COALESCE)\s*\(\s*"
                       r"([A-Za-z_][\w.]*)", re.I)


@topic("sargable_index", [r"sarg|range (seek|scan)|index (range )?seek|full (index|table) scan|leftmost|composite|"
                          r"use[sd]? (the|an|its) (composite )?index|utili[sz]es? the (composite )?index",
                          r"\b(YEAR|MONTH|DATE|LOWER|UPPER|DATE_FORMAT|SUBSTR(?:ING)?|CAST)\s*\(\s*\w+"], 2)
def _sargable(text, tabs, idx, eng):
    qm = re.search(r"(SELECT\b[\s\S]+?)(;|$)", text or "")
    q = qm.group(1).strip() if qm else ""
    wm = None if q else re.search(r"\bWHERE\b(.+?)(?:\s+(?:still|but|is|it|and it|scans?|does|on|in|from|which)\b|[?.,](?:\s|$)|$)",
                                  text or "")
    if wm and tabs:   # only "WHERE YEAR(check_in_date) = 2025 AND hotel_id = 4" in the words: put it on their table
        q = f"SELECT * FROM {next(iter(tabs))} WHERE {wm.group(1).strip()}"  # nosec B608 - SQL text shown to the person, never run by the app
    changed, ranges = q, []

    def year_range(m):
        col, y = m.group(1), int(m.group(2))
        ranges.append(col)
        return (f"{col} >= '{y}-01-01' AND {col} < '{y + 1}-01-01'")

    changed = re.sub(r"\bYEAR\s*\(\s*([\w.]+)\s*\)\s*=\s*(\d{4})", year_range, changed, flags=re.I)

    def years_between(m):
        col, a, b = m.group(1), int(m.group(2)), int(m.group(3))
        ranges.append(col)
        return f"{col} >= '{a}-01-01' AND {col} < '{b + 1}-01-01'"

    changed = re.sub(r"\bYEAR\s*\(\s*([\w.]+)\s*\)\s*BETWEEN\s*(\d{4})\s*AND\s*(\d{4})", years_between, changed, flags=re.I)

    def day_range(m):
        col, d = m.group(1), m.group(2)
        ranges.append(col)
        nxt = {"postgresql": f"DATE '{d}' + 1", "sqlserver": f"DATEADD(DAY, 1, '{d}')"}.get(eng, f"'{d}' + INTERVAL 1 DAY")
        return f"{col} >= '{d}' AND {col} < {nxt}"

    changed = re.sub(r"\bDATE\s*\(\s*([\w.]+)\s*\)\s*=\s*'(\d{4}-\d\d-\d\d)'", day_range, changed, flags=re.I)
    fns = FN_ON_COL.findall(q)
    eq_cols = [c for c in re.findall(r"\b([A-Za-z_]\w*)\s*(?:=\s*'|=\s*\d|IN\s*\()", changed, re.I)
               if c.upper() not in ("AND", "OR", "WHERE", "YEAR", "DATE")]
    index_name, index_cols = next(iter(idx.items()), (None, []))
    grp = re.findall(r"GROUP BY\s+([\w., ]+)", q, re.I)
    grp_cols = [c.strip().split(".")[-1] for c in grp[0].split(",")] if grp else []
    sums = re.findall(r"\b(?:SUM|AVG|MIN|MAX|COUNT)\s*\(\s*([\w.]+)\s*\)", q, re.I)
    need = [c for c in eq_cols if c not in ranges] + [c.split(".")[-1] for c in ranges]
    cover = need + [c for c in grp_cols + [s.split(".")[-1] for s in sums] if c not in need and c != "*"]
    tbl = re.search(r"\bFROM\s+(\w+)", q, re.I)
    tname = tbl.group(1) if tbl else "your_table"
    if re.match(r"SELECT\s+\*", q, re.I) or (index_cols and list(index_cols[:len(cover)]) == cover):
        cover = []   # SELECT * can't be answered from an index, and their own index already has these columns
    if index_name and index_name == f"idx_{tname}_{'_'.join(index_cols)}":
        index_name = f"the index on {tname}"   # they gave no name; don't present ours as theirs
    pts_en = []
    if fns:
        pts_en.append("A function wrapped around an indexed column (" + ", ".join(f"{f.upper()}({c})" for f, c in fns) +
                      ") hides the column from the index: the database has to compute it for every row, so it can't seek. "
                      "Turned into a plain range on the column itself, the same filter can use the index.")
    if index_cols:
        lead = index_cols[0]
        if lead in eq_cols:
            pts_en.append(f"{index_name[0].upper() + index_name[1:]} ({', '.join(index_cols)}) can then seek: {lead} IN/= first, then a range on "
                          f"{index_cols[1] if len(index_cols) > 1 else lead}. A composite index is used left to right: "
                          "equality columns first, then one range column; columns after the range can't narrow the seek.")
        else:
            pts_en.append(f"{index_name[0].upper() + index_name[1:]} starts with {lead}, which the query doesn't filter on, so the leftmost-prefix rule "
                          f"stops it from seeking. Lead the index with the columns you compare with = or IN.")
    if cover:
        pts_en.append(f"To answer from the index alone (no row lookups), a covering index in this order: ({', '.join(cover)}).")
    ixname = "idx_" + "_".join(cover[:3]) if cover else "idx_cover"
    sql = changed + ";"
    if cover:
        sql += f"\n\n-- optional covering index\nCREATE INDEX {ixname} ON {tname} ({', '.join(cover)});"
    hl = {"hinglish": [
        "Indexed column ke upar function (jaise YEAR(col)) index se column chhupa deta hai: database ko har row pe "
        "calculate karna padta hai, seek nahi hota. Usi filter ko column pe seedhi range bana do, index use hoga.",
        "Composite index left se right use hota hai: pehle = / IN wale columns, phir ek range column; range ke baad ke "
        "columns seek ko chhota nahi karte."] + ([f"Covering index (row lookup ke bina): ({', '.join(cover)})."] if cover else []),
        "hindi": [
        "Indexed column के ऊपर function (जैसे YEAR(col)) column को index से छिपा देता है: database को हर row पर "
        "calculate करना पड़ता है, seek नहीं होता। उसी filter को column पर सीधी range बनाइए, index इस्तेमाल होगा।",
        "Composite index बाएँ से दाएँ इस्तेमाल होता है: पहले = / IN वाले columns, फिर एक range column; range के बाद के "
        "columns seek को छोटा नहीं करते।"] + ([f"Covering index (row lookup के बिना): ({', '.join(cover)})।"] if cover else [])}
    return {
        "title": _t("Why the index isn't used, and the rewrite that uses it",
                    "Index kyon use nahi ho raha, aur sahi rewrite", "Index क्यों इस्तेमाल नहीं हो रहा, और सही rewrite"),
        "points": {"en": pts_en or ["Filter on the bare column with a range so the index can seek."], **hl}, "sql": sql,
        "mistake": _t("Writing BETWEEN '2025-01-01' AND '2025-12-31' on a DATETIME column misses everything after midnight "
                      "on Dec 31. Use >= the start and < the next start, as above.",
                      "DATETIME column pe BETWEEN '2025-01-01' AND '2025-12-31' likhne se 31 Dec ki aadhi raat ke baad ka sab "
                      "chhoot jaata hai. Upar ki tarah >= start aur < agla start lo.",
                      "DATETIME column पर BETWEEN '2025-01-01' AND '2025-12-31' लिखने से 31 Dec की आधी रात के बाद का सब छूट "
                      "जाता है। ऊपर की तरह >= start और < अगला start लीजिए।"),
    }


def _json_sample(text: str):
    import json

    for m in re.finditer(r"\{", text or ""):
        depth, j = 0, m.start()
        while j < len(text):
            depth += {"{": 1, "}": -1}.get(text[j], 0)
            j += 1
            if depth == 0:
                break
        try:
            return json.loads(text[m.start():j])
        except ValueError:
            continue
    return None


def _array_in(obj, path="$"):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, list) and v and isinstance(v[0], dict):
                return f"{path}.{k}", v[0], k
            got = _array_in(v, f"{path}.{k}")
            if got:
                return got
    return None


@topic("json_array_rows", [r"json_table|openjson|jsonb_array_elements|unnest|json array|array of",
                           r"json|payload", r"total|sum|revenue|count|per\b|each\b|group|aggregat"], 2)
def _json_rows(text, tabs, idx, eng):
    t, cols = next(iter(tabs.items()), ("carts", ["cart_id", "payload"]))
    jcol = next((c for c in cols if re.search(r"payload|json|data|attrs|doc|body|details|meta", c, re.I)), cols[-1])
    sample = _json_sample(text) or {"items": [{"sku": "A1", "qty": 2, "price": 15.5}]}
    found = _array_in(sample) or ("$.items", {"sku": "A1", "qty": 2, "price": 15.5}, "items")
    path, item, arr = found
    fields = list(item.keys())

    def typ(v):
        if isinstance(v, bool):
            return {"sqlserver": "bit"}.get(eng, "BOOLEAN")
        if isinstance(v, int):
            return "INT"
        if isinstance(v, float):
            return "DECIMAL(12,2)"
        return "VARCHAR(100)"
    qty = next((f for f in fields if re.search(r"qty|quantity|count|units", f, re.I)), None)
    price = next((f for f in fields if re.search(r"price|amount|cost|rate", f, re.I)), None)
    per = re.search(r"\bper\s+(\w+)", text or "", re.I)
    grp = per.group(1) if per and per.group(1) in fields else next((f for f in fields if isinstance(item[f], str)), fields[0])
    cond = re.search(r"where\s+(\w+)\s*(>=|<=|>|<|=|!=)\s*(\d+(?:\.\d+)?)", text or "", re.I)
    cond = cond if cond and cond.group(1) in fields else None
    val_en = "revenue" if re.search(r"revenue|sales", text or "", re.I) else "total"
    measure = (f"{qty} * jt.{price}" if qty and price else (qty or price))
    if eng == "postgresql":
        cast = lambda f: f"(i->>'{f}')" + ("::int" if typ(item[f]) == "INT" else "::numeric" if typ(item[f]).startswith("DEC") else "")
        meas = f"{cast(qty)} * {cast(price)}" if qty and price else cast(qty or price)
        where = f"\nWHERE {cast(cond.group(1))} {cond.group(2)} {cond.group(3)}" if cond else ""
        arrpath = "->".join(f"'{p}'" for p in path[2:].split("."))
        sql = (f"SELECT i->>'{grp}' AS {grp}, SUM({meas}) AS {val_en}\nFROM {t} AS c\n"  # nosec B608 - SQL text shown to the person, never run by the app
               f"CROSS JOIN LATERAL jsonb_array_elements(c.{jcol}->{arrpath}) AS i{where}\n"
               f"GROUP BY i->>'{grp}'\nORDER BY {grp};")
    elif eng == "sqlserver":
        colsdef = ",\n    ".join(f"{f} {typ(item[f]).lower()} '$.{f}'" for f in fields)
        where = f"\nWHERE jt.{cond.group(1)} {cond.group(2)} {cond.group(3)}" if cond else ""
        sql = (f"SELECT jt.{grp}, SUM(jt.{measure}) AS {val_en}\nFROM {t} AS c\n"  # nosec B608 - SQL text shown to the person, never run by the app
               f"CROSS APPLY OPENJSON(c.{jcol}, '{path}') WITH (\n    {colsdef}) AS jt{where}\n"
               f"GROUP BY jt.{grp}\nORDER BY jt.{grp};")
    else:
        colsdef = ",\n    ".join(f"{f} {typ(item[f])} PATH '$.{f}'" for f in fields)
        where = f"\nWHERE jt.{cond.group(1)} {cond.group(2)} {cond.group(3)}" if cond else ""
        sql = (f"SELECT jt.{grp}, SUM(jt.{measure}) AS {val_en}\nFROM {t} AS c,\n"  # nosec B608 - SQL text shown to the person, never run by the app
               f"     JSON_TABLE(c.{jcol}, '{path}[*]' COLUMNS (\n    {colsdef})) AS jt{where}\n"
               f"GROUP BY jt.{grp}\nORDER BY jt.{grp};")
    fn = {"postgresql": "jsonb_array_elements()", "sqlserver": "OPENJSON() ... WITH"}.get(eng, "JSON_TABLE()")
    return {
        "title": _t("A JSON array as rows, then totals", "JSON array ko rows banakar total", "JSON array को rows बनाकर total"),
        "points": _t(
            [f"{fn} turns each element of {arr} into its own row, with typed columns, joined to its {t} row.",
             "After that it is ordinary SQL: filter with WHERE, total with SUM, group per value."],
            [f"{fn} {arr} ke har element ko alag row bana deta hai, typed columns ke saath, apni {t} row se juda.",
             "Uske baad normal SQL hai: WHERE se filter, SUM se total, har value ke hisaab se group."],
            [f"{fn} {arr} के हर element को अलग row बना देता है, typed columns के साथ, अपनी {t} row से जुड़ा।",
             "उसके बाद सामान्य SQL है: WHERE से filter, SUM से total, हर value के हिसाब से group।"]),
        "sql": sql,
        "mistake": _t("Reading money as FLOAT/DOUBLE: 15.5 * 3 can come back as 46.49999. Read it as DECIMAL, as above.",
                      "Paise ko FLOAT/DOUBLE padhna: 15.5 * 3 ka jawab 46.49999 aa sakta hai. Upar ki tarah DECIMAL padho.",
                      "पैसे को FLOAT/DOUBLE पढ़ना: 15.5 * 3 का जवाब 46.49999 आ सकता है। ऊपर की तरह DECIMAL पढ़िए।"),
    }


@topic("hierarchy_cycles", [r"recursive|hierarch|chain|tree|org chart|ancestor|descendant|subordinate|reports? to",
                            r"cycle|circular|loop|terminat|corrupt|infinite", r"manager|parent|boss|supervisor"], 2,
       must=(2,), avoid=r"connect by|origin|destination|\bedges?\b|\bpaths?\b|\broutes?\b")
def _hierarchy(text, tabs, idx, eng):
    t, cols = next(((n, c) for n, c in tabs.items() if pick(c, "parent")), ("employees", ["emp_id", "manager_id", "salary"]))
    par = pick(cols, "parent") or "manager_id"
    me = key_col(cols, avoid=(par,)) or cols[0]
    val = pick(cols, "num", avoid=(me, par))
    if eng == "postgresql":
        path0, step, seen, notseen = f"ARRAY[{me}]", f"u.path || m.{me}", f"m.{me} = ANY(u.path)", f"NOT e.{me} = ANY(d.path)"
        path0d, stepd = f"ARRAY[{me}]", f"d.path || e.{me}"
        rec, cyc0, cycx = "WITH RECURSIVE", "false", f"m.{me} = ANY(u.path)"
        notcyc, cycmax = "NOT u.is_cycle", "BOOL_OR(is_cycle)"
        depth_ok = "CASE WHEN NOT is_cycle THEN depth END"
    else:
        cat = (lambda *a: "CONCAT(" + ", ".join(a) + ")")
        typ = "VARCHAR(4000)" if eng == "sqlserver" else "CHAR(4000)"
        pos = (lambda needle, hay: f"CHARINDEX({needle}, {hay})") if eng == "sqlserver" else (lambda needle, hay: f"LOCATE({needle}, {hay})")
        path0 = f"CAST({cat(chr(39) + ',' + chr(39), me, chr(39) + ',' + chr(39))} AS {typ})"
        step = f"CAST({cat('u.path', 'm.' + me, chr(39) + ',' + chr(39))} AS {typ})"
        path0d = path0
        stepd = f"CAST({cat('d.path', 'e.' + me, chr(39) + ',' + chr(39))} AS {typ})"
        needle_m = cat(chr(39) + "," + chr(39), "m." + me, chr(39) + "," + chr(39))
        needle_e = cat(chr(39) + "," + chr(39), "e." + me, chr(39) + "," + chr(39))
        cycx = f"CASE WHEN {pos(needle_m, 'u.path')} > 0 THEN 1 ELSE 0 END"
        notseen = f"{pos(needle_e, 'd.path')} = 0"
        rec, cyc0 = ("WITH" if eng == "sqlserver" else "WITH RECURSIVE"), "0"
        notcyc, cycmax = "u.is_cycle = 0", "MAX(is_cycle)"
        depth_ok = "CASE WHEN is_cycle = 0 THEN depth END"
    vcol = f", {val}" if val else ""
    vstep = f", e.{val}" if val else ""
    sql = (f"{rec} up AS (                 -- walk up from each person: how many managers above\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"  SELECT {me}, {par} AS next_up, 0 AS depth, {path0} AS path, {cyc0} AS is_cycle\n"
           f"  FROM {t}\n  UNION ALL\n"
           f"  SELECT u.{me}, m.{par}, u.depth + 1, {step}, {cycx}\n"
           f"  FROM up AS u JOIN {t} AS m ON m.{me} = u.next_up\n"
           f"  WHERE {notcyc}                  -- stop at a repeat: a circular reference ends here\n),\n"
           f"down AS (                          -- walk down from each person: everyone under them\n"
           f"  SELECT {me} AS top_id, {me}{vcol}, 0 AS lvl, {path0d} AS path\n  FROM {t}\n  UNION ALL\n"
           f"  SELECT d.top_id, e.{me}{vstep}, d.lvl + 1, {stepd}\n"
           f"  FROM down AS d JOIN {t} AS e ON e.{par} = d.{me}\n"
           f"  WHERE {notseen}\n)\n"
           f"SELECT p.{me},\n       COALESCE(u.chain_depth, 0) AS chain_depth,\n       u.in_cycle"
           + (f",\n       COALESCE(s.subordinate_{val}, 0) AS subordinate_{val}" if val else "") +
           f"\nFROM {t} AS p\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"LEFT JOIN (SELECT {me}, MAX({depth_ok}) AS chain_depth, {cycmax} AS in_cycle\n"
           f"           FROM up GROUP BY {me}) AS u ON u.{me} = p.{me}\n"
           + (f"LEFT JOIN (SELECT top_id, SUM({val}) AS subordinate_{val}\n"  # nosec B608 - SQL text shown to the person, never run by the app
              f"           FROM down WHERE lvl > 0 GROUP BY top_id) AS s ON s.top_id = p.{me}\n" if val else "") +
           f"ORDER BY p.{me}" + (" OPTION (MAXRECURSION 1000);" if eng == "sqlserver" else ";"))
    guard = {"postgresql": "an array of the ids already visited (PostgreSQL 14+ can also write CYCLE ... SET ... USING)",
             "sqlserver": "a text path of the ids already visited (CHARINDEX), with MAXRECURSION as a backstop",
             }.get(eng, "a text path of the ids already visited (LOCATE), with cte_max_recursion_depth (1000) as a backstop")
    return {
        "title": _t("Walking a hierarchy safely (depth, totals below, cycles)",
                    "Hierarchy ko safely chalna (depth, neeche ka total, cycle)",
                    "Hierarchy को सुरक्षित चलना (depth, नीचे का total, cycle)"),
        "points": _t(
            [f"Two recursive walks: up the {par} links for each person's depth, and down for everyone under them.",
             f"Each walk carries {guard}. A step that would revisit an id stops, so a loop like A manages B, B manages A "
             "ends instead of running forever, and in_cycle flags it.",
             "chain_depth counts the managers above (0 for the top)." + (f" subordinate_{val} adds up everyone below." if val else "")],
            [f"Do recursive walk: har insaan ki depth ke liye {par} ke saath upar, aur unke neeche sab ke liye neeche.",
             "Har walk mein pehle dekhi ids ka record chalta hai. Jo step kisi id pe dobara jaaye woh ruk jaata hai, to "
             "A manages B, B manages A jaisa loop hamesha nahi chalta, aur in_cycle use flag karta hai.",
             "chain_depth upar ke managers ginta hai (top ke liye 0)." + (f" subordinate_{val} neeche sabka jod hai." if val else "")],
            [f"दो recursive walk: हर व्यक्ति की depth के लिए {par} के साथ ऊपर, और उनके नीचे सबके लिए नीचे।",
             "हर walk में पहले देखी ids का record चलता है। जो step किसी id पर दोबारा जाए वह रुक जाता है, तो A manages B, "
             "B manages A जैसा loop हमेशा नहीं चलता, और in_cycle उसे flag करता है।",
             "chain_depth ऊपर के managers गिनता है (top के लिए 0)।" + (f" subordinate_{val} नीचे सबका जोड़ है।" if val else "")]),
        "sql": sql,
        "mistake": _t("Relying only on a recursion limit: it ends a cycle with an error, not with an answer. Track the path.",
                      "Sirf recursion limit pe bharosa: woh cycle ko error se rokta hai, jawab se nahi. Path track karo.",
                      "सिर्फ़ recursion limit पर भरोसा: वह cycle को error से रोकता है, जवाब से नहीं। Path track कीजिए।"),
    }


@topic("skip_locked_queue", [r"queue|jobs?\b|tasks?\b|workers?", r"concurren|parallel|workers?|threads?",
                             r"skip locked|lock waits?|without waiting|no wait|duplicate|twice|atomic|same job"], 3)
def _queue(text, tabs, idx, eng):
    t, cols = next(iter(tabs.items()), ("job_queue", ["id", "status", "priority", "run_after"]))
    st = pick(cols, "status") or "status"
    pr = pick(cols, "prio")
    when = pick(cols, "time")
    pk = "id" if "id" in cols else (key_col(cols) or cols[0])
    n = _num(r"(?:up to|at most|fetch|grab|take|claim|pick)\s+(\d+)", text, 10)
    pend = re.search(r"\b(pending|queued|new|ready|waiting|open)\b", text or "", re.I)
    pend = pend.group(1).lower() if pend else "pending"
    order = f"{pr} DESC, {pk} DESC" if pr else f"{pk}"
    now = {"postgresql": "now()", "sqlserver": "SYSDATETIME()"}.get(eng, "NOW()")
    where = f"{st} = '{pend}'" + (f" AND {when} <= {now}" if when else "")
    ixcols = f"{st}, {pr}" if pr else st
    if eng == "postgresql":
        sql = (f"UPDATE {t} SET {st} = 'processing'\nWHERE {pk} IN (\n  SELECT {pk} FROM {t}\n  WHERE {where}\n"  # nosec B608 - SQL text shown to the person, never run by the app
               f"  ORDER BY {order}\n  LIMIT {n}\n  FOR UPDATE SKIP LOCKED)\nRETURNING {pk};"
               f"\n\nCREATE INDEX idx_{t}_pick ON {t} ({ixcols});")
    elif eng == "sqlserver":
        sql = (f"WITH pick AS (\n  SELECT TOP ({n}) * FROM {t} WITH (ROWLOCK, UPDLOCK, READPAST)\n  WHERE {where}\n"  # nosec B608 - SQL text shown to the person, never run by the app
               f"  ORDER BY {order})\nUPDATE pick SET {st} = 'processing'\nOUTPUT inserted.{pk};"
               f"\n\nCREATE INDEX idx_{t}_pick ON {t} ({ixcols});")
    else:
        sql = (f"SET TRANSACTION ISOLATION LEVEL READ COMMITTED;   -- for this transaction only\n"  # nosec B608 - SQL text shown to the person, never run by the app
               f"START TRANSACTION;\nSELECT {pk} FROM {t}\nWHERE {where}\nORDER BY {order}\nLIMIT {n}\n"
               f"FOR UPDATE SKIP LOCKED;\n-- the app marks exactly the ids it got back:\n"
               f"UPDATE {t} SET {st} = 'processing' WHERE {pk} IN (3, 4, 7);   -- e.g. if it got 3, 4 and 7\nCOMMIT;"
               f"\n\nCREATE INDEX idx_{t}_pick ON {t} ({ixcols});")
    one = {"postgresql": "In PostgreSQL it is one statement: the UPDATE takes the ids from a SKIP LOCKED sub-select and "
                         "RETURNING hands them to the worker.",
           "sqlserver": "In SQL Server, READPAST skips rows other workers hold and UPDLOCK keeps the rows you read until "
                        "you change them; OUTPUT hands the ids back."}.get(
        eng, "In MySQL/MariaDB keep it as a SELECT ... FOR UPDATE SKIP LOCKED and an UPDATE by those ids, in one short "
             "transaction, under READ COMMITTED. In the lab under the default REPEATABLE READ, the gap locks the pick takes "
             "made two workers' UPDATEs wait on each other until both timed out; under READ COMMITTED both went through at "
             "once. Folding it into one UPDATE ... JOIN (SELECT ... SKIP LOCKED) also made the second worker wait.")
    return {
        "title": _t("A job queue many workers can share (SKIP LOCKED)", "Kai workers ke liye job queue (SKIP LOCKED)",
                    "कई workers के लिए job queue (SKIP LOCKED)"),
        "points": _t(
            [f"FOR UPDATE locks the {n} rows a worker takes; SKIP LOCKED makes the others step over locked rows instead of "
             "waiting, so no lock waits and no job taken twice.", one,
             f"The index has to match the ORDER BY exactly (index ({ixcols}), ORDER BY {order}). In the lab on MySQL 8.4 "
             f"and MariaDB, with a mismatched index the database sorted first and the first worker locked every {pend} job; "
             "the next workers got nothing." if eng not in ("postgresql", "sqlserver") else
             f"The index ({ixcols}) lets each worker read the top {pend} jobs without sorting the whole table."],
            [f"FOR UPDATE worker ki li hui {n} rows lock karta hai; SKIP LOCKED baaki workers ko locked rows chhod kar aage "
             "badhne deta hai, intezaar nahi, to na lock wait na koi job do baar.",
             "MySQL/MariaDB mein ek chhote READ COMMITTED transaction mein SELECT ... FOR UPDATE SKIP LOCKED aur un ids ka "
             "UPDATE rakho. Lab mein default REPEATABLE READ ke gap locks ki wajah se do workers ke UPDATE ek doosre ka "
             "intezaar karte rahe; READ COMMITTED mein dono turant chale."
             if eng not in ("postgresql", "sqlserver") else one,
             f"Index ORDER BY se bilkul match hona chahiye (index ({ixcols}), ORDER BY {order}). Lab mein galat index ke "
             f"saath database ne pehle sort kiya aur pehle worker ne saari {pend} jobs lock kar li; baaki ko kuch nahi mila."],
            [f"FOR UPDATE worker की ली हुई {n} rows lock करता है; SKIP LOCKED बाकी workers को locked rows छोड़कर आगे बढ़ने "
             "देता है, इंतज़ार नहीं, तो न lock wait न कोई job दो बार।",
             "MySQL/MariaDB में एक छोटे READ COMMITTED transaction में SELECT ... FOR UPDATE SKIP LOCKED और उन ids का UPDATE "
             "रखिए। Lab में default REPEATABLE READ के gap locks की वजह से दो workers के UPDATE एक दूसरे का इंतज़ार करते रहे; "
             "READ COMMITTED में दोनों तुरंत चले।"
             if eng not in ("postgresql", "sqlserver") else one,
             f"Index ORDER BY से बिल्कुल मेल खाना चाहिए (index ({ixcols}), ORDER BY {order})। Lab में गलत index के साथ "
             f"database ने पहले sort किया और पहले worker ने सारी {pend} jobs lock कर लीं; बाकी को कुछ नहीं मिला।"]),
        "sql": sql,
        "mistake": _t("SELECT the next jobs, then UPDATE them in a second step without a lock: two workers read the same "
                      "rows and both run them.",
                      "Pehle SELECT, phir bina lock ke alag UPDATE: do workers same rows padhte hain aur dono chala dete hain.",
                      "पहले SELECT, फिर बिना lock के अलग UPDATE: दो workers वही rows पढ़ते हैं और दोनों चला देते हैं।"),
    }


@topic("rr_snapshot_reads", [r"repeatable read|snapshot|mvcc|isolation", r"transaction\s*[ab12]|another transaction|"
                             r"concurrent|commits?|inserts? (a )?new row", r"count|select|sees?|returns?"], 3)
def _rr(text, tabs, idx, eng):
    n0 = _num(r"returns?\s*(\d+)", text, 5)
    k = _num(r"inserts?\s+(\d+)\s+(?:new\s+)?rows", text, 1)
    t = text or ""
    after = t[t.lower().find("commit"):] if "commit" in t.lower() else t
    if re.search(r"\bDELETE\b", after, re.I):
        act, seen = "DELETE", 0
    elif re.search(r"\bUPDATE\b", after, re.I):
        act, seen = "UPDATE", n0 + k
    elif re.search(r"FOR UPDATE|FOR SHARE|LOCK IN SHARE MODE", after, re.I):
        act, seen = "locking read", n0
    else:
        act, seen = None, n0
    if eng in ("postgresql",):
        seen = 0 if act == "DELETE" else n0
    if eng == "sqlserver":
        seen = 0 if act == "DELETE" else n0 + k
        return _rr_sqlserver(n0, k, act, seen)
    en = []
    if eng == "postgresql":
        en += [f"PostgreSQL: {seen}. Every statement in a REPEATABLE READ transaction, the {act or 'SELECT'} included, works "
               "on the snapshot taken at its first query, so the new row stays invisible (a change to a row someone else "
               "changed would fail with a serialization error instead)."]
    else:
        m11 = act is not None
        en += [f"Transaction A sees {seen}." + (f" On MariaDB 11.8 the {act} stops with error 1020 instead (see below)."
                                                 if m11 and eng == "mariadb" else ""),
               "A plain SELECT under REPEATABLE READ is a consistent read: it reads the snapshot taken at A's first read, "
               f"so it said {n0} and keeps saying {n0}."]
        if act == "UPDATE":
            en.append(f"UPDATE (and DELETE, SELECT ... FOR UPDATE / FOR SHARE) is a current read: it works on the latest "
                      f"committed rows, so it also changes B's new row ({n0 + k} rows). A row A has changed itself becomes "
                      f"part of A's view, so the next SELECT counts {n0 + k}. That is the InnoDB phantom.")
        elif act == "DELETE":
            en.append(f"DELETE is a current read: it deletes all {n0 + k} rows, B's too, so the next SELECT counts 0.")
        elif act == "locking read":
            en.append(f"The locking read itself counts {n0 + k} (it reads the latest rows), but it changes nothing, so the "
                      f"next plain SELECT still reads the snapshot: {n0}.")
        en.append(f"Lab: MySQL 8.4 and MariaDB 10.11 both gave {n0} → {seen} for this sequence. PostgreSQL's REPEATABLE READ "
                  f"gives {0 if act == 'DELETE' else n0}: every statement there uses the snapshot.")
        if m11:
            en.append(f"MariaDB 11.8 has innodb_snapshot_isolation ON by default (10.11 has it OFF): in the lab A's {act} hit "
                      "B's new rows, failed with error 1020 (Record has changed since last read) and A's whole transaction "
                      "was rolled back. Catch 1020 and run the transaction again; SET SESSION innodb_snapshot_isolation = OFF "
                      "gives the 10.11 result.")
    if eng == "postgresql":
        hl = [f"Transaction A ko {seen} dikhega.",
              "PostgreSQL ke REPEATABLE READ mein har statement, UPDATE bhi, pehli query ke snapshot pe chalta hai, isliye B ki "
              "nayi row A ko nahi dikhti."]
        hi = [f"Transaction A को {seen} दिखेगा।",
              "PostgreSQL के REPEATABLE READ में हर statement, UPDATE भी, पहली query के snapshot पर चलता है, इसलिए B की नई row "
              "A को नहीं दिखती।"]
        return _rr_out(en, hl, hi)
    hl = [f"Transaction A ko {seen} dikhega.",
          f"REPEATABLE READ mein simple SELECT snapshot padhta hai ({n0}). UPDATE/DELETE/FOR UPDATE latest committed rows pe "
          "chalte hain (current read), to B ki nayi row bhi badalti hai; A ki badli row A ko dikhne lagti hai.",
          "Lab: MySQL 8.4 aur MariaDB 10.11 dono ne yahi diya."] + (
          [f"MariaDB 11.8 mein innodb_snapshot_isolation default ON hai: lab mein A ka {act} error 1020 (Record has changed "
           "since last read) se ruka aur A ka poora transaction rollback hua. 1020 pakad kar transaction dobara chalayein."]
          if act else [])
    hi = [f"Transaction A को {seen} दिखेगा।",
          f"REPEATABLE READ में सामान्य SELECT snapshot पढ़ता है ({n0})। UPDATE/DELETE/FOR UPDATE latest committed rows पर "
          "चलते हैं (current read), तो B की नई row भी बदलती है; A की बदली row A को दिखने लगती है।",
          "Lab: MySQL 8.4 और MariaDB 10.11 दोनों ने यही दिया।"] + (
          [f"MariaDB 11.8 में innodb_snapshot_isolation default ON है: lab में A का {act} error 1020 (Record has changed "
           "since last read) से रुका और A का पूरा transaction rollback हुआ। 1020 पकड़कर transaction दोबारा चलाएँ।"]
          if act else [])
    return _rr_out(en, hl, hi)


def _rr_sqlserver(n0, k, act, seen):
    en = [f"Transaction A sees {seen}.",
          "SQL Server's REPEATABLE READ takes no snapshot (unless you use SNAPSHOT isolation). It reads the latest committed "
          f"rows and keeps a shared lock on each row it read until A commits, so B can't change or delete those {n0} rows. "
          "A new row isn't one of them, so B's INSERT goes through: that is a phantom.",
          f"A's next statements read the latest rows again, so {act or 'the SELECT'} sees B's row too."
          + (f" The UPDATE changed {n0 + k} rows." if act == "UPDATE" else ""),
          f"Lab: SQL Server 2022 gave {n0} → {seen}. SERIALIZABLE locks the range as well, so B's INSERT would wait for A."]
    hl = [f"Transaction A ko {seen} dikhega.",
          "SQL Server ka REPEATABLE READ snapshot nahi leta: latest committed rows padhta hai aur padhi hui rows pe lock rakhta "
          "hai, par nayi row (phantom) ko nahi rokta. SERIALIZABLE B ka INSERT rok dega."]
    hi = [f"Transaction A को {seen} दिखेगा।",
          "SQL Server का REPEATABLE READ snapshot नहीं लेता: latest committed rows पढ़ता है और पढ़ी गई rows पर lock रखता है, "
          "पर नई row (phantom) को नहीं रोकता। SERIALIZABLE B का INSERT रोक देगा।"]
    return _rr_out(en, hl, hi)


def _rr_out(en, hl, hi):
    return {
        "title": _t("REPEATABLE READ: snapshot reads vs current reads", "REPEATABLE READ: snapshot read vs current read",
                    "REPEATABLE READ: snapshot read बनाम current read"),
        "points": {"en": en, "hinglish": hl, "hindi": hi}, "sql": "",
        "mistake": _t("Thinking REPEATABLE READ freezes everything A touches. To make B wait instead, take the lock first: "
                      "SELECT ... FOR UPDATE at the start (or use SERIALIZABLE).",
                      "Ye maanna ki REPEATABLE READ sab kuch freeze kar deta hai. B ko rokna ho to shuru mein "
                      "SELECT ... FOR UPDATE lo (ya SERIALIZABLE).",
                      "यह मानना कि REPEATABLE READ सब कुछ freeze कर देता है। B को रोकना हो तो शुरू में SELECT ... FOR UPDATE "
                      "लीजिए (या SERIALIZABLE)।"),
    }


@topic("rolling_distinct", [r"rolling|moving|sliding|trailing|last \d+ days|\d+\s*-?\s*day", r"distinct|unique",
                            r"count|users|visitors|customers"], 3)
def _rolling(text, tabs, idx, eng):
    t, cols = next(iter(tabs.items()), ("daily_logins", ["activity_date", "user_id"]))
    d = pick(cols, "time") or cols[0]
    u = key_col(cols, avoid=(d,)) or cols[-1]
    n = _num(r"(\d+)-day|last\s+(\d+)\s+days|(\d+)\s+day\s+(?:rolling|window|moving)", text, 0)
    n = n or _num(r"(\d+)\s*-?\s*day", text, 7)
    lo = {"postgresql": f"d.{d} - {n - 1}", "sqlserver": f"DATEADD(DAY, -{n - 1}, d.{d})"}.get(eng, f"d.{d} - INTERVAL {n - 1} DAY")
    sql = (f"SELECT d.{d}, COUNT(DISTINCT l.{u}) AS distinct_{n}d\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"FROM (SELECT DISTINCT {d} FROM {t}) AS d\n"
           f"JOIN {t} AS l\n  ON l.{d} BETWEEN {lo} AND d.{d}\n"
           f"GROUP BY d.{d}\nORDER BY d.{d};\n\n"
           f"CREATE INDEX idx_{t}_{d}_{u} ON {t} ({d}, {u});")
    return {
        "title": _t(f"Rolling {n}-day distinct count", f"Rolling {n}-din distinct count", f"Rolling {n}-दिन distinct count"),
        "points": _t(
            ["MySQL, MariaDB, PostgreSQL and SQL Server don't allow COUNT(DISTINCT ...) as a window function, and a running "
             "sum of daily distinct counts would count a person once per day.",
             f"So each date joins the rows of its own {n}-day window, and COUNT(DISTINCT {u}) counts each person once there.",
             f"The index ({d}, {u}) lets every window be read as a short range from the index alone."],
            ["Inmein se koi bhi database COUNT(DISTINCT ...) ko window function nahi banne deta, aur roz ke distinct counts "
             "jodne se ek insaan har din ek baar gina jaata hai.",
             f"Isliye har date apni {n}-din window ki rows se join hoti hai, aur COUNT(DISTINCT {u}) har insaan ko wahan ek baar ginta hai.",
             f"Index ({d}, {u}) se har window index se hi chhoti range mein padhi jaati hai."],
            ["इनमें से कोई भी database COUNT(DISTINCT ...) को window function नहीं बनने देता, और रोज़ के distinct counts "
             "जोड़ने से एक व्यक्ति हर दिन एक बार गिना जाता है।",
             f"इसलिए हर date अपनी {n}-दिन window की rows से join होती है, और COUNT(DISTINCT {u}) हर व्यक्ति को वहाँ एक बार गिनता है।",
             f"Index ({d}, {u}) से हर window index से ही छोटी range में पढ़ी जाती है।"]),
        "sql": sql,
        "mistake": _t(f"If {d} holds a time as well as a date, compare whole days (DATE({d})) or the window loses part "
                      "of its first day. Days with no rows at all don't appear; join a calendar of dates if you need them.",
                      f"Agar {d} mein time bhi hai to poore din compare karo (DATE({d})), warna window ka pehla din adhoora "
                      "rehta hai. Jin dino mein koi row nahi, woh nahi aate; chahiye to dates ki calendar table se join karo.",
                      f"अगर {d} में time भी है तो पूरे दिन compare कीजिए (DATE({d})), वरना window का पहला दिन अधूरा रहता है। "
                      "जिन दिनों में कोई row नहीं, वे नहीं आते; चाहिए तो dates की calendar table से join कीजिए।"),
    }


@topic("upsert_autoinc_gaps", [r"on duplicate key|upsert|on conflict", r"auto.?increment|gaps?|burn|jumps?|skipped ids?",
                               r"alias|values\(\)|8\.0\.\d+|new\.|modern"], 2)
def _odku(text, tabs, idx, eng):
    m = re.search(r"INSERT INTO\s+(\w+)\s*\(([^)]*)\)\s*VALUES\s*\(([^)]*)\)\s*ON DUPLICATE KEY UPDATE\s+(.+?);", text or "",
                  re.I | re.S)
    if m:
        t, cols, vals, upd = m.group(1), [c.strip() for c in m.group(2).split(",")], m.group(3).strip(), m.group(4).strip()
    elif tabs:
        t, tc = next(iter(tabs.items()))
        num = pick(tc, "num") or tc[-1]
        uniq = next((c for c in tc if re.search(rf"\b{c}\s+UNIQUE\b", text or "", re.I)), None) or \
            next((c for c in tc if c != num and not re.search(r"^id$|auto", c, re.I)), tc[0])
        um = re.search(r"ON DUPLICATE KEY UPDATE\s+(\w+\s*=\s*\w+\s*\+\s*\d+)", text or "", re.I)
        cols, vals, upd = [uniq, num], "'/home', 1", um.group(1) if um else f"{num} = {num} + 1"
    else:
        t, cols, vals, upd = "metrics", ["metric_key", "hit_count"], "'api_v1', 1", "hit_count = hit_count + 1"
    tcols = tabs.get(t) or []
    uniq = next((c for c in cols if c in tcols and re.search(rf"\b{c}\b[^,]*\bUNIQUE\b", text or "", re.I)), cols[0])
    target = upd.split("=")[0].strip()
    upd_alias = re.sub(r"VALUES\s*\(\s*(\w+)\s*\)", r"new.\1", upd, flags=re.I)
    if upd_alias == upd and target in cols:
        upd_alias = f"{target} = {t}.{target} + new.{target}"
    alias = f"INSERT INTO {t} ({', '.join(cols)}) VALUES ({vals}) AS new\nON DUPLICATE KEY UPDATE {upd_alias};"  # nosec B608 - SQL text shown to the person, never run by the app
    first = (f"UPDATE {t} SET {upd} WHERE {uniq} = {vals.split(',')[0].strip()};\n"  # nosec B608 - SQL text shown to the person, never run by the app
             f"-- only when that changed 0 rows (a new key):\n"
             f"INSERT INTO {t} ({', '.join(cols)}) VALUES ({vals})" + (f" AS new\nON DUPLICATE KEY UPDATE {upd_alias};"
                                                                     if eng != "mariadb" else
                                                                     f"\nON DUPLICATE KEY UPDATE {upd};"))
    en = ["InnoDB takes the next AUTO_INCREMENT value when the INSERT starts, before it knows the key already exists. When "
          "the duplicate is found it runs the UPDATE instead, and that value is never given back. Every update burns an id "
          "(lab: 5 upserts of one key, then a new key got id 6 on MySQL 8.4 and MariaDB). innodb_autoinc_lock_mode doesn't "
          "change this for single-row inserts.",
          "The 8.0.19+ alias form replaces VALUES(col), which is deprecated from 8.0.20. It is shorter, not gap-free."
          if eng != "mariadb" else "MariaDB has no row alias (the lab got a syntax error): it keeps VALUES(col).",
          f"To stop the gaps: UPDATE first and INSERT only for a new key (below), or drop the surrogate id and make {uniq} "
          "the primary key. " + ("With BIGINT, running out of ids isn't a real risk, so the gaps are only cosmetic."
                                 if re.search(r"\bBIGINT\b", text or "", re.I) else
                                 "With a plain INT id, heavy upserts can use up all 2,147,483,647 values; BIGINT removes that risk.")]
    hl = ["InnoDB INSERT shuru hote hi agla AUTO_INCREMENT le leta hai, key duplicate hai ye pata chalne se pehle. Phir "
          "UPDATE chalta hai aur woh value wapas nahi milti: har update ek id kha jaata hai (lab mein 5 upsert ke baad nayi "
          "key ko id 6 mili).",
          "8.0.19+ ka alias form VALUES(col) ki jagah hai (8.0.20 se deprecated). Chhota hai, gap band nahi karta."
          if eng != "mariadb" else "MariaDB mein row alias nahi hai (lab mein syntax error); wahan VALUES(col) hi chalta hai.",
          f"Gap rokne ke liye: pehle UPDATE, nayi key pe hi INSERT (neeche), ya surrogate id hata kar {uniq} ko primary key banao."]
    hi = ["InnoDB INSERT शुरू होते ही अगला AUTO_INCREMENT ले लेता है, key duplicate है यह पता चलने से पहले। फिर UPDATE "
          "चलता है और वह value वापस नहीं मिलती: हर update एक id खा जाता है (lab में 5 upsert के बाद नई key को id 6 मिली)।",
          "8.0.19+ का alias form VALUES(col) की जगह है (8.0.20 से deprecated)। छोटा है, gap बंद नहीं करता।"
          if eng != "mariadb" else "MariaDB में row alias नहीं है (lab में syntax error); वहाँ VALUES(col) ही चलता है।",
          f"Gap रोकने के लिए: पहले UPDATE, नई key पर ही INSERT (नीचे), या surrogate id हटाकर {uniq} को primary key बनाइए।"]
    sql = ("" if eng == "mariadb" else f"-- the 8.0.19+ alias syntax\n{alias}\n\n") + f"-- no burnt ids for keys that exist\n{first}"
    mistake = _t("Trying to close the gaps by resetting AUTO_INCREMENT: it can't go below MAX(id)+1, and ids that "
                 "are gone stay gone. Nothing should rely on ids being consecutive.",
                 "AUTO_INCREMENT reset karke gap bharna: woh MAX(id)+1 se neeche nahi jaata, gayi ids wapas nahi aati. "
                 "Kuch bhi lagaataar ids pe nirbhar nahi hona chahiye.",
                 "AUTO_INCREMENT reset करके gap भरना: वह MAX(id)+1 से नीचे नहीं जाता, गई ids वापस नहीं आतीं। कुछ भी "
                 "लगातार ids पर निर्भर नहीं होना चाहिए।")
    if eng == "sqlserver":
        en = ["SQL Server has no ON DUPLICATE KEY. An INSERT that fails on the unique key still uses up its IDENTITY value "
              "(lab on SQL Server 2022: id 1, then 4 failed duplicate inserts, then a new key got id 6).",
              f"So update first and insert only a new key, in one transaction. UPDLOCK, HOLDLOCK on the UPDATE stops two "
              f"sessions both inserting the same new {uniq} at once. No id is used for a key that exists.",
              "MERGE can do the same in one statement (also gap-free in the lab), but it needs WITH (HOLDLOCK) to be safe "
              "under concurrency, so the two-step form below is the clearer one."]
        hl = ["SQL Server mein ON DUPLICATE KEY nahi hai. Unique key pe fail hua INSERT bhi apni IDENTITY value kha jaata hai "
              "(lab: 4 fail inserts ke baad nayi key ko id 6 mili).",
              "Isliye ek transaction mein pehle UPDATE (UPDLOCK, HOLDLOCK ke saath), aur 0 rows badli hon tabhi INSERT."]
        hi = ["SQL Server में ON DUPLICATE KEY नहीं है। Unique key पर fail हुआ INSERT भी अपनी IDENTITY value खा जाता है "
              "(lab: 4 fail inserts के बाद नई key को id 6 मिली)।",
              "इसलिए एक transaction में पहले UPDATE (UPDLOCK, HOLDLOCK के साथ), और 0 rows बदलें तभी INSERT।"]
        sql = (f"BEGIN TRANSACTION;\nUPDATE {t} WITH (UPDLOCK, HOLDLOCK) SET {upd} WHERE {uniq} = {vals.split(',')[0].strip()};\n"  # nosec B608 - SQL text shown to the person, never run by the app
               f"IF @@ROWCOUNT = 0\n  INSERT INTO {t} ({', '.join(cols)}) VALUES ({vals});\nCOMMIT;")
        mistake = _t("Trying to close the gaps by reseeding IDENTITY (DBCC CHECKIDENT): ids that are gone stay gone, and a "
                     "seed below MAX(id) makes later inserts fail. Nothing should rely on ids being consecutive.",
                     "DBCC CHECKIDENT se IDENTITY reseed karke gap bharna: gayi ids wapas nahi aati, aur MAX(id) se neeche "
                     "seed karne pe aage ke inserts fail honge.",
                     "DBCC CHECKIDENT से IDENTITY reseed करके gap भरना: गई ids वापस नहीं आतीं, और MAX(id) से नीचे seed करने पर "
                     "आगे के inserts fail होंगे।")
    if eng == "postgresql":
        en = ["PostgreSQL does the same: INSERT ... ON CONFLICT calls nextval() for the id before it finds the conflict, so "
              "every update uses up a sequence value (lab on PostgreSQL 16: 5 upserts of one key, then a new key got id 6). "
              "UPDATE first, INSERT only for a new key, stops it."]
        hl = ["PostgreSQL mein bhi yahi: INSERT ... ON CONFLICT conflict milne se pehle id ke liye nextval() le leta hai, to har "
              "update ek sequence value kha jaata hai (lab: 5 upsert ke baad nayi key ko id 6). Pehle UPDATE, nayi key pe hi "
              "INSERT."]
        hi = ["PostgreSQL में भी यही: INSERT ... ON CONFLICT conflict मिलने से पहले id के लिए nextval() ले लेता है, तो हर update "
              "एक sequence value खा जाता है (lab: 5 upsert के बाद नई key को id 6)। पहले UPDATE, नई key पर ही INSERT।"]
        sql = (f"UPDATE {t} SET {upd} WHERE {uniq} = {vals.split(',')[0].strip()};\n-- only when that changed 0 rows:\n"  # nosec B608 - SQL text shown to the person, never run by the app
               f"INSERT INTO {t} ({', '.join(cols)}) VALUES ({vals})\nON CONFLICT ({uniq}) DO UPDATE SET {target} = {t}.{target} + EXCLUDED.{target};")
    return {
        "title": _t("Upserts and AUTO_INCREMENT gaps", "Upsert aur AUTO_INCREMENT gaps", "Upsert और AUTO_INCREMENT gaps"),
        "points": {"en": en, "hinglish": hl, "hindi": hi}, "sql": sql, "mistake": mistake,
    }


@topic("top_n_per_group", [r"lateral|cross apply|outer apply|top\s*\d+|top-?n|highest|lowest|first \d+|best \d+",
                           r"per (dept|department|group|category|customer|user|class|team|store|region)|each (dept|department|"
                           r"group|category|customer|user|class|team|store|region)|for every|in each",
                           r"lateral|apply|includ\w* (departments|groups|categories|those|ones)? ?(that|with)? ?(currently )?"
                           r"(have|has|with) (zero|no)|empty|ties|with ties"], 2, must=(1,), avoid=r"distinct on")
def _topn(text, tabs, idx, eng):
    names = list(tabs.items())
    if len(names) == 1 and len(names[0][1]) >= 3:   # one table: rank inside it, ties kept
        return _topn_one(text, names[0][0], names[0][1], eng)
    parent = next(((n, c) for n, c in names if any(re.search(r"name|title", x, re.I) for x in c)), names[0] if names else
                  ("departments", ["dept_id", "dept_name"]))
    child = next(((n, c) for n, c in names if n != parent[0]), ("salaries", ["emp_id", "dept_id", "salary"]))
    pk = next((c for c in parent[1] if c in child[1]), key_col(parent[1]) or parent[1][0])
    val = pick(child[1], "num") or child[1][-1]
    cid = key_col(child[1], avoid=(pk,)) or child[1][0]
    n = _num(r"top\s*(\d+)|first\s+(\d+)|best\s+(\d+)", text, 3)
    desc = "ASC" if re.search(r"lowest|cheapest|smallest|least", text or "", re.I) else "DESC"
    pcols = ", ".join(f"p.{c}" for c in parent[1])
    p, c = parent[0], child[0]
    lateral = (f"SELECT {pcols}, t.{cid}, t.{val}\nFROM {p} AS p\nLEFT JOIN LATERAL (\n  SELECT x.{cid}, x.{val}\n"  # nosec B608 - SQL text shown to the person, never run by the app
               f"  FROM {c} AS x\n  WHERE x.{pk} = p.{pk}\n  ORDER BY x.{val} {desc}, x.{cid}\n  LIMIT {n}\n) AS t ON TRUE\n"
               f"ORDER BY p.{pk}, t.{val} {desc};")
    window = (f"SELECT {pcols}, r.{cid}, r.{val}\nFROM {p} AS p\nLEFT JOIN (\n"  # nosec B608 - SQL text shown to the person, never run by the app
              f"  SELECT x.{cid}, x.{pk}, x.{val},\n         ROW_NUMBER() OVER (PARTITION BY x.{pk} ORDER BY x.{val} {desc}, x.{cid}) AS rn\n"
              f"  FROM {c} AS x\n) AS r ON r.{pk} = p.{pk} AND r.rn <= {n}\nORDER BY p.{pk}, r.{val} {desc};")
    apply = (f"SELECT {pcols}, t.{cid}, t.{val}\nFROM {p} AS p\nOUTER APPLY (\n  SELECT TOP ({n}) x.{cid}, x.{val}\n"  # nosec B608 - SQL text shown to the person, never run by the app
             f"  FROM {c} AS x\n  WHERE x.{pk} = p.{pk}\n  ORDER BY x.{val} {desc}, x.{cid}\n) AS t\nORDER BY p.{pk}, t.{val} {desc};")
    sql = {"sqlserver": apply, "mariadb": window}.get(eng, lateral)
    note = {"mariadb": "MariaDB has no LATERAL (the lab got a syntax error), so this is the same result with ROW_NUMBER().",
            "sqlserver": "SQL Server writes LATERAL as OUTER APPLY (CROSS APPLY would drop the empty groups)."}.get(
        eng, "LATERAL needs MySQL 8.0.14+ (PostgreSQL has it too). LEFT JOIN LATERAL ... ON TRUE keeps the groups with no rows, "
             "with NULLs; a plain JOIN LATERAL would drop them.")
    return {
        "title": _t(f"Top {n} per group, empty groups kept", f"Har group ke top {n}, khaali group bhi",
                    f"हर group के top {n}, खाली group भी"),
        "points": _t(
            [f"For each {p} row the sub-query runs with that row's {pk}: sort its {c} rows by {val} and keep {n}.", note,
             f"Ties at the cut-off are broken by {cid}. To keep everyone tied for the last place, use RANK() <= {n} instead."],
            [f"Har {p} row ke liye sub-query usi {pk} ke saath chalti hai: uski {c} rows ko {val} se sort karke {n} rakhti hai.",
             "MariaDB mein LATERAL nahi hai (lab mein syntax error), isliye wahan ROW_NUMBER() se wahi result."
             if eng == "mariadb" else "LEFT JOIN LATERAL ... ON TRUE khaali groups ko NULL ke saath rakhta hai.",
             f"Aakhri jagah pe barabari {cid} se tootti hai. Sab barabar wale chahiye to RANK() <= {n} lo."],
            [f"हर {p} row के लिए sub-query उसी {pk} के साथ चलती है: उसकी {c} rows को {val} से sort करके {n} रखती है।",
             "MariaDB में LATERAL नहीं है (lab में syntax error), इसलिए वहाँ ROW_NUMBER() से वही नतीजा।"
             if eng == "mariadb" else "LEFT JOIN LATERAL ... ON TRUE खाली groups को NULL के साथ रखता है।",
             f"आखिरी जगह पर बराबरी {cid} से टूटती है। सब बराबर वाले चाहिए तो RANK() <= {n} लीजिए।"]),
        "sql": sql,
        "mistake": _t(f"Putting the rank filter (rn <= {n}) in WHERE after a LEFT JOIN: it removes the empty groups again. "
                      "Keep it in the ON clause, as above.",
                      f"LEFT JOIN ke baad rank filter (rn <= {n}) WHERE mein rakhna: khaali groups phir gayab. Upar ki tarah ON mein rakho.",
                      f"LEFT JOIN के बाद rank filter (rn <= {n}) WHERE में रखना: खाली groups फिर गायब। ऊपर की तरह ON में रखिए।"),
    }


def _topn_one(text, t, cols, eng):
    grp = next((c for c in cols if re.search(r"(cat|dept|group|region|store|team|class)\w*", c, re.I)), None) or \
        key_col(cols) or cols[0]
    val = pick(cols, "num", avoid=(grp,)) or next((c for c in cols if re.search(r"rating|score|price|salary|amount|sales|qty", c,
                                                                              re.I)), cols[-1])
    name = next((c for c in cols if c not in (grp, val)), cols[1])
    n = _num(r"top\s*(\d+)|first\s+(\d+)|best\s+(\d+)", text, 3)
    desc = "ASC" if re.search(r"lowest|cheapest|smallest|least", text or "", re.I) else "DESC"
    sel = ", ".join(cols)
    sql = (f"-- top {n} {val} in each {grp}; everyone tied at the cut-off stays in\n"
           f"SELECT {sel}\nFROM (\n  SELECT {sel},\n         RANK() OVER (PARTITION BY {grp} ORDER BY {val} {desc}) AS rk\n"
           f"  FROM {t}\n) AS r\nWHERE rk <= {n}\nORDER BY {grp}, {val} {desc}, {name};")  # nosec B608 - SQL text shown to the person, never run by the app
    if eng == "postgresql":
        sql += (f"\n\n-- LATERAL, ties kept with FETCH FIRST ... WITH TIES (PostgreSQL 13+); fast with the index below\n"
                f"SELECT t.*\nFROM (SELECT DISTINCT {grp} FROM {t}) AS g\nCROSS JOIN LATERAL (\n  SELECT {sel}\n  FROM {t} AS x\n"  # nosec B608 - SQL text shown to the person, never run by the app
                f"  WHERE x.{grp} = g.{grp}\n  ORDER BY x.{val} {desc}\n  FETCH FIRST {n} ROWS WITH TIES\n) AS t\n"
                f"ORDER BY t.{grp}, t.{val} {desc}, t.{name};\n\nCREATE INDEX {t}_{grp}_{val} ON {t} ({grp}, {val} {desc});")
    elif eng == "sqlserver":
        sql += (f"\n\n-- APPLY, ties kept with TOP ... WITH TIES; fast with the index below\n"
                f"SELECT t.*\nFROM (SELECT DISTINCT {grp} FROM {t}) AS g\nCROSS APPLY (\n  SELECT TOP ({n}) WITH TIES {sel}\n"  # nosec B608 - SQL text shown to the person, never run by the app
                f"  FROM {t} AS x\n  WHERE x.{grp} = g.{grp}\n  ORDER BY x.{val} {desc}\n) AS t\n"
                f"ORDER BY t.{grp}, t.{val} {desc}, t.{name};\n\nCREATE INDEX ix_{t}_{grp}_{val} ON {t} ({grp}, {val} {desc});")
    tie = {"postgresql": "FETCH FIRST ... WITH TIES", "sqlserver": "TOP ... WITH TIES"}.get(eng)
    en = [f"RANK() gives rows with the same {val} the same number, so everyone tied at place {n} stays in. In the lab, a "
          f"{grp} with {val}s 5, 4, 4, 3 returned three rows for top 2. ROW_NUMBER() returned two and dropped one of the "
          f"tied rows by chance. DENSE_RANK() returned the same three here, but it counts distinct {val}s: with 5, 5, 4 it "
          f"returned all three rows where RANK() returned the two 5s. Pick by which you mean.",
          (f"LATERAL (here with {tie}) is better when there are many rows per {grp} and few {grp}s: with the index on "
           f"({grp}, {val} {desc}) it reads only the top rows of each {grp} instead of ranking the whole table. It "
           f"returned the same rows as RANK() in the lab." if tie else
           f"MySQL has no WITH TIES, so LATERAL with LIMIT cuts ties, and MariaDB has no LATERAL; RANK() is the right tool "
           f"here. LATERAL pays off when there is a separate table of {grp}s and many rows per {grp}.")]
    hl = [f"RANK() same {val} wali rows ko same number deta hai, to {n}-ve number pe barabar sab rows bachti hain. Lab mein "
          f"{val} 5, 4, 4, 3 wale {grp} ke top 2 mein teen rows aayin. ROW_NUMBER() ne do di aur barabar wali ek row "
          f"kismat se chhod di. DENSE_RANK() ne yahan wahi teen di, par woh alag {val}s ginta hai: 5, 5, 4 par usne teenon rows "
          f"di jabki RANK() ne sirf do 5 wali. Jo matlab ho wahi chuniye.",
          (f"LATERAL ({tie} ke saath) tab behtar hai jab har {grp} mein bahut rows hon: ({grp}, {val} {desc}) index se woh "
           f"har {grp} ki sirf upar ki rows padhta hai, poori table rank nahi karta. Lab mein RANK() jaisi hi rows aayin."
           if tie else f"MySQL mein WITH TIES nahi hai, to LATERAL + LIMIT barabari kaat deta hai, aur MariaDB mein LATERAL hi nahi; isliye yahan RANK() sahi hai.")]
    hi = [f"RANK() एक जैसी {val} वाली rows को एक ही नंबर देता है, तो {n}वें नंबर पर बराबर सब rows बचती हैं। Lab में {val} "
          f"5, 4, 4, 3 वाले {grp} के top 2 में तीन rows आईं। ROW_NUMBER() ने दो दीं और बराबर वाली एक row संयोग से छोड़ दी; "
          f"DENSE_RANK() ने यहाँ वही तीन दीं, पर वह अलग {val}s गिनता है: 5, 5, 4 पर उसने तीनों rows दीं जबकि RANK() ने सिर्फ "
          f"दो 5 वाली। जो मतलब हो वही चुनिए।",
          (f"LATERAL ({tie} के साथ) तब बेहतर है जब हर {grp} में बहुत rows हों: ({grp}, {val} {desc}) index से वह हर {grp} की "
           f"सिर्फ ऊपर की rows पढ़ता है, पूरी table rank नहीं करता। Lab में RANK() जैसी ही rows आईं।"
           if tie else f"MySQL में WITH TIES नहीं है, तो LATERAL + LIMIT बराबरी काट देता है, और MariaDB में LATERAL ही नहीं; इसलिए यहाँ RANK() सही है।")]
    return {
        "title": _t(f"Top {n} per {grp}, ties kept", f"Har {grp} ke top {n}, barabari ke saath",
                    f"हर {grp} के top {n}, बराबरी के साथ"),
        "points": {"en": en, "hinglish": hl, "hindi": hi}, "sql": sql,
        "mistake": _t(f"ROW_NUMBER() <= {n}: it cuts a tie at random, so the same query can show a different product next time.",
                      f"ROW_NUMBER() <= {n}: barabari ko bina niyam ke kaatta hai, to agli baar alag row aa sakti hai.",
                      f"ROW_NUMBER() <= {n}: बराबरी को बिना नियम के काटता है, तो अगली बार अलग row आ सकती है।"),
    }


# ---------------------------------------------------------------- matching and the reply
def match(text: str) -> dict | None:
    """{'topic': <id or None>, 'engine': ...} for an expert question; None when it isn't one."""
    if not is_expert(text):
        return None
    t = _flat(text)
    best, score = None, 0
    for tp in TOPICS:
        hits = [bool(rx.search(t)) for rx in tp["cues"]]
        s = sum(hits)
        if tp["avoid"] is not None and tp["avoid"].search(t):
            continue
        if any(not hits[i] for i in tp["must"]):
            continue
        if s >= tp["need"] and s / len(tp["cues"]) > score:
            best, score = tp, s / len(tp["cues"])
    return {"topic": best["id"] if best else None, "engine": engine(text)}


def _lang(text: str) -> str:
    from app.products.dbaba.dbknow import concepts

    return concepts._lang(text)


NOT_YET = _t(
    "That's an advanced question I haven't been taught yet, so I won't guess at it. I've kept it so DBaba learns this "
    "topic, with every answer checked on real databases.",
    "Ye advanced sawaal abhi mujhe sikhaaya nahi gaya, isliye andaza nahi lagaunga. Maine ise rakh liya hai taaki DBaba ye "
    "topic seekhe, aur har jawab asli databases pe check ho.",
    "यह advanced सवाल अभी मुझे सिखाया नहीं गया, इसलिए अंदाज़ा नहीं लगाऊँगा। मैंने इसे रख लिया है ताकि DBaba यह topic "
    "सीखे, और हर जवाब असली databases पर जाँचा जाए।")
ONLY_ON = _t("This is a {this} feature, so here is the {this} way. The {other} version isn't taught yet, so I won't guess "
              "at it.",
              "Ye {this} ka feature hai, isliye {this} ka tareeka de raha hoon. {other} wala version abhi sikhaaya nahi gaya, "
              "isliye andaza nahi lagaunga.",
              "यह {this} का feature है, इसलिए {this} का तरीका दे रहा हूँ। {other} वाला version अभी सिखाया नहीं गया, इसलिए "
              "अंदाज़ा नहीं लगाऊँगा।")
CHECKED = _t("Checked on {}.", "{} pe chalaa kar check kiya.", "{} पर चलाकर जाँचा।")
DEFAULT_ENGINE = {"rr_snapshot_reads": "mysql", "deadlock_order": "mysql", "upsert_autoinc_gaps": "mysql"}


def reply(m: dict, text: str) -> tuple[str, str]:
    """(the reply, the conversation title)."""
    lang = _lang(text)
    if not m.get("topic"):
        return NOT_YET[lang], "SQL: advanced question"
    tp = next(x for x in TOPICS if x["id"] == m["topic"])
    eng = m.get("engine") or DEFAULT_ENGINE.get(tp["id"], "mysql")
    other = None
    if tp["only"] and eng not in tp["only"]:   # a feature of one database: its answer, and honest words about the other
        other, eng = eng, tp["only"][0]
    tabs, idx = tables(text)
    out = tp["build"](text, tabs, idx, eng)
    lines = [out["title"][lang], ""]
    if other:
        lines += [ONLY_ON[lang].format(this=LABEL[eng], other=LABEL[other]), ""]
    lines += [f"- {p}" for p in out["points"][lang]]
    if out["sql"]:
        lines += ["", f"{LABEL[eng]}:", out["sql"]]
    lines += ["", {"en": "Common mistake", "hinglish": "Aam galti", "hindi": "आम गलती"}[lang] + ": " + out["mistake"][lang]]
    lines += ["", CHECKED[lang].format(", ".join(LABEL[e] for e in LAB_PROVEN.get(tp["id"], [eng])))]
    return "\n".join(lines), "SQL: " + out["title"]["en"]


# which engines tests/practice/expert/test_expert_lab.py runs each topic's SQL on (and checks rows, errors and plans)
_ALL4 = ["mysql", "mariadb", "postgresql", "sqlserver"]
LAB_PROVEN = {
    "sessions_from_gaps": _ALL4,
    "deadlock_order": _ALL4,
    "sargable_index": _ALL4,
    "json_array_rows": _ALL4,
    "hierarchy_cycles": _ALL4,
    "skip_locked_queue": _ALL4,
    "rr_snapshot_reads": _ALL4,
    "rolling_distinct": _ALL4,
    "upsert_autoinc_gaps": _ALL4,
    "top_n_per_group": _ALL4,
}

from app.products.dbaba import sqlexpert_pg  # noqa: E402,F401 - batch 2: PostgreSQL topics register themselves
from app.products.dbaba import sqlexpert_mariadb  # noqa: E402,F401 - batch 3: MariaDB topics register themselves

LAB_PROVEN["intersect_precedence"] = _ALL4   # tests/practice/expert/test_expert_mariadb.py runs it on all four
from app.products.dbaba import sqlexpert_std  # noqa: E402,F401 - batch 4: standard SQL topics register themselves

for _tid in ("not_in_null", "logical_order", "relational_division", "interval_merge", "range_vs_rows", "scd2_merge",
             "first_last_value", "anti_join", "crosstab_zero", "median_rownumber"):
    LAB_PROVEN[_tid] = _ALL4   # tests/practice/expert/test_expert_std.py runs each on all four
DEFAULT_ENGINE["scd2_merge"] = "sqlserver"   # MERGE ... OUTPUT is the one-statement form

for _tp in TOPICS:
    if _tp["only"]:
        LAB_PROVEN.setdefault(_tp["id"], list(_tp["only"]))   # tests/practice/expert/test_expert_pg.py
        DEFAULT_ENGINE.setdefault(_tp["id"], _tp["only"][0])
