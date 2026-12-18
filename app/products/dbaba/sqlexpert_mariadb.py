"""Batch 3 of the advanced SQL topics: MariaDB features, with the other databases where the same feature exists there.
Each answer is built for the person's own tables and checked by tests/practice/expert/test_expert_mariadb.py on
MariaDB 10.11 (and on MySQL 8.4, PostgreSQL 16 or SQL Server where the topic names them in `only`).

Every SQL string here is text shown to the person; the app never runs it."""

import re

from app.products.dbaba.sqlexpert import IDENT, _paren, _split, _t, key_col, pick, topic

MARIA = ("mariadb",)
NOT_NAME = {"statements", "records", "values", "numbers", "columns", "inserts", "tables", "rows", "sessions", "steps"}


def _first(tabs, default_name, default_cols):
    return next(iter(tabs.items()), (default_name, default_cols))


def _defs(text, table):
    """['user_id INT PRIMARY KEY', ...]: the column definitions written after 'table(' when they carry types."""
    m = re.search(rf"(?<![.\w]){re.escape(table)}\s*\(", text or "")
    if not m:
        return []
    parts = [p.strip() for p in _split(text[m.end():_paren(text, m.end()) - 1])]
    typed = [p for p in parts if len(p.split()) >= 2 and IDENT.match(p.split()[0])]
    return typed if len(typed) == len(parts) else []


def _stamp(text, default):
    m = re.search(r"['\"](\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}(?::\d{2})?)?)['\"]", text or "")
    return m.group(1) if m else default


def _word_after(text, rx, default):
    m = re.search(rx, text or "", re.I)
    return m.group(1) if m else default


# ---------------------------------------------------------------- 21. system-versioned table, state at a moment
@topic("system_versioning_asof", [r"system.versioned|with system versioning|for system_time|temporal table",
                                  r"as of|point.in.time|as (it|they) (existed|were|stood)|history|audit|state"], 1,
       must=(0,), only=MARIA)
def _versioning(text, tabs, idx, eng):
    named = re.search(r"\b(?:on|of|in|for)\s+(?:the|our|my)\s+([a-z_]\w*)\s+table\b", text or "", re.I)
    if not tabs and named:   # their table already exists: switch versioning on, don't create it again
        return _versioning_on(text, named.group(1))
    t, cols = _first(tabs, "account_limits", ["user_id", "daily_limit"])
    defs = _defs(text, t) or [f"{cols[0]} INT PRIMARY KEY"] + [f"{c} DECIMAL(10,2)" for c in cols[1:]]
    pk = cols[0]
    at = _stamp(text, "2026-01-15 09:00:00")
    if len(at) == 10:
        at += " 00:00:00"
    show = ", ".join(cols)
    sql = (f"CREATE TABLE {t} (\n  " + ",\n  ".join(defs) + "\n) WITH SYSTEM VERSIONING;\n\n"
           f"-- every row exactly as it stood at that moment:\n"
           f"SELECT {show}\nFROM {t} FOR SYSTEM_TIME AS OF TIMESTAMP '{at}'\nORDER BY {pk};\n\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"-- the full history of one row, oldest first:\n"
           f"SELECT {show}, ROW_START, ROW_END\nFROM {t} FOR SYSTEM_TIME ALL\nWHERE {pk} = 1\nORDER BY ROW_START;")
    return {
        "title": _t("A system-versioned table and its state at a past moment",
                    "System-versioned table aur kisi purane pal ki state",
                    "System-versioned table और किसी पुराने पल की state"),
        "points": _t(
            ["MariaDB keeps the old version of a row by itself on every UPDATE and DELETE. In the lab, after one limit was "
             "changed, one row deleted and one added, AS OF the earlier moment returned the old limit and the deleted row, "
             "and left out the new one.",
             "ROW_START and ROW_END are hidden columns: SELECT * doesn't show them, so existing queries keep working. "
             f"FOR SYSTEM_TIME ALL lists every version of a {pk}.",
             f"The time in AS OF is read in the session's time zone and compared with when each change was made. The "
             f"history only grows, and TRUNCATE TABLE is refused on such a table (error 4137 in the lab)."],
            ["MariaDB har UPDATE aur DELETE par row ka purana version khud rakhta hai. Lab mein ek limit badli, ek row delete "
             "hui aur ek nayi aayi; pehle ke pal ka AS OF purani limit aur deleted row laaya, nayi row nahi.",
             f"ROW_START aur ROW_END hidden columns hain: SELECT * mein nahi dikhte, to purani queries chalti rehti hain. "
             f"FOR SYSTEM_TIME ALL ek {pk} ke saare versions dikhata hai.",
             "AS OF ka time session ke time zone mein padha jaata hai. History badhti hi rehti hai, aur aisi table par "
             "TRUNCATE TABLE mana hai (lab mein error 4137)."],
            ["MariaDB हर UPDATE और DELETE पर row का पुराना version खुद रखता है। Lab में एक limit बदली, एक row delete हुई "
             "और एक नई आई; पहले के पल का AS OF पुरानी limit और deleted row लाया, नई row नहीं।",
             f"ROW_START और ROW_END hidden columns हैं: SELECT * में नहीं दिखते, तो पुरानी queries चलती रहती हैं। "
             f"FOR SYSTEM_TIME ALL एक {pk} के सारे versions दिखाता है।",
             "AS OF का time session के time zone में पढ़ा जाता है। History बढ़ती ही रहती है, और ऐसी table पर "
             "TRUNCATE TABLE मना है (lab में error 4137)।"]),
        "sql": sql,
        "mistake": _t("Expecting history from before the table was versioned: it starts the moment WITH SYSTEM VERSIONING "
                      "is on, so an AS OF earlier than that finds no rows.",
                      "Versioning se pehle ki history ki ummeed: history WITH SYSTEM VERSIONING lagne ke pal se shuru hoti "
                      "hai, usse pehle ka AS OF koi row nahi deta.",
                      "Versioning से पहले की history की उम्मीद: history WITH SYSTEM VERSIONING लगने के पल से शुरू होती है, "
                      "उससे पहले का AS OF कोई row नहीं देता।"),
    }


_MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def _spoken_stamp(text, default):
    """'1 March 2025 at 10 AM' -> '2025-03-01 10:00:00'; a quoted '2025-03-01 10:00' also works."""
    q = _stamp(text, None)
    if q:
        return q + (" 00:00:00" if len(q) == 10 else ":00" if len(q) == 16 else "")
    m = re.search(r"\b(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w*\s+(\d{4})"
                  r"(?:\s+(?:at\s+)?(\d{1,2})(?::(\d\d))?\s*(am|pm)?)?", text or "", re.I)
    if not m:
        return default
    h = int(m.group(4) or 0)
    if (m.group(6) or "").lower() == "pm" and h < 12:
        h += 12
    if (m.group(6) or "").lower() == "am" and h == 12:
        h = 0
    return f"{m.group(3)}-{_MONTHS[m.group(2).lower()[:3]]:02d}-{int(m.group(1)):02d} {h:02d}:{m.group(5) or '00'}:00"


def _versioning_on(text, t):
    at = _spoken_stamp(text, "2026-01-15 09:00:00")
    who = re.search(r"\b(?:an?|each|one)\s+(employee|user|customer|member|student|account|product|client)\b", text or "", re.I)
    key = f"{who.group(1).lower()[:3] if who and who.group(1).lower() == 'employee' else (who.group(1).lower() if who else 'row')}_id"
    sql = (f"ALTER TABLE {t} ADD SYSTEM VERSIONING;   -- history starts from this moment\n\n"
           f"-- one {who.group(1).lower() if who else 'row'} as it stood at that moment ({key}: your key column):\n"
           f"SELECT *\nFROM {t} FOR SYSTEM_TIME AS OF TIMESTAMP '{at}'\nWHERE {key} = 42;\n\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"-- every version of it, oldest first:\n"
           f"SELECT *, ROW_START, ROW_END\nFROM {t} FOR SYSTEM_TIME ALL\nWHERE {key} = 42\nORDER BY ROW_START;")  # nosec B608 - SQL text shown to the person, never run by the app
    return {
        "title": _t(f"Full history on {t}, and its state at a past moment", f"{t} ki poori history, aur kisi purane pal ki state",
                    f"{t} की पूरी history, और किसी पुराने पल की state"),
        "points": _t(
            [f"ALTER TABLE ... ADD SYSTEM VERSIONING switches it on for your existing {t}: from then on MariaDB keeps the "
             f"old version of a row on every UPDATE and DELETE. In the lab (10.11 and 11.8) a changed and a deleted row both "
             f"came back with their old values from AS OF an earlier moment, and a row added later did not.",
             "History starts at the ALTER: an AS OF before it returned no rows in the lab. ROW_START and ROW_END are hidden, "
             "so SELECT * and your existing queries are unchanged.",
             "The time in AS OF is read in the session's time zone. The history only grows, and TRUNCATE TABLE is refused "
             "on a versioned table (error 4137 in the lab)."],
            [f"ALTER TABLE ... ADD SYSTEM VERSIONING aapki maujooda {t} par versioning chalu karta hai: uske baad MariaDB har "
             f"UPDATE aur DELETE par row ka purana version rakhta hai. Lab mein (10.11 aur 11.8) badli aur delete hui row "
             f"dono pehle ke pal ke AS OF mein purani values ke saath aayin, baad mein jodi row nahi.",
             "History ALTER ke pal se shuru hoti hai: usse pehle ka AS OF lab mein koi row nahi laaya. ROW_START aur ROW_END "
             "hidden hain, to SELECT * aur purani queries waisi hi chalti hain.",
             "AS OF ka time session ke time zone mein padha jaata hai. History badhti hi hai, aur versioned table par "
             "TRUNCATE TABLE mana hai (lab mein error 4137)."],
            [f"ALTER TABLE ... ADD SYSTEM VERSIONING आपकी मौजूदा {t} पर versioning चालू करता है: उसके बाद MariaDB हर UPDATE "
             f"और DELETE पर row का पुराना version रखता है। Lab में (10.11 और 11.8) बदली और delete हुई row दोनों पहले के पल के "
             f"AS OF में पुरानी values के साथ आईं, बाद में जोड़ी row नहीं।",
             "History ALTER के पल से शुरू होती है: उससे पहले का AS OF lab में कोई row नहीं लाया। ROW_START और ROW_END "
             "hidden हैं, तो SELECT * और पुरानी queries वैसी ही चलती हैं।",
             "AS OF का time session के time zone में पढ़ा जाता है। History बढ़ती ही है, और versioned table पर TRUNCATE "
             "TABLE मना है (lab में error 4137)।"]),
        "sql": sql,
        "mistake": _t("Asking AS OF for a moment before versioning was switched on: there is no history from then, so no rows.",
                      "Versioning chalu hone se pehle ke pal ka AS OF poochhna: tab ki history hai hi nahi, koi row nahi aati.",
                      "Versioning चालू होने से पहले के पल का AS OF पूछना: तब की history है ही नहीं, कोई row नहीं आती।"),
    }


# ---------------------------------------------------------------- 22. CONNECT BY breadcrumbs (as a recursive CTE)
@topic("connect_by_breadcrumb", [r"connect\s+by|sys_connect_by_path|connect_by_isleaf",
                                 r"parent|categor|tree|hierarch|breadcrumb|path"], 2, must=(0,), only=MARIA)
def _connect_by(text, tabs, idx, eng):
    prior = re.search(r"prior\s+(\w+)\s*=\s*(\w+)", text or "", re.I)
    t, cols = next(((n, c) for n, c in tabs.items() if pick(c, "parent") or (prior and prior.group(2) in c)),
                   next(iter(tabs.items()), ("categories", ["cat_id", "parent_id", "cat_name"])))
    if prior and prior.group(1) in cols and prior.group(2) in cols:
        me, par = prior.groups()
    else:
        par = pick(cols, "parent") or "parent_id"
        me = key_col(cols, avoid=(par,)) or cols[0]
    name = next((c for c in cols if c not in (me, par) and re.search(r"name|title|label", c, re.I)),
                next((c for c in cols if c not in (me, par)), me))
    sep = _word_after(text, r"(?:e\.g\.?,?|like|such as|as)\s*\(?\w+\s*([>/|»\\-])\s*\w+", ">")
    sql = (f"WITH RECURSIVE tree AS (\n"
           f"  SELECT {me}, {name},\n"
           f"         CAST({name} AS CHAR(1000)) AS breadcrumb,\n"
           f"         CAST(CONCAT(',', {me}, ',') AS CHAR(1000)) AS seen,\n"
           f"         1 AS lvl\n"
           f"  FROM {t}\n"
           f"  WHERE {par} IS NULL                                   -- START WITH {par} IS NULL\n"
           f"  UNION ALL\n"
           f"  SELECT c.{me}, c.{name},\n"
           f"         CONCAT(p.breadcrumb, ' {sep} ', c.{name}),\n"
           f"         CONCAT(p.seen, c.{me}, ','),\n"
           f"         p.lvl + 1\n"
           f"  FROM tree AS p\n"
           f"  JOIN {t} AS c ON c.{par} = p.{me}                -- CONNECT BY PRIOR {me} = {par}\n"
           f"  WHERE LOCATE(CONCAT(',', c.{me}, ','), p.seen) = 0  -- NOCYCLE: never step onto an id already on the path\n"
           f")\n"
           f"SELECT {me}, lvl, breadcrumb,\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"       CASE WHEN EXISTS (SELECT 1 FROM {t} AS k WHERE k.{par} = tree.{me})\n"
           f"            THEN 0 ELSE 1 END AS is_leaf             -- CONNECT_BY_ISLEAF\n"
           f"FROM tree\nORDER BY breadcrumb;")
    return {
        "title": _t("Breadcrumb paths and leaf flags (what CONNECT BY does)",
                    "Breadcrumb path aur leaf flag (jo CONNECT BY karta hai)",
                    "Breadcrumb path और leaf flag (जो CONNECT BY करता है)"),
        "points": _t(
            ["MariaDB 10.11, the version I checked, doesn't run START WITH ... CONNECT BY: in the lab it failed with error "
             "1064, also with sql_mode=ORACLE. The recursive query below gives the same result and runs there.",
             f"breadcrumb plays SYS_CONNECT_BY_PATH, is_leaf plays CONNECT_BY_ISLEAF (1 when nothing has this {me} as "
             f"its {par}), and the seen list plays NOCYCLE. Rows caught in a loop have no top row above them, so a walk "
             "from the top never lists them (lab); when you start from any other row, the seen list ended the loop after "
             "one round in the lab.",
             "ORDER BY breadcrumb lists each parent followed by its children, A to Z, like ORDER SIBLINGS BY on the name."],
            ["MariaDB 10.11 (jo version maine check kiya) START WITH ... CONNECT BY nahi chalata: lab mein error 1064 aaya, "
             "sql_mode=ORACLE ke saath bhi. Neeche ki recursive query wahi result deti hai aur wahan chalti hai.",
             f"breadcrumb SYS_CONNECT_BY_PATH ka kaam karta hai, is_leaf CONNECT_BY_ISLEAF ka (1 jab kisi ka {par} yeh "
             f"{me} na ho), aur seen list NOCYCLE ka. Loop mein phansi rows ke upar koi top row nahi hoti, to top se walk "
             "unhe dikhata hi nahi (lab); kisi aur row se shuru karein to lab mein seen list ne loop ek round mein rok diya.",
             "ORDER BY breadcrumb har parent ke baad uske children A se Z dikhata hai, ORDER SIBLINGS BY jaisa."],
            ["MariaDB 10.11 (जो version मैंने check किया) START WITH ... CONNECT BY नहीं चलाता: lab में error 1064 आया, "
             "sql_mode=ORACLE के साथ भी। नीचे की recursive query वही result देती है और वहाँ चलती है।",
             f"breadcrumb SYS_CONNECT_BY_PATH का काम करता है, is_leaf CONNECT_BY_ISLEAF का (1 जब किसी का {par} यह {me} "
             "न हो), और seen list NOCYCLE का। Loop में फँसी rows के ऊपर कोई top row नहीं होती, तो top से walk उन्हें "
             "दिखाता ही नहीं (lab); किसी और row से शुरू करें तो lab में seen list ने loop एक round में रोक दिया।",
             "ORDER BY breadcrumb हर parent के बाद उसके children A से Z दिखाता है, ORDER SIBLINGS BY जैसा।"]),
        "sql": sql,
        "mistake": _t("Leaving out the seen check and starting inside a loop: in the lab the walk went round and round, "
                      "listing the same rows again, until the breadcrumb outgrew its column and the query failed with "
                      "error 1406 (Data too long).",
                      "Seen check chhod kar loop ke andar se shuru karna: lab mein walk wahi rows baar baar dikhata ghoomta "
                      "raha, jab tak breadcrumb apne column se lamba na ho gaya aur query error 1406 (Data too long) se fail "
                      "hui.",
                      "Seen check छोड़कर loop के अंदर से शुरू करना: lab में walk वही rows बार बार दिखाता घूमता रहा, जब तक "
                      "breadcrumb अपने column से लंबा न हो गया और query error 1406 (Data too long) से fail हुई।"),
    }


# ---------------------------------------------------------------- 23. DELETE ... RETURNING
@topic("delete_returning", [r"\breturning\b|hand(s|ing)? back|give back|get back|(removed|deleted|purged) rows?|"
                           r"every (removed|deleted)|returns? the (deleted|removed|affected)", r"\bdelete\b|purge|remove", r"expired?|tokens?|old|stale|session|in one|single"],
       2, must=(0, 1), avoid=r"archive|move .* to|insert into .{0,60}select|on conflict|upsert|xmax",
       only=("mariadb", "postgresql"))
def _delete_returning(text, tabs, idx, eng):
    t, cols = _first(tabs, "auth_tokens", ["token_id", "user_id", "expires_at"])
    when = pick(cols, "time") or "expires_at"
    back = [c for c in cols if c != when]
    tail = re.split(r"return|hand back|give back|get back|send back", text or "", flags=re.I)[-1]
    want = sorted((c for c in back if re.search(rf"\b{re.escape(c)}\b", tail)), key=lambda c: tail.find(c)) or back
    order = list(dict.fromkeys(want)) or ["*"]   # no other column named: hand back the whole rows
    pk = key_col(cols, avoid=(when,)) or when
    now = "NOW()" if eng == "mariadb" else "now()"
    sql = f"DELETE FROM {t}\nWHERE {when} < {now}\nRETURNING {', '.join(order)};"  # nosec B608 - SQL text shown to the person, never run by the app
    if eng == "mariadb":
        sql += (f"\n\n-- a big purge, 1000 rows a time (run it again until it returns no rows):\n"  # nosec B608 - SQL text shown to the person, never run by the app
                f"DELETE FROM {t}\nWHERE {when} < NOW()\nORDER BY {pk}\nLIMIT 1000\nRETURNING {', '.join(order)};")
        extra = _t(f"MariaDB 10.11 takes RETURNING on INSERT and DELETE, not on UPDATE: UPDATE ... RETURNING failed "
                   "with 1064 in the lab. MySQL has neither.",
                   "MariaDB 10.11 RETURNING ko INSERT aur DELETE par leta hai, UPDATE par nahi: lab mein UPDATE ... "
                   "RETURNING 1064 se fail hua. MySQL mein dono nahi hain.",
                   "MariaDB 10.11 RETURNING को INSERT और DELETE पर लेता है, UPDATE पर नहीं: lab में UPDATE ... RETURNING "
                   "1064 से fail हुआ। MySQL में दोनों नहीं हैं।")
    else:
        sql += (f"\n\n-- a big purge, 1000 rows a time (DELETE takes no LIMIT here):\n"
                f"DELETE FROM {t}\nWHERE {pk} IN (SELECT {pk} FROM {t} WHERE {when} < now() LIMIT 1000)\n"  # nosec B608 - SQL text shown to the person, never run by the app
                f"RETURNING {', '.join(order)};")
        extra = _t("PostgreSQL takes RETURNING on INSERT, UPDATE and DELETE alike.",
                   "PostgreSQL RETURNING ko INSERT, UPDATE aur DELETE teeno par leta hai.",
                   "PostgreSQL RETURNING को INSERT, UPDATE और DELETE तीनों पर लेता है।")
    return {
        "title": _t("Delete and get the deleted rows back in one statement",
                    "Ek hi statement mein delete aur deleted rows wapas",
                    "एक ही statement में delete और deleted rows वापस"),
        "points": _t(
            [f"RETURNING sends back the rows the DELETE removed, like a SELECT result. In the lab it returned exactly the "
             f"expired rows and left the rest.",
             extra["en"],
             f"The batch version keeps each delete short, so other sessions aren't held up by one huge delete. An index on "
             f"{when} lets each batch find its rows without reading the whole table."],
            [f"RETURNING wahi rows wapas bhejta hai jo DELETE ne hatayi, SELECT ke result jaisa. Lab mein usne theek expired "
             f"rows lautayi aur baaki chhod di.",
             extra["hinglish"],
             f"Batch wala tareeka har delete ko chhota rakhta hai, taaki dusre sessions ek bade delete par na rukein. {when} "
             f"par index se har batch poori table padhe bina rows dhoondh leta hai."],
            [f"RETURNING वही rows वापस भेजता है जो DELETE ने हटाईं, SELECT के result जैसा। Lab में उसने ठीक expired rows "
             f"लौटाईं और बाकी छोड़ दीं।",
             extra["hindi"],
             f"Batch वाला तरीका हर delete को छोटा रखता है, ताकि दूसरे sessions एक बड़े delete पर न रुकें। {when} पर index "
             f"से हर batch पूरी table पढ़े बिना rows ढूँढ लेता है।"]),
        "sql": sql,
        "mistake": _t("A SELECT first and the DELETE after it: a row that expires between the two is deleted but never "
                      "reported. RETURNING reports exactly what was removed.",
                      "Pehle SELECT, phir DELETE: dono ke beech expire hui row delete ho jaati hai par report nahi hoti. "
                      "RETURNING theek wahi batata hai jo hataya gaya.",
                      "पहले SELECT, फिर DELETE: दोनों के बीच expire हुई row delete हो जाती है पर report नहीं होती। "
                      "RETURNING ठीक वही बताता है जो हटाया गया।"),
    }


# ---------------------------------------------------------------- 24. SEQUENCE with NEXT and PREVIOUS VALUE
@topic("sequence_prev_value", [r"\bsequence\b", r"next value for|previous value for|nextval|lastval|currval",
                               r"parent|child|audit|two (consecutive )?(statements|inserts)|header|line"], 2, must=(0,),
       only=MARIA)
def _sequence(text, tabs, idx, eng):
    seq = _word_after(text, r"sequence\s+(?:named\s+|called\s+)?[`\"']?([A-Za-z_]\w*)", "order_seq")
    if seq.lower() in ("named", "called", "object", "objects", "that", "which", "starting", "start", "vs", "and", "or", "to",
                       "for", "so", "the", "is", "with", "in", "of", "value", "values", "instead", "not", "but"):
        seq = "order_seq"
    start = _word_after(text, r"(?:start(?:ing|s)?|begin(?:ning|s)?)\s+(?:at|with|from)\s+(\d+)", "1")
    step = _word_after(text, r"(?:increment(?:ing|s)?\s+(?:by\s+)?|(?:goes|going|go) up by\s+|in steps of\s+)(\d+)", "1")
    names = [n for n in re.findall(r"\b(?:into|to|in|table)\s+([A-Za-z_]\w*)", text or "", re.I)
             if n != seq and (n in tabs or "_" in n or (n.endswith("s") and len(n) > 4 and n.lower() not in NOT_NAME))]
    parent = names[0] if names else "orders"
    if seq == "order_seq" and not re.search(r"\bsequence\s+(?:named\s+|called\s+)?[`\"']?order_seq", text or "", re.I):
        seq = re.sub(r"^(xl|tbl|t)_(?=\w)", lambda m: m.group(0), parent).rstrip("s") + "_seq"   # one counter, named for its table
    child = next((n for n in names[1:] if n != parent), parent.rstrip("s") + "_audit")
    own = re.sub(r"^(xl|tbl|t)_", "", parent).rstrip("s") + "_id"
    pcols = tabs.get(parent) or [own]
    ccols = tabs.get(child) or [pcols[0]]
    pid = pcols[0]
    cref = next((c for c in ccols if c == pid), next((c for c in ccols if re.search(r"order|parent|_id$", c)), ccols[0]))
    sql = (f"CREATE SEQUENCE {seq} START WITH {start} INCREMENT BY {step};\n\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"START TRANSACTION;\n"
           f"INSERT INTO {parent} ({pid}) VALUES (NEXT VALUE FOR {seq});\n"
           f"INSERT INTO {child} ({cref}) VALUES (PREVIOUS VALUE FOR {seq});   -- the same number, from this session\n"
           f"COMMIT;")
    return {
        "title": _t("A sequence for a parent row and its child row", "Parent aur child row ke liye sequence",
                    "Parent और child row के लिए sequence"),
        "points": _t(
            [f"NEXT VALUE FOR takes a new number; PREVIOUS VALUE FOR repeats the last number this session took. In the "
             f"lab another session took a number in between, and this session's PREVIOUS VALUE still gave its own one, so "
             f"the child row got the right {pid}.",
             "PREVIOUS VALUE is NULL until the session has taken a NEXT VALUE (lab). Run both inserts on the same "
             "connection; with a connection pool, keep them in one transaction on one connection.",
             "A number is used up even when its insert is rolled back: in the lab the next number skipped it. Gaps are "
             "normal, so don't use a sequence where numbers must have no gaps, like some invoice rules."],
            ["NEXT VALUE FOR naya number leta hai; PREVIOUS VALUE FOR is session ka pichhla number dohrata hai. Lab mein "
             f"beech mein dusre session ne number liya, phir bhi is session ka PREVIOUS VALUE apna hi number laaya, to "
             f"child row ko sahi {pid} mila.",
             "Jab tak session NEXT VALUE na le, PREVIOUS VALUE NULL hota hai (lab). Dono inserts ek hi connection par "
             "chalaiye; connection pool ho to ek transaction mein ek connection par.",
             "Rollback hua insert bhi apna number kha jaata hai: lab mein agla number use chhod gaya. Gaps normal hain, to "
             "jahan numbers mein gap nahi chal sakta (kuch invoice rules) wahan sequence mat lijiye."],
            ["NEXT VALUE FOR नया number लेता है; PREVIOUS VALUE FOR इस session का पिछला number दोहराता है। Lab में बीच में "
             f"दूसरे session ने number लिया, फिर भी इस session का PREVIOUS VALUE अपना ही number लाया, तो child row को सही "
             f"{pid} मिला।",
             "जब तक session NEXT VALUE न ले, PREVIOUS VALUE NULL होता है (lab)। दोनों inserts एक ही connection पर "
             "चलाइए; connection pool हो तो एक transaction में एक connection पर।",
             "Rollback हुआ insert भी अपना number खा जाता है: lab में अगला number उसे छोड़ गया। Gaps सामान्य हैं, तो जहाँ "
             "numbers में gap नहीं चल सकता (कुछ invoice rules) वहाँ sequence मत लीजिए।"]),
        "sql": sql,
        "mistake": _t(f"Calling NEXT VALUE FOR again for the child row: it takes a new number ({int(start) + int(step)} "
                      f"after {start}), so the child points at an order that doesn't exist.",
                      f"Child row ke liye dobara NEXT VALUE FOR: woh naya number leta hai ({start} ke baad "
                      f"{int(start) + int(step)}), to child aise order ko point karta hai jo hai hi nahi.",
                      f"Child row के लिए दोबारा NEXT VALUE FOR: वह नया number लेता है ({start} के बाद "
                      f"{int(start) + int(step)}), तो child ऐसे order को point करता है जो है ही नहीं।"),
    }


# ---------------------------------------------------------------- 25. index a JSON field through a generated column
@topic("json_generated_index", [r"generated|virtual|persistent|stored column|computed column",
                                r"json_value|json_extract|->>|\bjson\b", r"\bindex|seek"], 3, must=(0,),
       only=("mariadb", "mysql"))
def _json_index(text, tabs, idx, eng):
    tn = re.search(r"\btable\s+([a-z_]\w*)\s+has\b|\b([a-z_]\w*)\s+table\s+has\b", text or "", re.I)
    cn = re.search(r"\bJSON column\s+([a-z_]\w*)|\bJSON_VALUE\(\s*([a-z_]\w*)\s*,", text or "", re.I)
    if not tabs and tn:
        tabs = {tn.group(1) or tn.group(2): ["id"] + ([cn.group(1) or cn.group(2)] if cn else [])}
    t, cols = _first(tabs, "products", ["id", "attrs"])
    doc = next((c for c in cols if re.search(r"attrs|doc|data|json|meta|details|props|payload|info", c, re.I)), cols[-1])
    pk = cols[0] if cols[0] != doc else "id"
    m = re.search(r"JSON_VALUE\(\s*\w+\s*,\s*'(\$[^']+)'\)\s*=\s*'([^']*)'", text or "", re.I)
    m2 = re.search(r"JSON_VALUE\(\s*\w+\s*,\s*'(\$[^']+)'\)", text or "", re.I)
    path, val = (m.group(1), m.group(2)) if m else (m2.group(1), "IN") if m2 else \
        ("$." + _word_after(text, r"\{\s*\"(\w+)\"", "brand"), "Sony")
    field = re.sub(r"\W", "_", path.split(".")[-1]) or "field"
    expr = f"JSON_VALUE({doc}, '{path}')"
    sql = (f"ALTER TABLE {t}\n  ADD COLUMN {field} VARCHAR(100) AS ({expr}) VIRTUAL,\n"
           f"  ADD INDEX idx_{t}_{field} ({field});\n\n")
    if eng == "mysql":
        sql += (f"-- the application's query stays as it is, and uses idx_{t}_{field}:\n"
                f"SELECT {pk} FROM {t} WHERE {expr} = '{val}';")  # nosec B608 - SQL text shown to the person, never run by the app
        pts = _t(
            [f"MySQL matches a WHERE expression to a generated column written the same way and uses that column's index. "
             f"In MySQL 8.4 the unchanged query read only the matching rows through idx_{t}_{field} (ref).",
             f"The expression must match exactly: with the column written as {doc}->>'{path}', the JSON_VALUE query was a "
             f"full scan in the lab, and only ->> queries used the index.",
             f"MariaDB 10.11 doesn't make this match: there the query has to name the column, WHERE {field} = '{val}'."],
            [f"MySQL WHERE ke expression ko usi tarah likhe generated column se milata hai aur us column ka index use karta "
             f"hai. MySQL 8.4 mein bina badli query ne sirf matching rows idx_{t}_{field} se padhi (ref).",
             f"Expression bilkul same hona chahiye: column {doc}->>'{path}' se likha tha to lab mein JSON_VALUE query full "
             f"scan thi, sirf ->> wali queries ne index liya.",
             f"MariaDB 10.11 yeh match nahi karta: wahan query mein column ka naam chahiye, WHERE {field} = '{val}'."],
            [f"MySQL WHERE के expression को उसी तरह लिखे generated column से मिलाता है और उस column का index use करता है। "
             f"MySQL 8.4 में बिना बदली query ने सिर्फ़ matching rows idx_{t}_{field} से पढ़ीं (ref)।",
             f"Expression बिल्कुल same होना चाहिए: column {doc}->>'{path}' से लिखा था तो lab में JSON_VALUE query full "
             f"scan थी, सिर्फ़ ->> वाली queries ने index लिया।",
             f"MariaDB 10.11 यह match नहीं करता: वहाँ query में column का नाम चाहिए, WHERE {field} = '{val}'।"])
    else:
        sql += (f"-- MariaDB 10.11 uses the index only when the query names the column:\n"
                f"SELECT {pk} FROM {t} WHERE {field} = '{val}';")  # nosec B608 - SQL text shown to the person, never run by the app
        pts = _t(
            [f"On MariaDB 10.11 the index can't be reached without changing the query: in the lab WHERE {expr} = '{val}' "
             f"still read all 20,000 rows (type ALL) after the column and index were added.",
             f"Naming the column, WHERE {field} = '{val}', read only the matching rows through idx_{t}_{field} (ref) and "
             f"returned the same rows. So the one change in the application is that WHERE.",
             f"VIRTUAL stores nothing extra in the row; the index keeps its own copy of {field}. If the application's "
             f"query truly can't change, MySQL 8.4 is the one of the two that matched the unchanged query in the lab."],
            [f"MariaDB 10.11 par query badle bina index tak nahi pahuncha ja sakta: lab mein column aur index ke baad bhi "
             f"WHERE {expr} = '{val}' ne saari 20,000 rows padhi (type ALL).",
             f"Column ka naam likhne se, WHERE {field} = '{val}', sirf matching rows idx_{t}_{field} se padhi gayi (ref), "
             f"result wahi. To application mein bas yeh WHERE badalna hai.",
             f"VIRTUAL row mein kuch extra nahi rakhta; index {field} ki apni copy rakhta hai. Agar query sach mein nahi "
             f"badal sakti, to lab mein MySQL 8.4 ne bina badli query ko match kiya tha."],
            [f"MariaDB 10.11 पर query बदले बिना index तक नहीं पहुँचा जा सकता: lab में column और index के बाद भी "
             f"WHERE {expr} = '{val}' ने सारी 20,000 rows पढ़ीं (type ALL)।",
             f"Column का नाम लिखने से, WHERE {field} = '{val}', सिर्फ़ matching rows idx_{t}_{field} से पढ़ी गईं (ref), "
             f"result वही। तो application में बस यह WHERE बदलना है।",
             f"VIRTUAL row में कुछ extra नहीं रखता; index {field} की अपनी copy रखता है। अगर query सच में नहीं बदल सकती, "
             f"तो lab में MySQL 8.4 ने बिना बदली query को match किया था।"])
    return {
        "title": _t("Indexing a JSON field through a generated column", "Generated column se JSON field ka index",
                    "Generated column से JSON field का index"),
        "points": pts,
        "sql": sql,
        "mistake": _t("Adding the index and not checking with EXPLAIN. type ALL means every row is still read; ref with the "
                      "index name means it's used.",
                      "Index lagakar EXPLAIN se check na karna. type ALL matlab har row ab bhi padhi ja rahi hai; index ke "
                      "naam ke saath ref matlab use ho raha hai.",
                      "Index लगाकर EXPLAIN से check न करना। type ALL मतलब हर row अब भी पढ़ी जा रही है; index के नाम के साथ "
                      "ref मतलब use हो रहा है।"),
    }


# ---------------------------------------------------------------- 27. P95 and the mean per group
@topic("percentile_window", [r"percentile_cont|percentile_disc|\bp9\d\b|\bmedian\b|percentile",
                             r"over\b|window|partition|per |each|alongside|mean|avg|average"], 2, must=(0,),
       avoid=r"without percentile|row_number|count\s*\(\s*\*\s*\)\s*over",   # batch 4's median_rownumber
       only=("mariadb", "sqlserver", "postgresql"))
def _percentile(text, tabs, idx, eng):
    t, cols = _first(tabs, "api_logs", ["endpoint", "latency_ms"])
    val = pick(cols, "num") or cols[-1]
    grp = next((c for c in cols if c != val), cols[0])
    pm = re.search(r"percentile_cont\(\s*(0?\.\d+|1(?:\.0)?)\s*\)|\bp(\d{2})\b", text or "", re.I)
    frac = (pm.group(1) if pm.group(1) else f"0.{pm.group(2)}") if pm else "0.95"
    tag = "p" + str(int(round(float(frac) * 100)))
    if eng == "postgresql":
        sql = (f"SELECT {grp},\n       percentile_cont({frac}) WITHIN GROUP (ORDER BY {val}) AS {tag}_{val},\n"
               f"       avg({val}) AS mean_{val}\nFROM {t}\nGROUP BY {grp}\nORDER BY {grp};")  # nosec B608 - SQL text shown to the person, never run by the app
        how = _t("In PostgreSQL percentile_cont is a group function, not a window function: with OVER it failed in the "
                 "lab (OVER is not supported for ordered-set aggregate). GROUP BY gives both numbers in one query.",
                 "PostgreSQL mein percentile_cont group function hai, window function nahi: OVER ke saath lab mein fail "
                 "hua. GROUP BY ek hi query mein dono number deta hai.",
                 "PostgreSQL में percentile_cont group function है, window function नहीं: OVER के साथ lab में fail हुआ। "
                 "GROUP BY एक ही query में दोनों number देता है।")
    else:
        avg = f"AVG({val} * 1.0)" if eng == "sqlserver" else f"AVG({val})"
        sql = (f"SELECT DISTINCT {grp},\n"
               f"       PERCENTILE_CONT({frac}) WITHIN GROUP (ORDER BY {val}) OVER (PARTITION BY {grp}) AS {tag}_{val},\n"
               f"       {avg} OVER (PARTITION BY {grp}) AS mean_{val}\nFROM {t}\nORDER BY {grp};")  # nosec B608 - SQL text shown to the person, never run by the app
        if eng == "sqlserver":
            how = _t(f"PERCENTILE_CONT is a window function here, so it repeats on every row and DISTINCT keeps one per "
                     f"{grp}. AVG of an INT column gives an INT in SQL Server (5 and 6 averaged to 5 in the lab), so * 1.0 "
                     "keeps the decimals.",
                     f"Yahan PERCENTILE_CONT window function hai, har row par dohrata hai, aur DISTINCT har {grp} ki ek row "
                     "rakhta hai. SQL Server mein INT column ka AVG INT deta hai (lab mein 5 aur 6 ka average 5), isliye "
                     "* 1.0 decimal bachata hai.",
                     f"यहाँ PERCENTILE_CONT window function है, हर row पर दोहराता है, और DISTINCT हर {grp} की एक row रखता है। "
                     "SQL Server में INT column का AVG INT देता है (lab में 5 और 6 का average 5), इसलिए * 1.0 decimal "
                     "बचाता है।")
        else:
            how = _t(f"In MariaDB 10.11 PERCENTILE_CONT works only as a window function: the GROUP BY form failed with 1064 "
                     f"in the lab. It repeats on every row, so DISTINCT keeps one row per {grp}.",
                     f"MariaDB 10.11 mein PERCENTILE_CONT sirf window function ki tarah chalta hai: GROUP BY wala roop lab "
                     f"mein 1064 se fail hua. Woh har row par dohrata hai, isliye DISTINCT har {grp} ki ek row rakhta hai.",
                     f"MariaDB 10.11 में PERCENTILE_CONT सिर्फ़ window function की तरह चलता है: GROUP BY वाला रूप lab में "
                     f"1064 से fail हुआ। वह हर row पर दोहराता है, इसलिए DISTINCT हर {grp} की एक row रखता है।")
    return {
        "title": _t(f"{tag.upper()} and the mean for each {grp}", f"Har {grp} ka {tag.upper()} aur mean",
                    f"हर {grp} का {tag.upper()} और mean"),
        "points": _t(
            [f"PERCENTILE_CONT interpolates between the two nearest values: in the lab 10, 20, 30, 40 and 100 gave a P95 "
             f"of 88, which is not one of the stored values. PERCENTILE_DISC gives a stored value (100 there).",
             how["en"],
             "With only a handful of rows in a group, P95 is mostly the largest value, so read it next to the row count."],
            [f"PERCENTILE_CONT do sabse paas ki values ke beech ka hisaab lagata hai: lab mein 10, 20, 30, 40 aur 100 ka "
             f"P95 88 aaya, jo stored value nahi hai. PERCENTILE_DISC stored value deta hai (wahan 100).",
             how["hinglish"],
             "Group mein bahut kam rows hon to P95 lagbhag sabse badi value hota hai, isliye use row count ke saath padhiye."],
            [f"PERCENTILE_CONT दो सबसे पास की values के बीच का हिसाब लगाता है: lab में 10, 20, 30, 40 और 100 का P95 88 आया, "
             f"जो stored value नहीं है। PERCENTILE_DISC stored value देता है (वहाँ 100)।",
             how["hindi"],
             "Group में बहुत कम rows हों तो P95 लगभग सबसे बड़ी value होता है, इसलिए उसे row count के साथ पढ़िए।"]),
        "sql": sql,
        "mistake": _t("Taking the 95th row by position with LIMIT/OFFSET or ROW_NUMBER: that is a different number from "
                      "PERCENTILE_CONT and changes with ties and row counts.",
                      "LIMIT/OFFSET ya ROW_NUMBER se 95vi row uthana: woh PERCENTILE_CONT se alag number hai aur ties aur "
                      "row count ke saath badalta hai.",
                      "LIMIT/OFFSET या ROW_NUMBER से 95वीं row उठाना: वह PERCENTILE_CONT से अलग number है और ties और row "
                      "count के साथ बदलता है।"),
    }


# ---------------------------------------------------------------- 28. semi-join: FirstMatch vs Materialization
@topic("semijoin_strategies", [r"semi.?join|firstmatch|first match|materiali[sz]|loosescan|duplicate ?weedout",
                               r"in \(select|in \(\s*select|subquer|\bexists\b|optimizer"], 2, must=(0,), only=MARIA)
def _semijoin(text, tabs, idx, eng):
    qm = re.search(r"from\s+(\w+)(?:\s+(?:as\s+)?\w+)?\s+where\s+(?:\w+\.)?(\w+)\s+in\s*\(\s*select\s+(?:\w+\.)?(\w+)\s+"
                   r"from\s+(\w+)(?:\s+(?:as\s+)?(\w+))?(\s+where\s+[^)]*)?\)", text or "", re.I)
    if qm:
        outer, opk, ref, inner, alias, where = qm.groups()
        cond = re.sub(rf"\b{re.escape(alias)}\." if alias else r"(?!)", "o.", where or "").rstrip()
        cond = re.sub(r"(?i)\s+where\s+", " WHERE ", cond) if cond else ""
    else:
        names = list(tabs.items())
        (outer, ocols), (inner, icols) = (names + [("customers", ["id", "name"]), ("orders", ["id", "customer_id", "amount"])])[:2] \
            if len(names) != 1 else (names[0], ("orders", ["id", "customer_id", "amount"]))
        opk = ocols[0]
        ref = next((c for c in icols if re.search(rf"{re.escape(outer.rstrip('s'))}|cust|user|parent", c, re.I) and c != icols[0]),
                   icols[1] if len(icols) > 1 else icols[0])
        num = pick(icols, "num", avoid=(ref,))
        cond = f" WHERE o.{num} > 500" if num else ""
    q = f"SELECT c.{opk} FROM {outer} AS c WHERE c.{opk} IN (SELECT o.{ref} FROM {inner} AS o{cond})"  # nosec B608 - SQL text shown to the person, never run by the app
    sql = (f"-- which strategy did the optimizer pick?\nEXPLAIN {q};\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"--   Materialization: a MATERIALIZED row for {inner} and a <subquery2> row with distinct_key\n"
           f"--   FirstMatch:      FirstMatch(c) in the Extra column of the {inner} row\n"
           f"--   DuplicateWeedout: Start temporary / End temporary in the Extra column\n\n"
           f"-- compare both on your own data, in this session only:\n"
           f"SET SESSION optimizer_switch = 'materialization=off';   -- the optimizer can't materialize\n"
           f"SET SESSION optimizer_switch = 'firstmatch=off';        -- the optimizer can't use FirstMatch\n"
           f"SET SESSION optimizer_switch = 'default';\n\n"
           f"-- what usually decides it: an index on the inner column\n"
           f"CREATE INDEX idx_{inner}_{ref} ON {inner} ({ref});")
    return {
        "title": _t("IN (SELECT ...) as a semi-join: FirstMatch or Materialization",
                    "IN (SELECT ...) semi-join ke roop mein: FirstMatch ya Materialization",
                    "IN (SELECT ...) semi-join के रूप में: FirstMatch या Materialization"),
        "points": _t(
            [f"Both return each row of {outer} at most once. FirstMatch looks up {inner} for each row of {outer} and stops at the "
             f"first match. Materialization runs the subquery once into a temporary table with a unique key, then looks "
             f"each row of {outer} up in it.",
             f"Materialization wins when the inner column has no index: in the lab (20,000 {outer}, 100,000 {inner}) "
             f"MariaDB 10.11 and 11.8 both picked it and took 0.02 s. With materialization switched off, 10.11 fell back to "
             f"FirstMatch, which compared every row of {outer} with {inner} again and was still running when stopped at 5 s; "
             f"11.8 picked DuplicateWeedout (Start temporary) instead and took 0.04 s.",
             f"FirstMatch wins when few rows of {outer} are checked and {ref} has an index: for 49 rows it read 140 rows in "
             f"the lab against about 100,000 for Materialization, which first reads the whole subquery. Which one the optimizer "
             f"picks by itself changes between releases: one 11.8 release picked FirstMatch there, while 11.8.10 and 10.11 "
             f"picked Materialization until it was switched off, so compare the reads on your own version. With both switched off, "
             f"DuplicateWeedout took over."],
            [f"Dono har {outer} row ko zyada se zyada ek baar laate hain. FirstMatch har {outer} row ke liye {inner} mein "
             f"dhoondhta hai aur pehle match par ruk jaata hai. Materialization subquery ek baar chala kar unique key wali "
             f"temporary table banata hai, phir har {outer} row usmein dhoondhta hai.",
             f"Inner column par index na ho to Materialization jeetta hai: lab mein (20,000 {outer}, 100,000 {inner}) "
             f"MariaDB 10.11 aur 11.8 dono ne yahi chuna, 0.02 s. Materialization band karne par 10.11 FirstMatch par gaya, jo "
             f"har {outer} row ko {inner} se phir milata raha aur 5 s par roka gaya tab bhi chal raha tha; 11.8 ne "
             f"DuplicateWeedout (Start temporary) chuna, 0.04 s.",
             f"Kam {outer} rows check hon aur {ref} par index ho to FirstMatch jeetta hai: lab mein 49 rows ke liye usne 140 "
             f"rows padhi, Materialization ne lagbhag 100,000, kyunki woh pehle poori subquery padhta hai. Optimizer khud kya "
             f"chunta hai ye release ke saath badalta hai: ek 11.8 release ne FirstMatch chuna, 11.8.10 aur 10.11 ne "
             f"Materialization, jab tak use band nahi kiya, isliye apne version par reads compare karo. Dono band karne par "
             f"DuplicateWeedout aa gaya."],
            [f"दोनों हर {outer} row को ज़्यादा से ज़्यादा एक बार लाते हैं। FirstMatch हर {outer} row के लिए {inner} में ढूँढता "
             f"है और पहले match पर रुक जाता है। Materialization subquery एक बार चलाकर unique key वाली temporary table बनाता "
             f"है, फिर हर {outer} row उसमें ढूँढता है।",
             f"Inner column पर index न हो तो Materialization जीतता है: lab में (20,000 {outer}, 100,000 {inner}) "
             f"MariaDB 10.11 और 11.8 दोनों ने यही चुना, 0.02 s। Materialization बंद करने पर 10.11 FirstMatch पर गया, जो हर "
             f"{outer} row को {inner} से फिर मिलाता रहा और 5 s पर रोकने तक चल रहा था; 11.8 ने DuplicateWeedout "
             f"(Start temporary) चुना, 0.04 s।",
             f"कम {outer} rows check हों और {ref} पर index हो तो FirstMatch जीतता है: lab में 49 rows के लिए उसने 140 rows "
             f"पढ़ीं, Materialization ने लगभग 100,000, क्योंकि वह पहले पूरी subquery पढ़ता है। Optimizer ख़ुद क्या चुनता है यह "
             f"release के साथ बदलता है: एक 11.8 release ने FirstMatch चुना, 11.8.10 और 10.11 ने Materialization, जब तक उसे "
             f"बंद नहीं किया, इसलिए अपने version पर reads compare करो। दोनों बंद करने पर DuplicateWeedout आ गया।"]),
        "sql": sql,
        "mistake": _t("Turning a strategy off for the whole server because one query was slow. Compare per session, and "
                      "usually the fix is the index on the inner column.",
                      "Ek query slow thi isliye poore server ke liye strategy band kar dena. Session mein compare kijiye; "
                      "aksar asli fix inner column ka index hota hai.",
                      "एक query slow थी इसलिए पूरे server के लिए strategy बंद कर देना। Session में compare कीजिए; अक्सर "
                      "असली fix inner column का index होता है।"),
    }


# ---------------------------------------------------------------- 29. application-time periods
@topic("period_without_overlaps", [r"without overlaps|for portion of|application.time|period for"], 1, only=MARIA)
def _period(text, tabs, idx, eng):
    t, cols = next(((n, c) for n, c in tabs.items() if n.lower() not in ("app_period", "period")),
                   ("contracts", ["contract_id", "vendor_id", "valid_from", "valid_to"]))
    per = _word_after(text, r"period\s+for\s+([A-Za-z_]\w*)", "app_period")
    pm = re.search(r"period\s+for\s+\w+\s*\(\s*(\w+)\s*,\s*(\w+)\s*\)", text or "", re.I)
    times = [c for c in cols if re.search(r"^(valid_?)?(from|to|start|end|since|until)$|_(from|to|start|end|since|until|date|on)$",
                                          c, re.I)]
    t0, t1 = pm.groups() if pm else (times[:2] if len(times) >= 2 else ("valid_from", "valid_to"))
    key = next((c for c in cols if c not in (t0, t1)), "contract_id")
    other = next((c for c in cols if c not in (t0, t1, key)), None)
    defs = _defs(text, t)
    body = [d for d in defs if not re.match(r"(PERIOD|PRIMARY)\b", d, re.I)] or \
        [f"{key} INT NOT NULL"] + ([f"{other} INT"] if other else []) + [f"{t0} DATE NOT NULL", f"{t1} DATE NOT NULL"]
    sql = (f"CREATE TABLE {t} (\n  " + ",\n  ".join(body) + ",\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"  PERIOD FOR {per} ({t0}, {t1}),\n  PRIMARY KEY ({key}, {per} WITHOUT OVERLAPS)\n);\n\n"
           f"INSERT INTO {t} ({key}{', ' + other if other else ''}, {t0}, {t1})\n"
           f"VALUES (1{', 10' if other else ''}, '2025-01-01', '2026-01-01');\n\n"
           f"-- change April only: the row splits into before, April and after\n"
           f"UPDATE {t} FOR PORTION OF {per} FROM '2025-04-01' TO '2025-05-01'\n"
           f"SET {other or t0 + ' = ' + t0} {'= 99' if other else ''}\nWHERE {key} = 1;").replace("  =", " =")
    have = tabs and not re.search(r"\b(define|create|new table|design)\b", text or "", re.I) and \
        re.search(r"\b(we keep|we have|we store|our|existing|already)\b", text or "", re.I)
    if have:   # the table is theirs already: add the period to it instead of creating it again
        upd = sql[sql.index("-- change"):] if "-- change" in sql else ""
        sql = (f"-- your {t} exists, so add the period and the no-overlap key to it\n"
               f"-- (if {t} already has a primary key, add DROP PRIMARY KEY, first)\n"
               f"ALTER TABLE {t}\n  ADD PERIOD FOR {per} ({t0}, {t1}),\n  ADD PRIMARY KEY ({key}, {per} WITHOUT OVERLAPS);\n\n"
               + upd)
    return {
        "title": _t("Periods that can't overlap, and changing just a part of one",
                    "Aise periods jo overlap nahi kar sakte, aur ek hissa badalna",
                    "ऐसे periods जो overlap नहीं कर सकते, और एक हिस्सा बदलना"),
        "points": _t(
            [f"WITHOUT OVERLAPS lets one {key} have many rows only when their periods don't overlap. In the lab an "
             f"overlapping insert failed with 1062 (duplicate key), and a period starting on the day the last one ended "
             f"was accepted, because {t1} itself is not part of the period.",
             f"UPDATE ... FOR PORTION OF changes only the given stretch. In the lab one row for all of 2025 became three: "
             f"January to March unchanged, April with the new value, May to December unchanged.",
             f"DELETE ... FOR PORTION OF cuts a hole the same way: in the lab deleting August left two rows, before and "
             f"after."],
            [f"WITHOUT OVERLAPS ek {key} ki kai rows tabhi allow karta hai jab periods overlap na karein. Lab mein overlap "
             f"wala insert 1062 (duplicate key) se fail hua, aur pichhla khatam hone wale din shuru hone wala period accept "
             f"hua, kyunki {t1} khud period mein nahi aata.",
             f"UPDATE ... FOR PORTION OF sirf diya hua hissa badalta hai. Lab mein poore 2025 ki ek row teen ban gayi: "
             f"January se March waisa hi, April nayi value ke saath, May se December waisa hi.",
             "DELETE ... FOR PORTION OF isi tarah beech mein jagah khaali karta hai: lab mein August delete karne par do rows "
             "bachi, pehle aur baad."],
            [f"WITHOUT OVERLAPS एक {key} की कई rows तभी allow करता है जब periods overlap न करें। Lab में overlap वाला insert "
             f"1062 (duplicate key) से fail हुआ, और पिछला खत्म होने वाले दिन शुरू होने वाला period accept हुआ, क्योंकि "
             f"{t1} खुद period में नहीं आता।",
             f"UPDATE ... FOR PORTION OF सिर्फ़ दिया हुआ हिस्सा बदलता है। Lab में पूरे 2025 की एक row तीन बन गई: January से "
             f"March वैसा ही, April नई value के साथ, May से December वैसा ही।",
             "DELETE ... FOR PORTION OF इसी तरह बीच में जगह खाली करता है: lab में August delete करने पर दो rows बचीं, पहले "
             "और बाद।"]),
        "sql": sql,
        "mistake": _t(f"Storing the last day itself in {t1} (2025-12-31) and starting the next period on 2026-01-01: "
                      f"{t1} is excluded, so 2025-12-31 is left uncovered.",
                      f"{t1} mein aakhri din hi rakhna (2025-12-31) aur agla period 2026-01-01 se: {t1} shaamil nahi hota, "
                      f"to 2025-12-31 khaali reh jaata hai.",
                      f"{t1} में आखिरी दिन ही रखना (2025-12-31) और अगला period 2026-01-01 से: {t1} शामिल नहीं होता, तो "
                      f"2025-12-31 खाली रह जाता है।"),
    }


# ---------------------------------------------------------------- 30. INTERSECT and EXCEPT precedence
@topic("intersect_precedence", [r"\bintersect\b|\bexcept\b|\bminus\b", r"union|precedence|order of|priority|which runs first|"
                                r"exist in .* but not|in .* but not in"], 2, must=(0,))
def _setops(text, tabs, idx, eng):
    m = re.search(r"tables?\s+([A-Za-z_]\w*)\s*,\s*([A-Za-z_]\w*)\s*,?\s*(?:and|&)\s+([A-Za-z_]\w*)", text or "", re.I)
    froms = re.findall(r"\bFROM\s+([A-Za-z_]\w*)", text or "", re.I)
    a, b, c = m.groups() if m else (froms[:3] if len(froms) >= 3 else ("A", "B", "C"))
    col = _word_after(text, r"select\s+([A-Za-z_]\w*)\s+from", "id")
    q = lambda tb: f"SELECT {col} FROM {tb}"  # noqa: E731  # nosec B608 - SQL text shown to the person, never run by the app
    sql = (f"-- INTERSECT is done first, so this means {a} UNION ({b} INTERSECT {c}):\n"
           f"{q(a)}\nUNION\n{q(b)}\nINTERSECT\n{q(c)};\n\n"
           f"-- {col}s in {a} that are also in {b}, but not in {c}:\n"
           f"({q(a)}\n INTERSECT\n {q(b)})\nEXCEPT\n{q(c)};")
    return {
        "title": _t("INTERSECT and EXCEPT: which runs first", "INTERSECT aur EXCEPT: pehle kaun chalta hai",
                    "INTERSECT और EXCEPT: पहले कौन चलता है"),
        "points": _t(
            [f"INTERSECT binds tighter than UNION and EXCEPT, the way * binds tighter than +. With {a} = 1,2,3,4, "
             f"{b} = 2,3,5 and {c} = 3,5,6 the first query gave 1,2,3,4,5 on all four databases in the lab, not the 3,5 "
             f"that left to right would give.",
             "UNION and EXCEPT have the same rank and run left to right. The brackets aren't needed in the second query, "
             "but they make the order plain to the next reader; the lab gave 2 with and without them.",
             "All three remove duplicates and treat two NULLs as equal: in the lab a NULL in both "
             f"{b} and {c} was removed by EXCEPT."],
            [f"INTERSECT, UNION aur EXCEPT se pehle judta hai, jaise + se pehle *. {a} = 1,2,3,4, {b} = 2,3,5 aur "
             f"{c} = 3,5,6 ke saath pehli query ne lab mein chaaron databases par 1,2,3,4,5 diya, left to right wala 3,5 nahi.",
             "UNION aur EXCEPT ka darja barabar hai aur left to right chalte hain. Dusri query mein brackets zaroori nahi, par "
             "agle padhne wale ko kram saaf dikhta hai; lab mein dono tarah 2 aaya.",
             f"Teeno duplicates hata dete hain aur do NULL ko barabar maante hain: lab mein {b} aur {c} dono mein NULL tha, "
             "EXCEPT ne use hata diya."],
            [f"INTERSECT, UNION और EXCEPT से पहले जुड़ता है, जैसे + से पहले *। {a} = 1,2,3,4, {b} = 2,3,5 और {c} = 3,5,6 के "
             f"साथ पहली query ने lab में चारों databases पर 1,2,3,4,5 दिया, left to right वाला 3,5 नहीं।",
             "UNION और EXCEPT का दर्जा बराबर है और left to right चलते हैं। दूसरी query में brackets ज़रूरी नहीं, पर अगले पढ़ने "
             "वाले को क्रम साफ़ दिखता है; lab में दोनों तरह 2 आया।",
             f"तीनों duplicates हटा देते हैं और दो NULL को बराबर मानते हैं: lab में {b} और {c} दोनों में NULL था, EXCEPT ने "
             "उसे हटा दिया।"]),
        "sql": sql,
        "mistake": _t(f"Writing the second one as WHERE {col} NOT IN (SELECT {col} FROM {c}): one NULL in {c} makes it "  # nosec B608 - SQL text shown to the person, never run by the app
                      "return no rows at all (it did in the lab). EXCEPT or NOT EXISTS don't have that trap.",
                      f"Dusri query ko WHERE {col} NOT IN (SELECT {col} FROM {c}) likhna: {c} mein ek NULL ho to koi row "  # nosec B608 - SQL text shown to the person, never run by the app
                      "nahi aati (lab mein yahi hua). EXCEPT ya NOT EXISTS mein yeh jaal nahi.",
                      f"दूसरी query को WHERE {col} NOT IN (SELECT {col} FROM {c}) लिखना: {c} में एक NULL हो तो कोई row नहीं "  # nosec B608 - SQL text shown to the person, never run by the app
                      "आती (lab में यही हुआ)। EXCEPT या NOT EXISTS में यह जाल नहीं।"),
    }
