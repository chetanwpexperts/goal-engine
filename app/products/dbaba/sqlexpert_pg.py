"""Batch 2 of the advanced SQL topics: PostgreSQL features. Each answer is built for the person's own tables and checked on
PostgreSQL 16 by tests/practice/expert/test_expert_pg.py. These are PostgreSQL features, so the answer is the PostgreSQL
one; when another database is named, the reply says that its version isn't taught yet.

Every SQL string here is text shown to the person; the app never runs it."""

import json
import re

from app.products.dbaba.sqlexpert import _t, key_col, pick, topic

PG = ("postgresql",)


def _first_table(tabs, default_name, default_cols):
    return next(iter(tabs.items()), (default_name, default_cols))


def _quoted(text):
    return re.findall(r"""['"]([^'"]{1,60})['"]""", text or "")


# ---------------------------------------------------------------- 11. no overlapping bookings
@topic("exclusion_no_overlap", [r"overlap", r"tsrange|tstzrange|daterange|range|start\w*\b.{0,30}\bend|\btimes?\b", r"exclu|database (engine )?level|engine level|"
                                r"refuse|reject|prevent|enforce|constraint|ddl|database itself", r"book|reserv|slot|room|desk|seat"], 3, must=(0,), only=PG)
def _exclusion(text, tabs, idx, eng):
    t, cols = _first_table(tabs, "room_bookings", ["booking_id", "room_id", "during"])
    st = next((c for c in cols if re.search(r"start|begin|from|check_?in|opens?_", c, re.I)), None)
    en_ = next((c for c in cols if re.search(r"end|finish|until|to$|stop|check_?out|clos", c, re.I)), None)
    if st and en_ and not re.search(r"\b(tstzrange|tsrange|daterange)\b", text or "", re.I):
        return _exclusion_cols(t, cols, st, en_)
    rtype = (re.search(r"\b(tstzrange|tsrange|daterange)\b", text or "", re.I) or [None, "tsrange"])[1].lower()
    rng = next((c for c in cols if re.search(r"during|period|slot|span|range|window|time", c, re.I)), cols[-1])
    pk = cols[0] if cols[0] != rng else "id"
    grp = key_col(cols, avoid=(pk, rng)) or next((c for c in cols if c not in (pk, rng)), "room_id")
    rest = [c for c in cols if c not in (pk, grp, rng)]
    defs = [f"  {pk} bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY", f"  {grp} int NOT NULL",
            f"  {rng} {rtype} NOT NULL CHECK (NOT isempty({rng}))"] + [f"  {c} text" for c in rest]
    sql = ("CREATE EXTENSION IF NOT EXISTS btree_gist;   -- lets a GiST index compare plain values with =\n\n"
           f"CREATE TABLE {t} (\n" + ",\n".join(defs) + ",\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"  CONSTRAINT {t}_no_overlap EXCLUDE USING gist ({grp} WITH =, {rng} WITH &&)\n);\n\n"
           f"-- a booking is stored as [start, end): one can start the moment the last one ends\n"
           f"INSERT INTO {t} ({grp}, {rng}) VALUES (1, '[2025-01-01 10:00, 2025-01-01 11:00)');")
    if rtype == "daterange":
        sql = sql.replace("'[2025-01-01 10:00, 2025-01-01 11:00)'", "'[2025-01-01, 2025-01-03)'")
    return {
        "title": _t("No overlapping bookings, enforced by the database",
                    "Overlapping bookings database khud rokega", "Overlapping bookings database खुद रोकेगा"),
        "points": _t(
            [f"An exclusion constraint compares every new row with the stored ones: two rows conflict when {grp} is equal "
             f"(=) and the {rng} ranges overlap (&&). The insert or update that would overlap fails with error 23P01, even "
             "when two sessions try at the same moment.",
             f"btree_gist is needed because a GiST index can't compare a plain {grp} with = on its own. In the lab, "
             "without it the CREATE TABLE failed with 42704 (no default operator class for gist).",
             f"Ranges written as [start, end) let back-to-back bookings sit side by side. In the lab an empty range was "
             f"accepted, since it overlaps nothing, so the CHECK (NOT isempty({rng})) refuses it."],
            [f"Exclusion constraint har nayi row ko saved rows se milata hai: jab {grp} barabar ho (=) aur {rng} ranges "
             "overlap karein (&&), to woh insert ya update error 23P01 se fail hota hai, do sessions ek saath try karein tab bhi.",
             f"btree_gist chahiye kyunki GiST index akele {grp} ko = se compare nahi kar sakta. Lab mein iske bina CREATE "
             "TABLE 42704 se fail hua.",
             f"[start, end) ranges se ek booking theek wahan shuru ho sakti hai jahan pichhli khatam hui. Lab mein khaali "
             f"range accept ho gayi thi, isliye CHECK (NOT isempty({rng})) use rokta hai."],
            [f"Exclusion constraint हर नई row को saved rows से मिलाता है: जब {grp} बराबर हो (=) और {rng} ranges overlap "
             "करें (&&), तो वह insert या update error 23P01 से fail होता है, दो sessions एक साथ try करें तब भी।",
             f"btree_gist ज़रूरी है क्योंकि GiST index अकेले {grp} को = से compare नहीं कर सकता। Lab में इसके बिना "
             "CREATE TABLE 42704 से fail हुआ।",
             f"[start, end) ranges से एक booking ठीक वहीं शुरू हो सकती है जहाँ पिछली खत्म हुई। Lab में खाली range accept "
             f"हो गई थी, इसलिए CHECK (NOT isempty({rng})) उसे रोकता है।"]),
        "sql": sql,
        "mistake": _t("Checking for overlaps in the app with a SELECT before the INSERT. Two requests can both see a free "
                      "slot and both insert; only the constraint stops that.",
                      "App mein INSERT se pehle SELECT karke overlap check karna. Do requests dono ko slot khaali dikh sakta "
                      "hai aur dono insert kar dete hain; ise sirf constraint rokta hai.",
                      "App में INSERT से पहले SELECT करके overlap check करना। दो requests दोनों को slot खाली दिख सकता है "
                      "और दोनों insert कर देते हैं; इसे सिर्फ constraint रोकता है।"),
    }


def _exclusion_cols(t, cols, st, en):
    """Separate start and end columns: the constraint builds the range itself, no table change needed."""
    grp = key_col(cols, avoid=(st, en)) or next((c for c in cols if c not in (st, en)), "room_id")
    rt = "daterange" if re.search(r"date|day", st, re.I) and not re.search(r"_at$|time", st, re.I) else "tsrange"
    sql = ("CREATE EXTENSION IF NOT EXISTS btree_gist;   -- lets a GiST index compare plain values with =\n\n"
           f"ALTER TABLE {t}\n  ADD CONSTRAINT {t}_{en}_after_{st} CHECK ({en} > {st}),\n"
           f"  ADD CONSTRAINT {t}_no_overlap\n  EXCLUDE USING gist ({grp} WITH =, {rt}({st}, {en}) WITH &&);\n"
           f"-- {rt}({st}, {en}) is [start, end): one booking can start the moment the last one ends"
           + ("\n-- if the columns are timestamptz, write tstzrange instead of tsrange" if rt == "tsrange" else ""))
    return {
        "title": _t("No overlapping bookings, enforced by the database",
                    "Overlapping bookings database khud rokega", "Overlapping bookings database खुद रोकेगा"),
        "points": _t(
            [f"An exclusion constraint compares every new row with the stored ones: two rows conflict when {grp} is equal "
             f"(=) and {rt}({st}, {en}) overlaps (&&). Your two columns stay as they are; the range is built inside the "
             f"constraint. In the lab on PostgreSQL 16 an overlapping booking for the same {grp} failed with 23P01, while a "
             f"back-to-back one and the same times in another {grp} went in.",
             f"btree_gist is needed because a GiST index can't compare a plain {grp} with = on its own. ADD CONSTRAINT "
             f"fails if rows already overlap, so find and fix those first.",
             f"The CHECK refuses an end before or equal to the start: in the lab such a range was otherwise empty or an "
             f"error, and an empty range overlaps nothing."],
            [f"Exclusion constraint har nayi row ko saved rows se milata hai: jab {grp} barabar ho (=) aur {rt}({st}, {en}) "
             f"overlap kare (&&), to woh fail hoti hai. Aapke dono columns waise hi rehte hain. Lab mein PostgreSQL 16 par "
             f"usi {grp} ki overlapping booking 23P01 se ruki, aur back-to-back ya doosre {grp} ki booking chali gayi.",
             f"btree_gist chahiye kyunki GiST index akele {grp} ko = se compare nahi kar sakta. Agar pehle se overlapping "
             f"rows hain to ADD CONSTRAINT fail hoga, pehle unhe theek karo.",
             "CHECK end ko start ke barabar ya pehle hone se rokta hai: warna aisi range khaali ya error hoti, aur khaali "
             "range kisi se overlap nahi karti."],
            [f"Exclusion constraint हर नई row को saved rows से मिलाता है: जब {grp} बराबर हो (=) और {rt}({st}, {en}) overlap करे "
             f"(&&), तो वह fail होती है। आपके दोनों columns वैसे ही रहते हैं। Lab में PostgreSQL 16 पर उसी {grp} की overlapping "
             f"booking 23P01 से रुकी, और back-to-back या दूसरे {grp} की booking चली गई।",
             f"btree_gist चाहिए क्योंकि GiST index अकेले {grp} को = से compare नहीं कर सकता। अगर पहले से overlapping rows हैं "
             f"तो ADD CONSTRAINT fail होगा, पहले उन्हें ठीक कीजिए।",
             "CHECK end को start के बराबर या पहले होने से रोकता है: वरना ऐसी range खाली या error होती, और खाली range किसी से "
             "overlap नहीं करती।"]),
        "sql": sql,
        "mistake": _t("Checking for overlap in the app with SELECT then INSERT: two sessions both see no clash and both insert.",
                      "App mein SELECT karke phir INSERT: do sessions dono ko clash nahi dikhta aur dono insert kar dete hain.",
                      "App में SELECT करके फिर INSERT: दो sessions दोनों को clash नहीं दिखता और दोनों insert कर देते हैं।"),
    }


# ---------------------------------------------------------------- 12. jsonpath filter and its GIN index
def _json_sample(text):
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return None
    s = m.group(0)
    for end in range(len(s), 0, -1):
        if s[end - 1] != "}":
            continue
        try:
            return json.loads(s[:end]), m.start() + end
        except ValueError:
            continue
    return None


def _array_of_objects(doc):
    """('changes', ['field', 'to']) for {"changes": [{"field": ..., "to": ...}]}, searched depth first."""
    if isinstance(doc, dict):
        for k, v in doc.items():
            if isinstance(v, list) and v and isinstance(v[0], dict):
                return [k], list(v[0])
            sub = _array_of_objects(v)
            if sub:
                return [k] + sub[0], sub[1]
    return None


@topic("jsonpath_gin", [r"jsonpath|@\?|@@|json path", r"\bgin\b", r"jsonb", r"any|filter|find|where"], 3, must=(0,),
       only=PG)
def _jsonpath(text, tabs, idx, eng):
    t, cols = _first_table(tabs, "audit_logs", ["id", "payload"])
    doc = next((c for c in cols if re.search(r"payload|doc|data|body|json|attrs|meta|details", c, re.I)), cols[-1])
    sample = _json_sample(text)
    path, keys = (_array_of_objects(sample[0]) if sample else None) or (["items"], ["key", "value"])
    after = (text or "")[sample[1]:] if sample else (text or "")
    used, cond = set(), []
    for k in keys:
        cands = re.findall(rf"\b{re.escape(k)}\b[^\"'\n]{{0,15}}[\"']([^\"']+)[\"']", after)
        cands = [c for c in cands if c not in used and c not in keys]
        if cands:
            used.add(cands[-1])
            cond.append((k, cands[-1]))
    if not cond:
        cond = [(keys[0], "<value>")]
    jp_path = "$." + ".".join(path) + "[*]"
    filt = " && ".join(f'@.{k} == "{v}"' for k, v in cond)
    contain = json.dumps(_nest(path, [{k: v for k, v in cond}]))
    sql = (f"SELECT {cols[0]}\nFROM {t}\nWHERE {doc} @? '{jp_path} ? ({filt})';\n\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"CREATE INDEX {t}_{doc}_gin ON {t} USING gin ({doc} jsonb_path_ops);\n\n"
           f"-- the same rows with containment, which the same index also serves:\n"
           f"SELECT {cols[0]} FROM {t} WHERE {doc} @> '{contain}';")
    both = " and ".join(f'{k} = "{v}"' for k, v in cond)
    return {
        "title": _t("jsonpath filter on an array, with its GIN index", "Array par jsonpath filter, GIN index ke saath",
                    "Array पर jsonpath filter, GIN index के साथ"),
        "points": _t(
            [f"{jp_path} walks every element of the array, and the filter ? (...) keeps an element only when {both} hold on "
             "that same element. @? is true when at least one element passes.",
             f"GIN with jsonb_path_ops is the smaller GIN index and serves @?, @@ and @>. In the lab the query used a Bitmap "
             f"Index Scan on it.",
             f"jsonpath is lax by default: in the lab it also matched a row where {path[-1]} was a single object, not an "
             f"array. Write 'strict {jp_path} ? (...)' if only arrays should count; @> also matched only the arrays."],
            [f"{jp_path} array ke har element par chalta hai, aur filter ? (...) wahi element rakhta hai jismein {both} "
             "dono ek hi element par sach hon. Kam se kam ek element paas ho to @? true hai.",
             "jsonb_path_ops wala GIN chhota index hai aur @?, @@ aur @> teeno ko serve karta hai. Lab mein query ne ispar "
             "Bitmap Index Scan kiya.",
             f"jsonpath default mein lax hai: lab mein usne woh row bhi match ki jahan {path[-1]} array nahi, ek object tha. "
             f"Sirf arrays chahiye to 'strict {jp_path} ? (...)' likho; @> ne bhi sirf arrays match kiye."],
            [f"{jp_path} array के हर element पर चलता है, और filter ? (...) वही element रखता है जिसमें {both} दोनों एक "
             "ही element पर सच हों। कम से कम एक element pass हो तो @? true है।",
             "jsonb_path_ops वाला GIN छोटा index है और @?, @@ और @> तीनों को serve करता है। Lab में query ने इस पर "
             "Bitmap Index Scan किया।",
             f"jsonpath default में lax है: lab में उसने वह row भी match की जहाँ {path[-1]} array नहीं, एक object था। "
             f"सिर्फ arrays चाहिए तो 'strict {jp_path} ? (...)' लिखिए; @> ने भी सिर्फ arrays match किए।"]),
        "sql": sql,
        "mistake": _t("Testing the two keys separately (any element with one, any element with the other). That matches a "
                      "row where they sit in different elements.",
                      "Dono keys alag alag test karna (kisi element mein ek, kisi mein doosri). Isse woh row bhi aa jaati "
                      "hai jismein dono alag elements mein hain.",
                      "दोनों keys अलग अलग test करना (किसी element में एक, किसी में दूसरी)। इससे वह row भी आ जाती है "
                      "जिसमें दोनों अलग elements में हैं।"),
    }


def _nest(path, leaf):
    out = leaf
    for k in reversed(path):
        out = {k: out}
    return out


# ---------------------------------------------------------------- 13. write skew
@topic("write_skew_ssi", [r"write skew|both (see|update|set)|simultaneous|at the same (moment|time)|concurrent|"
                          r"\btwo \w+ each\b|each (check|read|see)s?\b|anomal",
                          r"repeatable read|snapshot", r"serializable|\bssi\b",
                          r"at least (one|1)|must remain|must stay|minimum|nobody|no one"], 2, must=(0, 3), only=PG)
def _skew(text, tabs, idx, eng):
    bm = re.search(r"\bFROM\s+([a-z_]\w*)\s+WHERE\s+([a-z_]\w*)\b(?!\s*(?:[=<>!]|IS\b|IN\b|LIKE\b))", text or "", re.I)
    if bm and not any(tabs.values()):   # a yes/no column: "WHERE on_duty"
        return _skew_flag(text, bm.group(1), bm.group(2))
    t, cols = _first_table(tabs, "on_call", ["doctor_id", "shift_date", "status"])
    who = key_col(cols) or cols[0]
    day = pick(cols, "time", avoid=(who,)) or (cols[1] if len(cols) > 1 else "shift_date")
    st = pick(cols, "status") or cols[-1]
    q = _quoted(text)
    on = next((v for v in q if v.isupper() or v.lower() in ("active", "on", "available")), "ACTIVE")
    off = next((v for v in q if v != on and len(v) < 20), "OFF")
    ser = (f"BEGIN ISOLATION LEVEL SERIALIZABLE;\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"SELECT COUNT(*) FROM {t} WHERE {day} = $1 AND {st} = '{on}';\n"
           f"-- the app goes on only if that count is 2 or more\n"
           f"UPDATE {t} SET {st} = '{off}' WHERE {who} = $2 AND {day} = $1;\n"
           f"COMMIT;   -- on error 40001: roll back and run the whole transaction again")
    lock = (f"BEGIN;   -- READ COMMITTED\n"  # nosec B608 - SQL text shown to the person, never run by the app
            f"SELECT {who} FROM {t} WHERE {day} = $1 AND {st} = '{on}' ORDER BY {who} FOR UPDATE;\n"
            f"-- the app counts the rows it got back; only with 2 or more:\n"
            f"UPDATE {t} SET {st} = '{off}' WHERE {who} = $2 AND {day} = $1;\nCOMMIT;")
    return {
        "title": _t("Write skew: why REPEATABLE READ lets it through and SERIALIZABLE stops it",
                    "Write skew: REPEATABLE READ kyun jaane deta hai, SERIALIZABLE kaise rokta hai",
                    "Write skew: REPEATABLE READ क्यों जाने देता है, SERIALIZABLE कैसे रोकता है"),
        "points": _t(
            [f"Under REPEATABLE READ each transaction reads its own snapshot: both count 2 {on} rows, and each updates a "
             "different row, so their writes never collide and both commit. In the lab both committed and 0 were left "
             f"{on}.",
             "SERIALIZABLE (SSI) tracks what each transaction read. When the second one's read was changed by the first "
             "one's write, it cancels it with error 40001 (could not serialize). In the lab the second COMMIT failed and 1 "
             f"stayed {on}. The app must retry on 40001.",
             f"Without SERIALIZABLE: lock the rows the rule depends on. Under READ COMMITTED with FOR UPDATE, the lab's "
             f"second transaction waited, then saw only 1 {on} row and left its row alone."],
            [f"REPEATABLE READ mein har transaction apna snapshot padhta hai: dono ko 2 {on} rows dikhti hain, dono alag "
             f"row update karte hain, writes takraate nahi, aur dono commit ho jaate hain. Lab mein dono commit hue aur "
             f"0 {on} bache.",
             "SERIALIZABLE (SSI) yaad rakhta hai kisne kya padha. Jab doosre ka padha hua pehle ke write se badal gaya, to "
             f"use error 40001 se cancel karta hai. Lab mein doosra COMMIT fail hua aur 1 {on} bacha. App ko 40001 par "
             "retry karna hoga.",
             f"SERIALIZABLE ke bina: niyam jin rows par tika hai unhe lock karo. READ COMMITTED aur FOR UPDATE ke saath lab "
             f"mein doosra transaction ruka, phir use sirf 1 {on} row dikhi aur usne apni row nahi badli."],
            [f"REPEATABLE READ में हर transaction अपना snapshot पढ़ता है: दोनों को 2 {on} rows दिखती हैं, दोनों अलग row "
             f"update करते हैं, writes टकराते नहीं, और दोनों commit हो जाते हैं। Lab में दोनों commit हुए और 0 {on} बचे।",
             "SERIALIZABLE (SSI) याद रखता है किसने क्या पढ़ा। जब दूसरे का पढ़ा हुआ पहले के write से बदल गया, तो उसे error "
             f"40001 से cancel करता है। Lab में दूसरा COMMIT fail हुआ और 1 {on} बचा। App को 40001 पर retry करना होगा।",
             f"SERIALIZABLE के बिना: नियम जिन rows पर टिका है उन्हें lock कीजिए। READ COMMITTED और FOR UPDATE के साथ lab "
             f"में दूसरा transaction रुका, फिर उसे सिर्फ 1 {on} row दिखी और उसने अपनी row नहीं बदली।"]),
        "sql": ser + "\n\n-- or, without SERIALIZABLE:\n" + lock,
        "mistake": _t("SELECT COUNT(*) ... FOR UPDATE: PostgreSQL doesn't allow FOR UPDATE with an aggregate. Lock the rows "
                      "themselves and count them in the app.",
                      "SELECT COUNT(*) ... FOR UPDATE: PostgreSQL aggregate ke saath FOR UPDATE nahi chalne deta. Rows ko "
                      "lock karo aur app mein gino.",
                      "SELECT COUNT(*) ... FOR UPDATE: PostgreSQL aggregate के साथ FOR UPDATE नहीं चलने देता। Rows को lock "
                      "कीजिए और app में गिनिए।"),
    }


def _skew_flag(text, t, flag):
    """Write skew on a yes/no column: same lab facts, their table and column."""
    ser = (f"BEGIN ISOLATION LEVEL SERIALIZABLE;\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"SELECT COUNT(*) FROM {t} WHERE {flag};\n"
           f"-- the app goes on only if that count is 2 or more\n"
           f"UPDATE {t} SET {flag} = false WHERE id = $1;   -- $1: this person's own row\n"
           f"COMMIT;   -- on error 40001: roll back and run the whole transaction again")
    lock = (f"BEGIN;   -- READ COMMITTED\n"  # nosec B608 - SQL text shown to the person, never run by the app
            f"SELECT id FROM {t} WHERE {flag} ORDER BY id FOR UPDATE;\n"
            f"-- the app counts the rows it got back; only with 2 or more:\n"
            f"UPDATE {t} SET {flag} = false WHERE id = $1;\nCOMMIT;")
    out = _skew("", {"x": ["id", "day", "status"]}, {}, "postgresql")
    sw = lambda x: x.replace("ACTIVE rows", f"{flag} rows").replace("ACTIVE row", f"{flag} row").replace(
        "were left ACTIVE", f"were left {flag}").replace("stayed ACTIVE", f"stayed {flag}").replace(
        "0 ACTIVE", f"0 {flag}").replace("1 ACTIVE", f"1 {flag}")
    out["points"] = {lg: [sw(x) for x in lst] for lg, lst in out["points"].items()}
    out["sql"] = ser + "\n\n-- or, without SERIALIZABLE:\n" + lock
    return out


# ---------------------------------------------------------------- 14. latest row per key with DISTINCT ON
@topic("distinct_on_latest", [r"distinct on", r"latest|newest|most recent|last", r"per |each |for every",
                              r"index.only|index only|covering|index"], 3, must=(0,), only=PG)
def _distinct_on(text, tabs, idx, eng):
    t, cols = _first_table(tabs, "sensor_readings", ["device_id", "recorded_at", "temp_c", "battery_pct"])
    k = key_col(cols) or cols[0]
    ts = pick(cols, "time", avoid=(k,)) or cols[1]
    m = re.search(r"ties?\b[^.]{0,40}?\b(highest|lowest|largest|smallest|max\w*|min\w*)\s+(\w+)", text or "", re.I)
    tie, tdir = (m.group(2), "ASC" if re.match(r"low|small|min", m.group(1), re.I) else "DESC") if m and m.group(2) in cols \
        else (None, None)
    order = [f"{k}", f"{ts} DESC"] + ([f"{tie} {tdir}"] if tie else [])
    other = [c for c in cols if c not in (k, ts, tie)]
    sel = ", ".join(cols)
    sql = (f"SELECT DISTINCT ON ({k}) {sel}\nFROM {t}\nORDER BY {', '.join(order)};\n\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"CREATE INDEX {t}_latest ON {t} ({', '.join(order)})" + (f" INCLUDE ({', '.join(other)})" if other else "") +
           f";\nVACUUM ANALYZE {t};   -- an Index Only Scan needs the visibility map up to date")
    tie_en = f", then the highest {tie}" if tdir == "DESC" else (f", then the lowest {tie}" if tie else "")
    return {
        "title": _t(f"Latest row per {k} with DISTINCT ON", f"Har {k} ki latest row, DISTINCT ON se",
                    f"हर {k} की latest row, DISTINCT ON से"),
        "points": _t(
            [f"DISTINCT ON ({k}) keeps the first row of each {k} in the ORDER BY, so the ORDER BY must start with {k} and "
             f"then say which row is first: the newest {ts}{tie_en}.",
             "The index has the same columns in the same order and directions, and INCLUDE carries the other selected "
             "columns, so every value comes from the index. In the lab the plan was an Index Only Scan after VACUUM.",
             "Ties with no tie-breaker give an arbitrary row; add a unique column at the end of the ORDER BY if two rows can "
             "still be equal."],
            [f"DISTINCT ON ({k}) ORDER BY ke hisaab se har {k} ki pehli row rakhta hai, isliye ORDER BY {k} se shuru ho "
             f"aur phir bataye pehli row kaunsi: sabse naya {ts}" + (f", phir {tie}" if tie else "") + ".",
             "Index mein wahi columns usi order aur direction mein hain, aur INCLUDE baaki columns rakhta hai, taaki har "
             "value index se aaye. Lab mein VACUUM ke baad plan Index Only Scan tha.",
             "Tie-breaker ke bina barabar rows mein koi bhi row aa sakti hai; do rows phir bhi barabar ho sakti hain to "
             "ORDER BY ke aakhir mein ek unique column jodo."],
            [f"DISTINCT ON ({k}) ORDER BY के हिसाब से हर {k} की पहली row रखता है, इसलिए ORDER BY {k} से शुरू हो और फिर "
             f"बताए पहली row कौन सी: सबसे नया {ts}" + (f", फिर {tie}" if tie else "") + "।",
             "Index में वही columns उसी order और direction में हैं, और INCLUDE बाकी columns रखता है, ताकि हर value "
             "index से आए। Lab में VACUUM के बाद plan Index Only Scan था।",
             "Tie-breaker के बिना बराबर rows में कोई भी row आ सकती है; दो rows फिर भी बराबर हो सकती हैं तो ORDER BY के "
             "आखिर में एक unique column जोड़िए।"]),
        "sql": sql,
        "mistake": _t(f"An ORDER BY that doesn't start with the DISTINCT ON column: PostgreSQL refuses it (the DISTINCT ON "
                      f"expressions must match the leftmost ORDER BY expressions).",
                      "Aisa ORDER BY jo DISTINCT ON wale column se shuru na ho: PostgreSQL use mana kar deta hai.",
                      "ऐसा ORDER BY जो DISTINCT ON वाले column से शुरू न हो: PostgreSQL उसे मना कर देता है।"),
    }


# ---------------------------------------------------------------- 15. move rows in one statement
@topic("cte_move_rows", [r"data.modifying|writable cte|delete[\s\S]{0,80}insert|move|archiv",
                         r"\bcte\b|with\b", r"atomic|single (atomic )?statement|one statement|exact(ly)? (those|the)",
                         r"returns?|count"], 3, must=(0,), only=PG)
def _move(text, tabs, idx, eng):
    words = text or ""
    src = (re.search(r"(?:from|rows from|delete[sd]? all rows from)\s+(\w+)", words, re.I) or [None, "orders"])[1]
    dst = (re.search(r"into\s+(\w+)", words, re.I) or re.search(r"\bfrom\s+\w+\s+to\s+([a-z_]\w*)", words, re.I)
           or [None, f"{src}_archive"])[1]
    cols = tabs.get(src) or []
    verb = re.search(r"\b(closed|created|resolved|finished|ended|shipped|paid|cancell?ed|updated)\s+(?:before|older)", words, re.I)
    ts = pick(cols, "time") or (f"{verb.group(1).lower()}_at" if verb else "created_at")
    age = re.search(r"older than\s+(\d+)\s*(year|month|week|day)s?", words, re.I)
    yr = re.search(r"\bbefore\s+(\d{4})\b", words, re.I)
    n, unit = (age.group(1), age.group(2).lower()) if age else ("5", "year")
    cut = f"'{yr.group(1)}-01-01'" if yr and not age else f"now() - interval '{n} {unit}s'"
    sm = re.search(r"\b(\w*(?:status|state)\w*)\s*=\s*'([^']+)'", words, re.I)
    stc, stv = (sm.group(1), sm.group(2)) if sm else (None, None)
    gm = re.search(r"per\s+([a-z_]\w*)", words, re.I)
    grp = gm.group(1) if gm else None
    guess = "" if pick(cols, "time") else f"-- {ts}: the column with each row's date; put yours if it is named differently\n"
    where = (f"{stc} = '{stv}'\n    AND " if stc else "") + f"{ts} < {cut}"
    tail = (f"  RETURNING {grp}\n)\nSELECT {grp}, COUNT(*) AS archived\nFROM saved\nGROUP BY {grp}\nORDER BY {grp};" if grp else  # nosec B608 - SQL text shown to the person, never run by the app
            "  RETURNING 1\n)\nSELECT COUNT(*) AS archived FROM saved;")
    sql = (guess + f"-- the archive table needs the same columns in the same order, e.g.:\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"-- CREATE TABLE {dst} (LIKE {src} INCLUDING ALL);\n\n"
           f"WITH moved AS (\n  DELETE FROM {src}\n  WHERE {where}\n"
           f"  RETURNING *\n), saved AS (\n  INSERT INTO {dst}\n  SELECT * FROM moved\n" + tail)
    per = f", counted per {grp}" if grp else ", counted"
    per_hl = f" {grp} ke hisaab se" if grp else ""
    per_hi = f" {grp} के हिसाब से" if grp else ""
    which = f"{stc} = '{stv}' " if stc else ""
    return {
        "title": _t("Moving rows to an archive in one atomic statement", "Rows ko ek hi atomic statement mein archive mein le jaana",
                    "Rows को एक ही atomic statement में archive में ले जाना"),
        "points": _t(
            [f"The DELETE's RETURNING * hands the exact deleted rows to the INSERT, and the INSERT's RETURNING gives the "
             f"rows that were really saved{per}. It is one statement, so it all commits or none of it does.",
             f"All parts see the same snapshot: a SELECT on {src} inside the same statement would still show the old rows. "  # nosec B608 - SQL text shown to the person, never run by the app
             "That is why the INSERT reads from the CTE, never from the table.",
             f"In the lab only the {which}rows older than the cutoff moved, the archive held exactly those, and "
             "the counts matched."],
            [f"DELETE ka RETURNING * wahi deleted rows INSERT ko deta hai, aur INSERT ka RETURNING jo rows sach mein save "
             f"hui unhe{per_hl} gin kar deta hai. Ye ek statement hai, isliye ya sab commit hota hai ya kuch nahi.",
             f"Saare hisse ek hi snapshot dekhte hain: usi statement mein {src} par SELECT ab bhi purani rows dikhayega. "
             "Isliye INSERT CTE se padhta hai, table se nahi.",
             f"Lab mein sirf {which}cutoff se purani rows gayin, archive mein theek wahi thin, aur counts mile."],
            [f"DELETE का RETURNING * वही deleted rows INSERT को देता है, और INSERT का RETURNING जो rows सच में save हुईं "
             f"उन्हें{per_hi} गिनकर देता है। यह एक statement है, इसलिए या सब commit होता है या कुछ नहीं।",
             f"सारे हिस्से एक ही snapshot देखते हैं: उसी statement में {src} पर SELECT अब भी पुरानी rows दिखाएगा। इसलिए "
             "INSERT CTE से पढ़ता है, table से नहीं।",
             f"Lab में सिर्फ {which}cutoff से पुरानी rows गईं, archive में ठीक वही थीं, और counts मिले।"]),
        "sql": sql,
        "mistake": _t("SELECT * into an archive whose columns are in a different order: values land in the wrong columns. "
                      "Use LIKE ... INCLUDING ALL, or list the columns on both sides.",
                      "Aisa archive jiske columns ka order alag ho, usmein SELECT *: values galat columns mein chali jaati "
                      "hain. LIKE ... INCLUDING ALL lo, ya dono taraf columns likho.",
                      "ऐसा archive जिसके columns का order अलग हो, उसमें SELECT *: values गलत columns में चली जाती हैं। "
                      "LIKE ... INCLUDING ALL लीजिए, या दोनों तरफ columns लिखिए।"),
    }


# ---------------------------------------------------------------- 16. paths through a graph, with cycles stopped
@topic("graph_paths_cycle", [r"search (depth|breadth) first|\bcycles?\b|loops? forever|in a circle|go(es)? round",
                             r"path|route|flight|hops?",
                             r"from\s+'?\w+'?\s+to\s+'?\w+|(every|all|each) paths?\b|paths? (from|starting)", r"recursive"], 3, must=(0,), only=PG)
def _paths(text, tabs, idx, eng):
    t, cols = _first_table(tabs, "routes", ["origin", "destination", "cost"])
    a = next((c for c in cols if re.search(r"origin|src|source|from|start", c, re.I)), cols[0])
    b = next((c for c in cols if re.search(r"dest|dst|target|to\b|end", c, re.I)), cols[1])
    w = pick(cols, "num", avoid=(a, b)) or next((c for c in cols if c not in (a, b)), None)
    m = re.search(r"from\s+'?([\w-]+)'?\s+to\s+'?([\w-]+)", text or "", re.I)
    start, end = (m.group(1), m.group(2)) if m else ("A", "B")
    lim = re.search(r"(fewer than|less than|under|at most|up to|no more than|maximum of|max)\s+(\d+)\s+hops?",
                    text or "", re.I)
    hops = (int(lim.group(2)) - (1 if re.match(r"fewer|less|under", lim.group(1), re.I) else 0)) if lim else 3
    tot = f", w.total + r.{w}" if w else ""
    sql = (f"WITH RECURSIVE walk(node, hops{', total' if w else ''}, route) AS (\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"  -- start AT {start} itself, so a path that comes back to {start} is caught as a cycle\n"
           f"  SELECT '{start}'::text, 0{', 0' if w else ''}, ARRAY['{start}'::text]\n"
           f"  UNION ALL\n"
           f"  SELECT r.{b}, w.hops + 1{tot}, w.route || r.{b}\n"
           f"  FROM walk w\n  JOIN {t} r ON r.{a} = w.node\n"
           f"  WHERE w.hops < {hops} AND w.node <> '{end}'\n)\n"
           f"SEARCH DEPTH FIRST BY node SET visit_order\n"
           f"CYCLE node SET is_cycle USING path\n"
           f"SELECT route, hops{', total' if w else ''}\nFROM walk\nWHERE node = '{end}' AND NOT is_cycle\n"
           f"ORDER BY {'total, ' if w else ''}hops;")
    return {
        "title": _t(f"Every path from {start} to {end}, with cycles stopped", f"{start} se {end} tak har raasta, cycles roke hue",
                    f"{start} से {end} तक हर रास्ता, cycles रोके हुए"),
        "points": _t(
            [f"CYCLE node SET is_cycle USING path keeps the list of nodes visited on each branch; a step back to one of them "
             "is marked is_cycle and is not followed further. SEARCH DEPTH FIRST gives each row a visit_order for sorting.",
             f"The walk starts at {start} itself. In the lab, a walk that started from {start}'s outgoing {t} rows let "
             f"{start} → … → {start} → {end} through, because {start} was never in the visited list.",
             f"hops < {hops} in the step caps a path at {hops} legs, and stopping at {end} keeps a path from running past it. "
             "In the lab CYCLE alone also ended the walk on a graph full of loops."],
            [f"CYCLE node SET is_cycle USING path har branch par visit kiye nodes ki list rakhta hai; unmein se kisi par "
             "waapas jaane wala step is_cycle ho jaata hai aur aage nahi badhta. SEARCH DEPTH FIRST har row ko visit_order deta hai.",
             f"Walk khud {start} se shuru hoti hai. Lab mein {start} ki outgoing rows se shuru karne par {start} → … → "
             f"{start} → {end} nikal gaya, kyunki {start} visited list mein tha hi nahi.",
             f"Step mein hops < {hops} raasta {hops} legs tak rokta hai, aur {end} par rukne se raasta usse aage nahi jaata. "
             "Lab mein loops se bhare graph par akele CYCLE ne bhi walk khatam ki."],
            [f"CYCLE node SET is_cycle USING path हर branch पर visit किए nodes की list रखता है; उनमें से किसी पर वापस जाने "
             "वाला step is_cycle हो जाता है और आगे नहीं बढ़ता। SEARCH DEPTH FIRST हर row को visit_order देता है।",
             f"Walk खुद {start} से शुरू होती है। Lab में {start} की outgoing rows से शुरू करने पर {start} → … → {start} → "
             f"{end} निकल गया, क्योंकि {start} visited list में था ही नहीं।",
             f"Step में hops < {hops} रास्ते को {hops} legs तक रोकता है, और {end} पर रुकने से रास्ता उससे आगे नहीं जाता। "
             "Lab में loops से भरे graph पर अकेले CYCLE ने भी walk खत्म की।"]),
        "sql": sql,
        "mistake": _t("Tracking cycles on the edge rows only, so the starting node is never in the list. Start the walk at "
                      "the node itself.",
                      "Cycle sirf edge rows par track karna, jisse shuru wala node list mein kabhi nahi aata. Walk node se "
                      "hi shuru karo.",
                      "Cycle सिर्फ edge rows पर track करना, जिससे शुरू वाला node list में कभी नहीं आता। Walk node से ही "
                      "शुरू कीजिए।"),
    }


# ---------------------------------------------------------------- 17. GROUPING SETS with FILTER
@topic("grouping_sets_filter", [r"grouping sets|subtotals?|rollup|cube", r"filter\s*\(\s*where|filter \(where|\bfilter\b",
                                r"grand total|overall total", r"\(\s*\w+\s*(,\s*\w+\s*)*\)"], 3, must=(1,), only=PG)
def _gsets(text, tabs, idx, eng):
    t, cols = _first_table(tabs, "sales", ["region", "category", "channel", "amount"])
    val = pick(cols, "num") or cols[-1]
    sets = []
    m = re.search(r"subtotals?\s+for\s+(.+?)(?:\band\b\s+the\s+grand|,\s*and\s+the\s+grand|\bgrand)", text or "", re.I | re.S)
    if m:
        for g in re.findall(r"\(([^()]*)\)", m.group(1)):
            names = [x.strip() for x in g.split(",") if x.strip() in cols]
            if names:
                sets.append(names)
    if not sets:
        dims = [c for c in cols if c != val]
        sets = [dims[:2], dims[2:3]] if len(dims) >= 3 else [dims]
    f = re.search(r"([\w-]+)-only", text or "", re.I)
    fval = f.group(1).lower() if f else None
    fcol = next((c for c in cols if c != val and re.search(r"channel|source|mode|medium|via|platform", c, re.I)), None)
    dims = [c for c in cols if c != val and any(c in s for s in sets)]
    gs = ", ".join("(" + ", ".join(s) + ")" for s in sets) + ", ()"
    fil = f",\n       SUM({val}) FILTER (WHERE {fcol} = '{fval}') AS {fval}_{val}" if fval and fcol else ""
    sql = (f"SELECT {', '.join(dims)},\n       SUM({val}) AS total_{val}{fil},\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"       GROUPING({', '.join(dims)}) AS level   -- 0 = a full row; higher = a subtotal or the grand total\n"
           f"FROM {t}\nGROUP BY GROUPING SETS ({gs})\nORDER BY level, {', '.join(dims)};")
    return {
        "title": _t("Subtotals and a grand total in one query, with FILTER", "Ek query mein subtotals aur grand total, FILTER ke saath",
                    "एक query में subtotals और grand total, FILTER के साथ"),
        "points": _t(
            [f"GROUPING SETS ({gs}) runs one GROUP BY per set in a single pass; () is the grand total. A column not in a set "
             "shows NULL on that set's rows.",
             (f"SUM({val}) FILTER (WHERE {fcol} = '{fval}') adds only the {fval} rows into the second total, on every level. "
              if fval and fcol else "") +
             "GROUPING(...) tells a real NULL from a subtotal's NULL, so each row can be labelled.",
             "In the lab every subtotal and the grand total matched a plain GROUP BY for each set."],
            [f"GROUPING SETS ({gs}) har set ka GROUP BY ek hi pass mein chalata hai; () grand total hai. Jo column kisi set "
             "mein nahi, us set ki rows par NULL dikhta hai.",
             (f"SUM({val}) FILTER (WHERE {fcol} = '{fval}') doosre total mein sirf {fval} rows jodta hai, har level par. "
              if fval and fcol else "") + "GROUPING(...) asli NULL aur subtotal wale NULL mein fark batata hai.",
             "Lab mein har subtotal aur grand total har set ke saadharan GROUP BY se mila."],
            [f"GROUPING SETS ({gs}) हर set का GROUP BY एक ही pass में चलाता है; () grand total है। जो column किसी set में "
             "नहीं, उस set की rows पर NULL दिखता है।",
             (f"SUM({val}) FILTER (WHERE {fcol} = '{fval}') दूसरे total में सिर्फ {fval} rows जोड़ता है, हर level पर। "
              if fval and fcol else "") + "GROUPING(...) असली NULL और subtotal वाले NULL में फर्क बताता है।",
             "Lab में हर subtotal और grand total हर set के साधारण GROUP BY से मिला।"]),
        "sql": sql,
        "mistake": _t("Reading a NULL in a grouping column as 'all'. If the column itself can hold NULL, only GROUPING() tells "
                      "the two apart.",
                      "Grouping column ke NULL ko 'sab' samajhna. Agar column mein khud NULL ho sakta hai, to dono ka fark "
                      "sirf GROUPING() batata hai.",
                      "Grouping column के NULL को 'सब' समझना। अगर column में खुद NULL हो सकता है, तो दोनों का फर्क सिर्फ "
                      "GROUPING() बताता है।"),
    }


# ---------------------------------------------------------------- 18. unique among active rows, one NULL allowed
@topic("partial_unique_nulls", [r"partial (unique )?index|where \w+ is null|soft.?delet|deleted|removed|active|is_\w+\s*=\s*true|\bdefault\b|\bprimary\b",
                                r"unique|uniqueness|duplicate", r"\bnull\b", r"at most one|only one|nulls not distinct|"
                                r"null.safe"], 4, only=PG)
def _partial(text, tabs, idx, eng):
    fm = re.search(r"\b(is_\w+)\s*=\s*true", text or "", re.I)
    if fm and not re.search(r"soft.?delet|deleted_at|removed_at", text or "", re.I):
        return _partial_flag(text, tabs, fm.group(1))
    t, cols = _first_table(tabs, "users", ["id", "email", "deleted_at"])
    gone = next((c for c in cols if re.search(r"deleted|removed|archived|ended|inactive|_at$", c, re.I)
                 and c != cols[0]), cols[-1])
    u = next((c for c in cols if c not in (cols[0], gone)), "email")
    sql = (f"-- PostgreSQL 15 and later\nCREATE UNIQUE INDEX {t}_active_{u}\n  ON {t} ({u}) NULLS NOT DISTINCT\n"
           f"  WHERE {gone} IS NULL;\n\n"
           f"-- before PostgreSQL 15, use these two instead (same rules):\n"
           f"CREATE UNIQUE INDEX {t}_active_{u} ON {t} ({u}) WHERE {gone} IS NULL;\n"
           f"CREATE UNIQUE INDEX {t}_active_null_{u} ON {t} ((true)) WHERE {gone} IS NULL AND {u} IS NULL;")
    return {
        "title": _t(f"Unique {u} among active rows, with one NULL allowed", f"Active rows mein unique {u}, sirf ek NULL",
                    f"Active rows में unique {u}, सिर्फ एक NULL"),
        "points": _t(
            [f"WHERE {gone} IS NULL makes it a partial index: only active rows are in it, so removed rows can repeat any "
             f"{u}.",
             f"A unique index normally lets many NULLs in. NULLS NOT DISTINCT (PostgreSQL 15+) treats NULLs as equal, so "
             f"only one active row may have {u} NULL.",
             "In the lab a second active duplicate and a second active NULL were both refused with 23505, while removed rows "
             "with the same value went in. The two-index version behaved the same."],
            [f"WHERE {gone} IS NULL ise partial index banata hai: ismein sirf active rows hain, isliye hataayi gayi rows koi "
             f"bhi {u} dohra sakti hain.",
             f"Unique index aam taur par kai NULL aane deta hai. NULLS NOT DISTINCT (PostgreSQL 15+) NULLs ko barabar maanta "
             f"hai, to sirf ek active row ka {u} NULL ho sakta hai.",
             "Lab mein doosra active duplicate aur doosra active NULL dono 23505 se ruke, aur hataayi rows mein wahi value "
             "chali gayi. Do-index wala tareeka bhi waisa hi chala."],
            [f"WHERE {gone} IS NULL इसे partial index बनाता है: इसमें सिर्फ active rows हैं, इसलिए हटाई गई rows कोई भी "
             f"{u} दोहरा सकती हैं।",
             f"Unique index आम तौर पर कई NULL आने देता है। NULLS NOT DISTINCT (PostgreSQL 15+) NULLs को बराबर मानता है, "
             f"तो सिर्फ एक active row का {u} NULL हो सकता है।",
             "Lab में दूसरा active duplicate और दूसरा active NULL दोनों 23505 से रुके, और हटाई गई rows में वही value चली "
             "गई। दो-index वाला तरीका भी वैसा ही चला।"]),
        "sql": sql,
        "mistake": _t(f"A plain UNIQUE ({u}) on the table: it blocks a removed row from keeping an old value, and still "
                      "lets in any number of NULLs.",
                      f"Table par seedha UNIQUE ({u}): ye hataayi row ko purani value rakhne se rokta hai, aur phir bhi kitne "
                      "bhi NULL aane deta hai.",
                      f"Table पर सीधा UNIQUE ({u}): यह हटाई गई row को पुरानी value रखने से रोकता है, और फिर भी कितने भी NULL "
                      "आने देता है।"),
    }


def _partial_flag(text, tabs, flag):
    """'Only one row per owner with is_x = true', and optionally a column that is unique but may be NULL many times."""
    hm = re.search(r"\b(?:a|each|every)\s+(\w+?)\s+(?:may|can)\s+have\s+(?:many|several|multiple)\s+(\w+)", text or "", re.I)
    owner, t = (hm.group(1).lower(), hm.group(2).lower()) if hm else (None, None)
    if not t:
        t = next((n for n, c in tabs.items() if flag in c), "addresses")
    cols = tabs.get(t) or []
    key = next((c for c in cols if owner and c.lower().startswith(owner)), None) or key_col(cols, avoid=(flag,)) or \
        f"{owner or 'owner'}_id"
    sql = (f"-- one {flag} row per {key}: a partial unique index holds only the rows where it is true\n"
           f"CREATE UNIQUE INDEX {t}_one_{flag} ON {t} ({key}) WHERE {flag};")
    um = re.search(r"\b(\w+)\s+column\s+in\s+(\w+)\s+must\s+be\s+unique|(\w+)\.(\w+)\s+must\s+be\s+unique", text or "", re.I)
    nul = bool(um) and re.search(r"null", text[um.end():um.end() + 80] if um else "", re.I)
    en = [f"WHERE {flag} makes it a partial index: only the rows with {flag} = true are in it, so a second true row for "
          f"the same {key} is refused (23505), while any number of false rows go in. In the lab on PostgreSQL 16 a second "
          f"default was refused and three non-default rows went in.",
          f"To move the default, set the old row to false before setting the new one true, in one transaction, or the "
          f"second UPDATE is refused."]
    hl = [f"WHERE {flag} ise partial index banata hai: ismein sirf {flag} = true wali rows hain, to ek hi {key} ki doosri "
          f"true row ruk jaati hai (23505), aur false rows kitni bhi aa sakti hain. Lab mein PostgreSQL 16 par doosra default "
          f"ruka aur teen non-default rows chali gayin.",
          f"Default badalna ho to ek hi transaction mein pehle purani row false karo, phir nayi true; warna doosra UPDATE "
          f"ruk jaata hai."]
    hi = [f"WHERE {flag} इसे partial index बनाता है: इसमें सिर्फ {flag} = true वाली rows हैं, तो एक ही {key} की दूसरी true "
          f"row रुक जाती है (23505), और false rows कितनी भी आ सकती हैं। Lab में PostgreSQL 16 पर दूसरा default रुका और तीन "
          f"non-default rows चली गईं।",
          f"Default बदलना हो तो एक ही transaction में पहले पुरानी row false कीजिए, फिर नई true; वरना दूसरा UPDATE रुक जाता है।"]
    if nul:
        col, tab = (um.group(1), um.group(2)) if um.group(1) else (um.group(4), um.group(3))
        sql += (f"\n\n-- {col}: unique, and NULL in any number of rows (PostgreSQL's default, NULLS DISTINCT)\n"
                f"CREATE UNIQUE INDEX {tab}_{col}_key ON {tab} ({col});")
        en.append(f"A plain unique index on {tab}({col}) already lets many NULLs in, because NULLs are not equal to each other. "
                  f"In the lab three NULL {col} rows went in and a repeated value was refused. Don't add NULLS NOT DISTINCT "
                  f"here: that allows only one NULL.")
        hl.append(f"{tab}({col}) par seedha unique index pehle se kai NULL aane deta hai, kyunki NULL aapas mein barabar nahi "
                  f"maane jaate. Lab mein teen NULL {col} rows aayin aur dohraayi value ruki. Yahan NULLS NOT DISTINCT mat "
                  f"lagao: woh sirf ek NULL aane deta hai.")
        hi.append(f"{tab}({col}) पर सीधा unique index पहले से कई NULL आने देता है, क्योंकि NULL आपस में बराबर नहीं माने जाते। "
                  f"Lab में तीन NULL {col} rows आईं और दोहराई value रुकी। यहाँ NULLS NOT DISTINCT मत लगाइए: वह सिर्फ एक NULL "
                  f"आने देता है।")
    return {
        "title": _t(f"Only one {flag} row per {key}, with a partial unique index",
                    f"Har {key} ki sirf ek {flag} row: partial unique index",
                    f"हर {key} की सिर्फ एक {flag} row: partial unique index"),
        "points": _t(en, hl, hi), "sql": sql,
        "mistake": _t(f"UNIQUE ({key}, {flag}) on the whole table: it also allows only one false row per {key}.",
                      f"Poori table par UNIQUE ({key}, {flag}): isse har {key} ki sirf ek false row bhi ho paati hai.",
                      f"पूरी table पर UNIQUE ({key}, {flag}): इससे हर {key} की सिर्फ एक false row भी हो पाती है।"),
    }


# ---------------------------------------------------------------- 19. extended statistics for correlated columns
@topic("extended_statistics", [r"underestimat|overestimat|estimat|cardinality|row counts?",
                               r"independen|correlat|multipl|selectivit", r"planner|optimi[sz]er|statistics",
                               r"\bwhere\b[\s\S]{0,60}\band\b"], 3, must=(1,), only=PG)
def _stats(text, tabs, idx, eng):
    t, cols = _first_table(tabs, "", [])
    pair = re.findall(r"\b(\w+)\s*=\s*'[^']*'", text or "")
    a, b = (pair + ["city", "state"])[:2] if len(pair) >= 2 else ("city", "state")
    if not t:
        t = (re.search(r"\b(?:on|from|table)\s+([a-z_]\w*)\b(?!\s*=)", text or "", re.I) or [None, "addresses"])[1]
        if t.lower() in ("the", "a", "its", "columns", "two", "both"):
            t = "addresses"
    sql = (f"CREATE STATISTICS {t}_{a}_{b} (dependencies, mcv) ON {a}, {b} FROM {t};\n"
           f"ANALYZE {t};   -- the statistics are only filled in by ANALYZE")
    return {
        "title": _t(f"Fixing the row estimate when {a} and {b} go together", f"{a} aur {b} saath chalte hain: row estimate theek karna",
                    f"{a} और {b} साथ चलते हैं: row estimate ठीक करना"),
        "points": _t(
            [f"The planner multiplies the share of rows for {a} by the share for {b}, as if they were unrelated. When {a} "
             f"decides {b}, that shrinks the estimate many times over.",
             f"CREATE STATISTICS teaches it how the two columns go together. In the lab (100,000 rows, real answer 10,000) "
             "the estimate went from about 3,000 to about 10,000.",
             f"dependencies alone also guessed about 10,000 for a pair that never occurs (lab: 0 real rows). Adding mcv "
             "brought that guess down to 1, so the answer uses both."],
            [f"Planner {a} wali rows ke hisse ko {b} wale hisse se guna karta hai, jaise dono ka koi rishta na ho. Jab {a} "
             f"hi {b} tay karta hai, to estimate kai guna chhota ho jaata hai.",
             "CREATE STATISTICS use batata hai ki dono columns saath kaise chalte hain. Lab mein (1,00,000 rows, sahi jawab "
             "10,000) estimate lagbhag 3,000 se lagbhag 10,000 ho gaya.",
             "Sirf dependencies ne ek aisi jodi ke liye bhi lagbhag 10,000 andaza lagaya jo kabhi hoti hi nahi (lab: 0 rows). "
             "mcv jodne se woh andaza 1 ho gaya, isliye jawab mein dono hain."],
            [f"Planner {a} वाली rows के हिस्से को {b} वाले हिस्से से गुणा करता है, जैसे दोनों का कोई रिश्ता न हो। जब {a} ही "
             f"{b} तय करता है, तो estimate कई गुना छोटा हो जाता है।",
             "CREATE STATISTICS उसे बताता है कि दोनों columns साथ कैसे चलते हैं। Lab में (1,00,000 rows, सही जवाब 10,000) "
             "estimate लगभग 3,000 से लगभग 10,000 हो गया।",
             "सिर्फ dependencies ने एक ऐसी जोड़ी के लिए भी लगभग 10,000 अंदाज़ा लगाया जो कभी होती ही नहीं (lab: 0 rows)। "
             "mcv जोड़ने से वह अंदाज़ा 1 हो गया, इसलिए जवाब में दोनों हैं।"]),
        "sql": sql,
        "mistake": _t("Creating the statistics and not running ANALYZE: nothing changes until the table is analyzed again.",
                      "Statistics banana aur ANALYZE na chalana: table dobara analyze hone tak kuch nahi badalta.",
                      "Statistics बनाना और ANALYZE न चलाना: table दोबारा analyze होने तक कुछ नहीं बदलता।"),
    }


# ---------------------------------------------------------------- 20. upsert that skips unchanged rows, with xmax
@topic("upsert_if_changed", [r"on conflict", r"\bxmax\b|was_inserted|inserted or updated|which (rows )?(were )?(inserted|updated)\b.{0,40}\b(updated|inserted)",
                             r"only (execute|update|run)s?|differs?|is distinct|changed|dead tuple|bloat"], 3, only=PG)
def _upsert_if(text, tabs, idx, eng):
    t, cols = _first_table(tabs, "inventory", ["sku", "stock", "updated_at"])
    k = (re.search(r"on conflict\s*\(\s*(\w+)", text or "", re.I) or [None, cols[0]])[1]
    v = next((c for c in cols if c != k and not re.search(ROLE_TIME, c, re.I)), cols[1] if len(cols) > 1 else "value")
    ts = next((c for c in cols if c not in (k, v) and re.search(ROLE_TIME, c, re.I)), None)
    allc = [k, v] + ([ts] if ts else [])
    vals = ", ".join(["$1", "$2"] + (["now()"] if ts else []))
    sets = [f"{v} = EXCLUDED.{v}"] + ([f"{ts} = EXCLUDED.{ts}"] if ts else [])
    sql = (f"INSERT INTO {t} ({', '.join(allc)})\nVALUES ({vals})\nON CONFLICT ({k}) DO UPDATE\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"  SET {', '.join(sets)}\n  WHERE {t}.{v} IS DISTINCT FROM EXCLUDED.{v}\n"
           f"RETURNING {k}, (xmax = 0) AS was_inserted;")
    return {
        "title": _t("Upsert that skips unchanged rows, and tells insert from update",
                    "Upsert jo badli na ho to row nahi chhoota, aur insert/update batata hai",
                    "Upsert जो बिना बदली row नहीं छूता, और insert/update बताता है"),
        "points": _t(
            [f"The WHERE on DO UPDATE skips the update when {v} is the same, so no new row version is written. In the lab "
             f"the row's ctid stayed the same after a same-value upsert and changed after a real change.",
             "IS DISTINCT FROM treats NULL like a value, so NULL to a number counts as a change and NULL to NULL doesn't.",
             "xmax = 0 is true for a freshly inserted row and false for an updated one. A skipped row returns no row at all "
             "(lab: 1 row, then none, then 1 row), so the app reads 'no row' as unchanged. xmax is an internal column, not a "
             "documented API."],
            [f"DO UPDATE par WHERE {v} same hone par update chhod deta hai, to nayi row version nahi likhi jaati. Lab mein "
             "same-value upsert ke baad row ka ctid wahi raha, aur asli badlaav par badla.",
             "IS DISTINCT FROM NULL ko bhi ek value maanta hai: NULL se number badlaav hai, NULL se NULL nahi.",
             "Nayi insert hui row ke liye xmax = 0 true hai, update hui ke liye false. Chhodi gayi row koi row return nahi "
             "karti (lab: 1 row, phir koi nahi, phir 1 row), isliye app 'koi row nahi' ko 'nahi badla' samjhe. xmax ek "
             "andar ka column hai, documented API nahi."],
            [f"DO UPDATE पर WHERE {v} same होने पर update छोड़ देता है, तो नई row version नहीं लिखी जाती। Lab में same-value "
             "upsert के बाद row का ctid वही रहा, और असली बदलाव पर बदला।",
             "IS DISTINCT FROM NULL को भी एक value मानता है: NULL से number बदलाव है, NULL से NULL नहीं।",
             "नई insert हुई row के लिए xmax = 0 true है, update हुई के लिए false। छोड़ी गई row कोई row return नहीं करती "
             "(lab: 1 row, फिर कोई नहीं, फिर 1 row), इसलिए app 'कोई row नहीं' को 'नहीं बदला' समझे। xmax एक अंदर का column "
             "है, documented API नहीं।"]),
        "sql": sql,
        "mistake": _t(f"WHERE {t}.{v} <> EXCLUDED.{v}: when either side is NULL that is never true, so a change to or from "
                      "NULL is silently skipped.",
                      f"WHERE {t}.{v} <> EXCLUDED.{v}: kisi bhi taraf NULL ho to ye kabhi true nahi hota, aur NULL wala "
                      "badlaav chupchaap chhoot jaata hai.",
                      f"WHERE {t}.{v} <> EXCLUDED.{v}: किसी भी तरफ NULL हो तो यह कभी true नहीं होता, और NULL वाला बदलाव "
                      "चुपचाप छूट जाता है।"),
    }


ROLE_TIME = r"(_ts|_at|_time|time|date|_on|timestamp|_dt)$"
