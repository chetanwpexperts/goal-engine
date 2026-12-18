"""A database designed from a business idea ('design a database for my tiffin delivery idea'): the tables, their keys, the
rules the database keeps by itself (CHECK, UNIQUE, NOT NULL, foreign keys) and the reports the owner will want later, each
with its query, written in the words of the database they use (MySQL, MariaDB, PostgreSQL or SQL Server).

How DBaba designs, on every engine (the same fundamentals sqlschema.py reads a design by):
- ONE FACT IN ONE PLACE: a customer is a row in customers, once; an order names its customer by id, it never copies the
  name. What is inside an order is its own table (order_items), one row per item, so an order can hold any number of items.
- KEYS: every table has its own id (the PRIMARY KEY); a link is a FOREIGN KEY to that id, with the same type (BIGINT).
  MySQL and MariaDB index a foreign key by themselves; PostgreSQL and SQL Server don't, so the script adds the index.
- TYPES: money is exact (DECIMAL / NUMERIC, never FLOAT); dates are DATE / DATETIME, never text; a phone number is text
  (a number drops the leading 0); names are NVARCHAR on SQL Server so Hindi and every other script fit.
- RULES IN THE DATABASE: a status takes only its listed values (CHECK ... IN), amounts are 0 or more, a price and a
  quantity are more than 0, an end date comes on or after its start date, a phone number is used once (UNIQUE).
  On SQL Server a UNIQUE column that may be empty becomes a filtered unique index, because a SQL Server UNIQUE
  constraint lets only one row be NULL (MySQL, MariaDB and PostgreSQL let any number of rows be NULL).
- A PAYMENT FOR ONE OF TWO THINGS (a tiffin order or a monthly plan) has a nullable link to each and a CHECK that
  exactly one of them is filled in.
- REPORTS read the tables as they are: GROUP BY names every column it shows (SQL Server and PostgreSQL ask for it),
  a month is 'YYYY-MM' text, 'this month' is a range on the column (so an index on it still helps), and the first rows
  come from LIMIT or TOP by engine.
The building blocks (entities, business types, reports) live in dbknow/designs.json. Every type's script was created, filled
with rows and every report run on MySQL 8.4, MariaDB 10.11, PostgreSQL 16 and SQL Server 2022 (tests/practice/test_design.py).
"""

import json
import re
from functools import lru_cache
from pathlib import Path

KNOW = Path(__file__).resolve().parent / "dbknow" / "designs.json"
FAMILIES = {"mysql": "mysql", "mariadb": "mysql", "postgresql": "postgresql", "sqlserver": "sqlserver"}
LABEL = {"mysql": "MySQL", "mariadb": "MariaDB", "postgresql": "PostgreSQL", "sqlserver": "SQL Server"}


@lru_cache(maxsize=1)
def know() -> dict:
    return json.loads(KNOW.read_text(encoding="utf-8"))


def _rx(words) -> re.Pattern:
    parts = []
    for w in sorted(set(words), key=len, reverse=True):
        e = re.escape(w).replace(r"\ ", r"[\s-]+")
        parts.append(rf"(?<!\w){e}(?!\w)")
    return re.compile("|".join(parts), re.I)


@lru_cache(maxsize=1)
def _type_rx() -> dict:
    return {k: _rx(t["words"]) for k, t in know()["types"].items()}


@lru_cache(maxsize=1)
def _extra_rx() -> dict:
    return {k: _rx(x["words"]) for k, x in know()["extras"].items()}


# ------------------------------------------------------------------ is this a design request?
OBJ = (r"(?:database|data\s*base|db|schema|tables?|data\s+model|database\s+structure|table\s+structure|er\s*diagram|erd|"
       r"डेटाबेस|टेबल)")
VERB = (r"(?:design|make|create|build|plan|prepare|suggest|give|draw|set\s*up|setup|structure|need|want|chahiye|chaiye|"
        r"bana\w*|bnao|bna\s*do|banao|taiyar|ready|बना\w*|चाहिए)")
TARGET = r"(?:for|my|our|idea|business|startup|start-up|app|website|platform|company|shop|store|ke\s+liye|ka|ki|mere|mera|apne|के\s+लिए|मेरे)"
DESIGN_RE = [
    re.compile(rf"\b{VERB}\b.{{0,40}}?{OBJ}\b.{{0,30}}?{TARGET}", re.I),                  # design a database for my tiffin idea
    re.compile(rf"(?:^|\b)(?:{OBJ})\s+(?:design|structure|plan|schema|model)\s+(?:for|of)\b", re.I),   # db design for a gym
    re.compile(rf"\b(?:database|db|table)\s+structure\b.{{0,20}}\b(?:for|of)\b", re.I),   # database structure for my gym
    re.compile(r"\bschema\s+(?:for|of)\s+(?:my|our|an?|the)\b", re.I),                       # schema for my ecommerce store
    re.compile(r"\b(?:what|which|kaun\s*si|kaunsi|konsi|kitni)\s+tables?\b.{0,40}\b(?:need|needed|banani|bane|banegi|"
               r"(?:chahiye|chaiye)\b.{0,30}\b(?:ke\s+liye|app|business|idea|startup)|(?:for|in)\s+(?:my|our|a|an)\s+\w+|should\s+(?:my|our)\s+\w+)", re.I),
    re.compile(r"\b(?:mere|apne|hamare)\s+\w+(?:\s+\w+)?\s+(?:ke\s+liye|mein)\s+(?:kaun\s*si|kaunsi|konsi|kitni)\s+tables?\b", re.I),
    re.compile(rf"\b(?:ke\s+liye|ka|ki|के\s+लिए|का)\s+{OBJ}\s+(?:structure\s+)?(?:\w+\s+)?{VERB}", re.I),  # tiffin ke liye database bana do
    re.compile(rf"{OBJ}\s+(?:\w+\s+){{0,2}}(?:design|structure)\s+(?:karo|kar\s*do|kar\s*de|batao|bata\s*do|chahiye|do)\b", re.I),
    re.compile(rf"{OBJ}\s*(?:का|की|के)?\s*(?:डिज़ाइन|डिजाइन|ढांचा|ढाँचा|स्ट्रक्चर|प्लान|design|structure)\s*"
               r"(?:कर\s*दो|करो|कर\s*दें|कर\s*दीजिए|बताओ|बता\s*दो|बनाओ|बना\s*दो|चाहिए|दो)", re.I),   # जिम के लिए डेटाबेस डिज़ाइन कर दो
]
NOT_DESIGN = re.compile(r"\bcreate\s+table\b|\bselect\b.+\bfrom\b|\bconnect\w*\b|\bslow\b|\berror\b|\bbackup\b|\brestore\b|"
                        r"\bmigrat\w+\b|\bexport\b|\bimport\b|\bnormali[sz]\w*\b|\bwhat\s+is\b|\bkya\s+(?:hota|hoti|hai)\b|"
                        r"\bdifference\b|\bvs\.?\b|\bon\s+condition\b|\bjoin\w*\b|\b(?:write|fix|run|this|the|my|slow)\s+(?:sql\s+)?quer(?:y|ies)\b|\bhow\s+to\s+design\s+a\s+database\s*\??$", re.I)
HOWTO = re.compile(r"^\s*(?:how\s+(?:do\s+i|to|should\s+i|can\s+i)|kaise)\b", re.I)


def is_request(text: str) -> bool:
    t = text or ""
    if not t.strip() or len(t) > 400 or NOT_DESIGN.search(t):
        return False
    if not any(rx.search(t) for rx in DESIGN_RE):
        return False
    if HOWTO.search(t) and business_type(t) is None:
        return False                      # 'how do I design a database': the way of doing it, not a design for an idea
    return True


def business_type(text: str):
    """(type key, the word that named it) or None. The type with the most of its words in the text wins; ties go to the
    more specific type (a marketplace beats a shop, a gym beats a subscription app)."""
    t = text or ""
    best = None
    order = ["marketplace", "gym", "food_delivery", "rental", "education", "bookings", "services", "retail", "subscription"]
    for k in order:
        hits = _type_rx()[k].findall(t)
        if hits and (best is None or len(hits) > best[2]):
            best = (k, hits[0].lower(), len(hits))
    return (best[0], best[1]) if best else None


def extras(text: str) -> list[str]:
    return [k for k, rx in _extra_rx().items() if rx.search(text or "")]


# ------------------------------------------------------------------ the design
def _fill(s: str, v: dict) -> str:
    for k, val in v.items():
        if isinstance(val, str):
            s = s.replace("{" + k + "}", val)
    return s


def design(kind: str, text: str = "", more: list[str] | None = None) -> dict:
    """The tables (in the order they must be created) and the reports, for a business type and the idea's own words."""
    K = know()
    t = K["types"].get(kind) or K["types"]["retail"]
    blocks = list(t["blocks"])
    v = dict(t.get("vars", {}))
    if kind == "general":
        blocks = ["customers", "categories", "products", "orders", "order_items", "payments"]
        v = dict(K["types"]["retail"]["vars"])
    if t.get("with_plans") and _rx(t["with_plans"]).search(text or ""):
        blocks += [b for b in t["plan_blocks"] if b not in blocks]
        v.update(t["plan_vars"])
    for x in (more if more is not None else extras(text)):
        ex = K["extras"].get(x)
        if ex is None:
            continue
        for b in ex["blocks"]:
            table = K["entities"][b].get("table", b)
            if any(K["entities"][o].get("table", o) == table for o in blocks):
                continue
            needs = ex.get("needs", [])
            if all(any(K["entities"][o].get("table", o) == n for o in blocks) for n in needs):
                if b == "stock_movements" and v.get("items") != "products":
                    continue
                blocks.append(b)
    tables = []
    for b in blocks:
        e = K["entities"][b]
        name = e.get("table", b)
        cols, checks, uniques = [], [], []
        for c in e["cols"]:
            cname, ctype, flags = c[0], c[1], c[2:]
            if cname == "{pay_for_id}" and isinstance(v.get("pay_for"), list):
                for tbl, cid in zip(v["pay_for"], v["pay_for_id"]):
                    cols.append({"name": cid, "type": "ref:" + tbl, "req": False, "uniq": False})
                a, bb = v["pay_for_id"]
                checks.append(["one_for", f"({a} IS NOT NULL AND {bb} IS NULL) OR ({a} IS NULL AND {bb} IS NOT NULL)"])
                continue
            if cname.startswith("{inv_for") and "inv_for" not in v:
                continue
            cols.append({"name": _fill(cname, v), "type": _fill(ctype, v), "req": "req" in flags, "uniq": "uniq" in flags})
        checks += [list(x) for x in e.get("checks", [])]
        uniques += [[_fill(x, v) for x in u] for u in e.get("unique", [])]
        tables.append({"name": name, "about": e["about"], "cols": cols, "checks": checks, "unique": uniques})
    tables = _ordered(tables)
    names = {x["name"] for x in tables}
    reports = []
    for key, r in K["reports"].items():
        needs = [_fill(n, v) for n in r["needs"]]
        if not all(n in names for n in needs):
            continue
        if r.get("when"):
            pf = v.get("pay_for")
            if not (pf == r["when"]["pay_for"] or (isinstance(pf, list) and r["when"]["pay_for"] in pf)):
                continue
        cols_of = {x["name"]: {c["name"] for c in x["cols"]} for x in tables}
        if key == "project_money" and "project_id" not in cols_of.get("invoices", set()):
            continue
        reports.append({"key": key, "en": r["en"], "hi": r["hi"], "sql": _fill(r["sql"], v)})
    return {"kind": kind, "tables": tables, "reports": reports, "vars": v}


def _ordered(tables: list[dict]) -> list[dict]:
    """Each table after the tables it links to (a foreign key needs its target first)."""
    done, out, left = set(), [], list(tables)
    while left:
        for t in left:
            refs = {c["type"][4:] for c in t["cols"] if c["type"].startswith("ref:")} - {t["name"]}
            if refs <= done or not refs & {x["name"] for x in left}:
                out.append(t)
                done.add(t["name"])
                left.remove(t)
                break
        else:                                # a loop of links never happens in these blocks; keep the order given
            out += left
            break
    return out


# ------------------------------------------------------------------ the script, in one database's words
def _coltype(fam: str, c: dict) -> tuple[str, str | None, str | None]:
    """(type, default, check) for a column on one engine."""
    kind, _, arg = c["type"].partition(":")
    n = c["name"]
    money = "NUMERIC(10,2)" if fam == "postgresql" else "DECIMAL(10,2)"
    dt = {"mysql": "DATETIME", "postgresql": "TIMESTAMP", "sqlserver": "DATETIME2"}[fam]
    now = "SYSDATETIME()" if fam == "sqlserver" else "CURRENT_TIMESTAMP"
    if kind == "text":
        return (f"NVARCHAR({arg})" if fam == "sqlserver" else f"VARCHAR({arg})"), None, None
    if kind == "code":
        return f"VARCHAR({arg})", None, None
    if kind == "long":
        return ("NVARCHAR(MAX)" if fam == "sqlserver" else "TEXT"), None, None
    if kind == "money":
        return money, ("0" if c["req"] else None), f"{n} >= 0"
    if kind == "price":
        return money, None, f"{n} > 0"
    if kind == "qty":
        return "INT", ("0" if c["req"] else None), f"{n} >= 0"
    if kind == "int":
        return "INT", None, None
    if kind == "posint":
        return "INT", None, f"{n} > 0"
    if kind == "pct":
        return "DECIMAL(5,2)", None, f"{n} BETWEEN 0 AND 100"
    if kind == "rating":
        return "SMALLINT", None, f"{n} BETWEEN 1 AND 5"
    if kind == "date":
        return "DATE", None, None
    if kind == "datetime":
        return dt, None, None
    if kind == "created":
        return dt, now, None
    if kind in ("bool", "bool1"):
        on = kind == "bool1"
        if fam == "sqlserver":
            return "BIT", ("1" if on else "0"), None
        return "BOOLEAN", ("TRUE" if on else "FALSE"), None
    if kind == "status":
        vals = arg.split("|")
        size = max(20, max(len(x) for x in vals))
        return f"VARCHAR({size})", f"'{vals[0]}'", f"{n} IN (" + ", ".join(f"'{x}'" for x in vals) + ")"
    if kind == "ref":
        return "BIGINT", None, None
    raise ValueError(c["type"])


def _not_null(c: dict) -> bool:
    kind = c["type"].split(":")[0]
    return c["req"] or kind in ("created", "bool", "bool1", "status")


def ddl(d: dict, engine: str) -> str:
    fam = FAMILIES.get(engine, "mysql")
    out, after = [], []
    for t in d["tables"]:
        tn = t["name"]
        lines = []
        if fam == "mysql":
            lines.append("id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY")
        elif fam == "postgresql":
            lines.append("id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY")
        else:
            lines.append("id BIGINT IDENTITY(1,1) PRIMARY KEY")
        cons, indexed = [], set()
        for u in t["unique"]:
            indexed.add(u[0])
        for c in t["cols"]:
            typ, default, check = _coltype(fam, c)
            s = f"{c['name']} {typ}"
            if _not_null(c):
                s += " NOT NULL"
            if default is not None:
                s += f" DEFAULT {default}"
            lines.append(s)
            if check:
                cons.append(f"CONSTRAINT ck_{tn}_{c['name']} CHECK ({check})")
            if c["uniq"]:
                indexed.add(c["name"])
                if fam == "sqlserver" and not _not_null(c):   # SQL Server's UNIQUE lets only one NULL: a filtered index
                    after.append(f"CREATE UNIQUE INDEX ux_{tn}_{c['name']} ON {tn} ({c['name']}) WHERE {c['name']} IS NOT NULL;")
                else:
                    cons.append(f"CONSTRAINT uq_{tn}_{c['name']} UNIQUE ({c['name']})")
        for name, expr in t["checks"]:
            cons.append(f"CONSTRAINT ck_{tn}_{name} CHECK ({expr})")
        for u in t["unique"]:
            cons.append(f"CONSTRAINT uq_{tn}_{'_'.join(u)} UNIQUE ({', '.join(u)})")
        for c in t["cols"]:
            if c["type"].startswith("ref:"):
                target = c["type"][4:]
                cons.append(f"CONSTRAINT fk_{tn}_{c['name']} FOREIGN KEY ({c['name']}) REFERENCES {target} (id)")
                if fam != "mysql" and c["name"] not in indexed:      # MySQL / MariaDB index a foreign key by themselves
                    after.append(f"CREATE INDEX ix_{tn}_{c['name']} ON {tn} ({c['name']});")
        body = ",\n  ".join(lines + cons)
        tail = " ENGINE=InnoDB DEFAULT CHARSET=utf8mb4" if fam == "mysql" else ""
        out.append(f"CREATE TABLE {tn} (\n  {body}\n){tail};")
    return "\n\n".join(out) + ("\n\n" + "\n".join(after) if after else "") + "\n"


def drop_script(d: dict) -> str:
    return "\n".join(f"DROP TABLE IF EXISTS {t['name']};" for t in reversed(d["tables"]))


# ------------------------------------------------------------------ report queries, in one database's words
def _tok(fam: str):
    def month(x):
        return {"mysql": f"DATE_FORMAT({x}, '%Y-%m')", "postgresql": f"TO_CHAR({x}, 'YYYY-MM')",
                "sqlserver": f"CONVERT(CHAR(7), {x}, 126)"}[fam]
    today = "CAST(GETDATE() AS DATE)" if fam == "sqlserver" else "CURRENT_DATE"

    def ahead(n):
        return {"mysql": f"CURRENT_DATE + INTERVAL {n} DAY", "postgresql": f"CURRENT_DATE + {n}",
                "sqlserver": f"DATEADD(DAY, {n}, CAST(GETDATE() AS DATE))"}[fam]

    def ago(n):
        return {"mysql": f"CURRENT_DATE - INTERVAL {n} DAY", "postgresql": f"CURRENT_DATE - {n}",
                "sqlserver": f"DATEADD(DAY, -{n}, CAST(GETDATE() AS DATE))"}[fam]

    def late(x):
        return {"mysql": f"DATEDIFF(CURRENT_DATE, {x})", "postgresql": f"CURRENT_DATE - {x}",
                "sqlserver": f"DATEDIFF(DAY, {x}, CAST(GETDATE() AS DATE))"}[fam]

    def minutes(a, b):
        return {"mysql": f"TIMESTAMPDIFF(MINUTE, {a}, {b})", "postgresql": f"EXTRACT(EPOCH FROM ({b} - {a})) / 60",
                "sqlserver": f"DATEDIFF(MINUTE, {a}, {b})"}[fam]
    start = {"mysql": "CURRENT_DATE - INTERVAL (DAYOFMONTH(CURRENT_DATE) - 1) DAY",
             "postgresql": "DATE_TRUNC('month', CURRENT_DATE)",
             "sqlserver": "DATEFROMPARTS(YEAR(GETDATE()), MONTH(GETDATE()), 1)"}[fam]
    return month, today, ahead, ago, late, minutes, start


def report_sql(sql: str, engine: str) -> str:
    fam = FAMILIES.get(engine, "mysql")
    month, today, ahead, ago, late, minutes, start = _tok(fam)
    s = sql.replace("{TODAY}", today).replace("{MONTH_START}", start)
    s = s.replace("{TRUE}", "1" if fam == "sqlserver" else "TRUE")
    s = s.replace("{TOP10}", "TOP (10) " if fam == "sqlserver" else "")
    s = s.replace("{LIMIT10}", "" if fam == "sqlserver" else "\nLIMIT 10")
    s = re.sub(r"\{DAYS_AHEAD\((\d+)\)\}", lambda m: ahead(m.group(1)), s)
    s = re.sub(r"\{DAYS_AGO\((\d+)\)\}", lambda m: ago(m.group(1)), s)
    s = re.sub(r"\{DAYS_LATE\(([\w.]+)\)\}", lambda m: late(m.group(1)), s)
    s = re.sub(r"\{MINUTES\(([\w.]+),\s*([\w.]+)\)\}", lambda m: minutes(m.group(1), m.group(2)), s)
    s = re.sub(r"\{MONTH\(([^{}]+)\)\}", lambda m: month(m.group(1)), s)
    return s + ";"


# ------------------------------------------------------------------ the answer
ENGINE_TAP = {"mysql": "MySQL", "mariadb": "MariaDB", "postgresql": "PostgreSQL", "sqlserver": "SQL Server"}
EXTRA_TAP = {"expenses": ("Add expenses and profit", "Kharcha aur munafa jodo"),
             "reviews": ("Add ratings and reviews", "Rating aur reviews jodo"),
             "stock": ("Add stock tracking", "Stock tracking jodo"),
             "delivery": ("Add delivery tracking", "Delivery tracking jodo")}
SWITCH_RE = re.compile(r"^\s*(?:same\s+(?:design\s+)?(?:for|in)|(?:now\s+)?(?:for|in)|isi\s+ko|yahi)\s+(mysql|mariadb|maria\s*db|"
                       r"postgre(?:sql|s)?|sql\s*server|mssql)\b|^\s*(mysql|mariadb|postgresql|postgres|sql\s*server)\s+"
                       r"(?:mein|me|version|ke\s+liye)\b", re.I)
ADD_RE = re.compile(r"\b(?:add|also|include|plus|aur|bhi|jodo|jod\s*do|daalo|dalo)\b", re.I)


def switch_engine(text: str) -> str | None:
    m = SWITCH_RE.search(text or "")
    if not m:
        return None
    w = re.sub(r"\s+", "", (m.group(1) or m.group(2)).lower())
    return {"mysql": "mysql", "mariadb": "mariadb", "postgresql": "postgresql", "postgres": "postgresql", "postgre": "postgresql",
            "sqlserver": "sqlserver", "mssql": "sqlserver"}.get(w)


def added_extras(text: str, have: list[str]) -> list[str]:
    if not ADD_RE.search(text or ""):
        return []
    return [x for x in extras(text) if x not in have]


def _rules(d: dict, hi: bool) -> list[str]:
    cols = [c for t in d["tables"] for c in t["cols"]]
    kinds = {c["type"].split(":")[0] for c in cols}
    checks = [x for t in d["tables"] for x in t["checks"]]
    out = []
    if kinds & {"money", "price", "qty", "posint"}:
        out.append("amounts 0 ya usse zyada; price aur quantity 0 se zyada" if hi
                   else "amounts are 0 or more; prices and quantities are more than 0")
    if "status" in kinds:
        out.append("har status sirf apni list ki value leta hai (jaise pending, paid)" if hi
                   else "each status takes only its listed values (like pending, paid)")
    if any(c["uniq"] for c in cols):
        out.append("ek phone number / invoice number ek hi baar" if hi else "a phone number or invoice number is used once")
    if any("start" in e or "issued_on" in e or "promised" in e for _n, e in checks):
        out.append("end date hamesha start date ke baad ya usi din" if hi else "an end date comes on or after its start date")
    if any(n == "one_for" for n, _e in checks):
        out.append("har payment ya to ek order ka hai ya ek plan ka, dono mein se ek" if hi
                   else "each payment is for exactly one order or one plan")
    if any(t["name"] == "order_items" for t in d["tables"]):
        out.append("ek order mein ek item ek hi line par (quantity badhti hai)" if hi
                   else "an item appears once per order (its quantity goes up)")
    return out


def _links(d: dict) -> list[str]:
    out = []
    for t in d["tables"]:
        refs = [c["type"][4:] for c in t["cols"] if c["type"].startswith("ref:")]
        if refs:
            out.append(f"{t['name']} → {', '.join(dict.fromkeys(refs))}")
    return out


EXTRA_NAMES = {"expenses": ("expenses and profit", "kharcha aur munafa"), "reviews": ("reviews", "reviews"),
               "stock": ("stock", "stock"), "delivery": ("deliveries", "delivery")}


def reply(text: str, engine: str | None, hi: bool, kind: str | None = None, word: str | None = None,
          more: list[str] | None = None) -> tuple[str, dict, list[str]]:
    """(the chat answer, the design kept for follow-ups, the taps). engine None: MySQL, said so."""
    if kind is None:
        bt = business_type(text)
        kind, word = bt if bt else ("general", None)
    d = design(kind, text, more)
    eng = engine if engine in FAMILIES else "mysql"
    K = know()
    tname = K["types"].get(kind, {}).get("hi" if hi else "en") if kind != "general" else None
    if word and re.search(r"[\u0900-\u097F]", word) and kind in K["types"]:
        word = next((w for w in K["types"][kind]["words"] if re.fullmatch(r"[a-z ]+", w)), word)   # a Hinglish reply names it in Latin letters
    what = (f"aapke {word} idea" if hi else f"your {word} idea") if word else ("aapke business" if hi else "your business")
    n = len(d["tables"])
    with_ = [x for x in (more or []) if x in EXTRA_NAMES]
    if with_:
        names = [EXTRA_NAMES[x][1 if hi else 0] for x in with_]
        what += (" + " if hi else ", with ") + (", ".join(names) if not hi else " + ".join(names))
    if hi:
        head = f"{what.capitalize()} ke liye database design ({LABEL[eng]}):"
        intro = (f"Ye {tname} business ka design hai: {n} tables." if tname else f"Ye ek general business ka design hai: {n} tables.")
    else:
        head = f"Database design for {what} ({LABEL[eng]}):"
        intro = (f"This is a {tname} design with {n} tables." if tname else f"This is a general business design with {n} tables.")
    lines = [head, "", intro]
    lines += [f"- {t['name']}: {t['about'][1 if hi else 0]}" for t in d["tables"]]
    lines += ["", ("Kaun kisse juda hai (foreign keys): " if hi else "How they link (foreign keys): ") + "; ".join(_links(d)) + "."]
    rules = _rules(d, hi)
    if rules:
        lines += ["", "Database khud ye rules sambhalta hai:" if hi else "Rules the database keeps by itself:"]
        lines += [f"- {r}" for r in rules]
    lines += ["", (f"Aage chalke kaam aane wali reports ({len(d['reports'])}), har ek ki query saath mein:" if hi
                   else f"Reports you'll want later ({len(d['reports'])}), each with its query:")]
    lines += [f"{i}. {r['hi' if hi else 'en']}" for i, r in enumerate(d["reports"], 1)]
    if engine not in FAMILIES:
        lines += ["", ("Ye MySQL ke liye likha hai. Aapka database alag hai to neeche tap karo, wahi design uske shabdon mein milega."
                       if hi else "It's written for MySQL. If you use another database, tap it below for the same design in its words.")]
    lines += ["", ("Poori CREATE TABLE script aur har report ki query chat ke saath panel mein hai. Ye design MySQL, MariaDB, "
                   "PostgreSQL aur SQL Server par bana ke, data daal ke, har report chala ke test kiya gaya hai." if hi else
                   "The full CREATE TABLE script and every report query are in the panel beside the chat. This design was built, "
                   "filled with rows and every report run on MySQL, MariaDB, PostgreSQL and SQL Server.")]
    have = extras(text) if more is None else list(more)
    taps = [f"Same design for {ENGINE_TAP[e]}" for e in ("mysql", "postgresql", "sqlserver", "mariadb") if e != eng][:3]
    for x, (en, h) in EXTRA_TAP.items():
        if x in have or len(taps) >= 5:
            continue
        ex = K["extras"][x]
        tables = {t["name"] for t in d["tables"]}
        if all(t in tables for t in ex.get("needs", [])) and not all(
                K["entities"][b].get("table", b) in tables for b in ex["blocks"]):
            if x == "stock" and d["vars"].get("items") != "products":
                continue
            taps.append(h if hi else en)
    state = {"kind": kind, "word": word, "engine": eng, "extras": have, "text": text[:300]}
    return "\n".join(lines), {"design": d, "state": state}, taps


def card(title: str, d: dict, engine: str, hi: bool) -> dict:
    """The script and the report queries for the side panel (the same form as a concept's worked example)."""
    eng = engine if engine in FAMILIES else "mysql"
    reports = [{"label": r["hi" if hi else "en"], "query": report_sql(r["sql"], eng)} for r in d["reports"]]
    return {"id": "design", "lang": "hinglish" if hi else "en", "title": title,
            "answer": ("Tables, keys aur rules ek script mein; har report ki query alag." if hi
                       else "The tables, keys and rules in one script; each report's query on its own."),
            "mistake": "",
            "examples": [{"label": "Tables" if not hi else "Tables", "sql": [{"label": f"{LABEL[eng]} script", "query": ddl(d, eng)}]},
                         {"label": "Reports", "sql": reports}],
            "engines": [],
            "labels": {"example": "Script", "lab": ("MySQL, MariaDB, PostgreSQL aur SQL Server par test kiya" if hi
                                                    else "tested on MySQL, MariaDB, PostgreSQL and SQL Server"),
                       "result": "Result", "mistake": "", "engines": "", "preview": "", "change": ""}}


ASK_EN = ("Happy to design it. What does the business do, in a line? For example: tiffin delivery, a salon with bookings, "
          "an online clothing store, a coaching institute, a gym, bike rentals, or a marketplace for sellers.")
ASK_HI = ("Zaroor, design kar deta hoon. Business kya karta hai, ek line mein batao? Jaise: tiffin delivery, booking wala salon, "
          "online kapdon ka store, coaching institute, gym, bike rental, ya sellers ka marketplace.")
ASK_TAPS = {"en": ["Tiffin delivery", "Salon bookings", "Online store", "Coaching institute", "Gym"],
            "hi": ["Tiffin delivery", "Salon booking", "Online store", "Coaching institute", "Gym"]}
