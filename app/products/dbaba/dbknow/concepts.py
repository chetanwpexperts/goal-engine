"""Basic and concept questions about databases ("what is a JOIN", "group by kya hota hai", "DELETE vs TRUNCATE",
"how to delete duplicate rows in mysql"), answered from the shared concepts pack app/dbknow/core/concepts.json.

How a question is read, without AI and without fixed sentences:
1. its SHAPE: what is / kya hota hai / kya hai / X vs Y / difference between / how to / kaise / when to use / why ...
2. the CONCEPT, picked by its words: every concept lists term groups; a group counts when all its terms are in the
   question, and the most specific match wins (more and longer terms: 'left join' beats 'join', 'delete duplicate'
   beats 'duplicate').
3. what it must NOT be: a pasted query, a pasted error, a complaint about the person's own query or database ('my query is
   slow', 'this query gives an error') belongs to the query checker / the error diagnoser, never here.
Every example query in the pack was run on MariaDB and PostgreSQL (tests/practice/concepts/lab.py) and its result is kept
with it. Engine differences: the database named in the question (or shown by its words) gets its own note; otherwise
MySQL/MariaDB and PostgreSQL are both shown, briefly.
"""

import json
import math
import re
from functools import lru_cache
from pathlib import Path

PACK = Path(__file__).resolve().parent / "core" / "concepts.json"

ENGINES = {                                   # how people name each database, and how its note is labelled
    "mysql": (r"\bmy\s?sql\b|माय\s?एसक्यूएल", "MySQL"),
    "mariadb": (r"\bmaria\s?db\b", "MariaDB"),
    "postgresql": (r"\bpostgre(s|sql)?\b|\bpg\b|\bpsql\b|पोस्टग्रे", "PostgreSQL"),
    "sqlserver": (r"\bsql\s?server\b|\bmssql\b|\bt-?sql\b|\bms\s?sql\b", "SQL Server"),
    "oracle": (r"\boracle\b|\bpl/?sql\b", "Oracle"),
    "sqlite": (r"\bsqlite3?\b", "SQLite"),
}
NOTES_ONLY = {"sqlserver", "oracle", "sqlite"}   # engines whose note on a concept is labelled 'notes only' unless the concept
                                                # itself was proven on that engine (SQLite is lab-tested as a database from E1
                                                # night 4, but an older concept's SQLite note from the docs still says so)

SHAPES = [                                     # (shape, pattern) in the order they are tried
    # 'how many types of joins', 'types of keys in sql', 'join ke kitne types hote hain', 'index के प्रकार': a kinds question
    ("define", r"^(what are (the )?|list (the |all )?|name (the |all )?)?(different |main |all )?(types|kinds|categories|sorts) of\b|"
               r"\bhow many (different )?(types|kinds|sorts)\b|\b(kitne|kitni|kaun kaun se|kaunse|konse) (types?|prakar|tarah|kism)\b|"
               r"\b(types?|prakar|kism) (kitne|kitni|kaun|kya)\b|\bke (types|prakar)\b|\bkaun kaun (se|si|sa)\b|प्रकार|कौन कौन|कितन[ेी] (तरह|किस्म)"),
    ("compare", r"^which (one )?is (better|faster|safer)\b|\b(better|behtar|faster|tez)\b.*\b(ya|or)\b|बेहतर.*या|"
                r"\bsame (hai|hain|h|he|hote|hota)\b|\bsame as\b|एक ही (है|हैं)|\bmein\b.*\bya\b.*\bmein\b|में .*या.* में"),
    ("compare", r"\b(ya|or)\b.*\b(kaunsa|konsa|kaun sa|kaunsi|which)\b.*\b(better|behtar|faster|tez|sahi|accha|acha)\b"),
    ("compare", r"\b(vs\.?|versus|difference(s)? (between|in|of)|differ(ent|ence)?\b.*\b(from|and)|compared? (to|with)|"
                r"(farak|fark|farq|antar|difference) (kya|hai|h|batao|bataiye|samjhao)|(mein|me|main) (kya )?(farak|fark|farq|antar|difference)|"
                r"(farak|fark|farq|antar)\b|or\b.*\bwhich (one|is better))|अंतर|फ़र्क|फर्क|फरक|बनाम|में क्या अंतर"),
    ("howto", r"^(how (to|do i|do we|do you|can i|can we|should i|would i)|how .* (find|get|remove|delete|write|show|list|select|count)|"
              r"ways? to|best way to|query (to|for)|sql (to|for)|give me (a |the )?(query|sql)|write (a |the )?(query|sql))\b|"
              r"\b(kaise|kese|kaisey|kis tarah|kaise kare|kaise karein|kaise karte|kaise nikale|kaise nikaalein|kaise hataye|kaise likhe)\b|"
              r"कैसे|किस तरह"),
    ("define", r"^(what(\s+(is|are|'s|r)|s)|whats|define|definition of|meaning of|explain|tell me about|what do you mean by|"
               r"what does .* mean|describe|concept of|basics of|intro(duction)? to|teach me|samjhao|samjhaiye|batao)\b|"
               r"\b(kya (hota|hoti|hote|hai|h|he|hain|cheez|chiz)|kya hai|kise kehte|kisko kehte|matlab kya|ka matlab|ki definition|"
               r"kya kaam (aata|karta)|meaning)\b|\bmeans\?|क्या (होता|होती|होते|है|हैं)|किसे कहते|मतलब|समझाइए|समझाओ|बताइए"),
    ("define", r"^(what does .* (do|mean|stand for|return)|how (does|do) .* work|what happens (when|if))\b|"
               r"\b(kya (karta|karti|karte|deta|deti) (hai|h|hain))\b|क्या करता है|क्या करती है|कैसे काम करत"),
    ("why", r"^why\b|\b(kyun|kyu|kyon|kiu)\b|क्यों|क्यूँ"),
    ("when", r"^should (i|we|you|one)\b|\bshould (a|an|the|this)? ?\w+ (go|be put|be written)\b|\b(karna|karni|karne|lagana|likhna) chahiye\b|"
             r"\bchahiye kya\b"),
    ("howto", r"^can (i|we|you|one)\b|^is (it|there a way) (possible )?to\b"),
    # 'how many days between two dates': a general how-much question (never one about their own data: 'how many orders did we get')
    ("howto", r"^how (many|much)\b(?!.*\b(my|our|we|i|me|us|mera|meri|mere|hamar\w*|humar\w*|apn\w*)\b)"),
    ("define", r"^(does|do|is|are|will)\b.*\b(matter|matters|same|different|allowed|possible|a database|a language|faster|slower|"
               r"better|quicker)\b|"
               r"^(is|are) \w+( \w+)? (a|an)\b|^(is|are|does|do)\b.*\bby default\b|\b(hai|h|hain|karta hai|karti hai) kya\s*$|(है|हैं|करता है) क्या\s*$|मायने रखता"),
    ("define", r"^[\w\s-]{2,40}\b(in|on|for|with|mein|me|में) (sql|mysql|maria ?db|postgre\w*|sql server|oracle|sqlite)$"),
    ("define", r"^(what|which) (\w+ ){0,2}(data ?)?types? (should|shall|for|to use|is best|are best|is better|do i|to)\b|"   # 'what data type for X'
               r"\b(kaunsa|konsa|kaun sa|kaunsi|konsi|kaun si|kaun se)\b.*\b(data ?types?|types?)\b|\bkya (rakhe|rakhein|rakhen|rakhna)\b|"
               r"क्या (रखें|रखे|रखना)|(कौनसा|कौन सा|कौनसी|कौन सी).*(टाइप|type)"),
    ("compare", r"\b(kare|karein|karen|karu|karun|rakhe|rakhein|lagaye|lagayein) ya\b|\bya\b.*\b(kare|karein|rakhe|rakhein)\s*$"),
    ("puzzle", r"\b(gives?|returns?|shows?|giving|returning) (random|different|wrong|duplicate|extra|null|zero|0|same)\b|"
               r"\b(gives?|returns?|shows?|comes?) .*\b(twice|two times|double)\b"),
    ("task", r"^(find|remove|delete|get rid of|show|list|count|get|write|make|combine|merge|replace|join|sort|search)\b"),
    ("when", r"^when (should|to|do|would) (i|we|you|one)\b|\bkab (kare|karein|karen|karna chahiye)\b|"
             r"\b(when (to|should i|do we|do i|would you) use|where (to|should i) use|why (use|do we use|should i use|would i use|is .* used)|"
             r"what is .* used for|use of|uses of|kab use|kab (karte|karna|lagate|lagana)|kyun use|kyu use|kis liye)\b|कब (इस्तेमाल|उपयोग)|क्यों (इस्तेमाल|उपयोग)"),
    # night 13: 'when can I use X instead of Y', 'X kab safe hai', 'where does ORDER BY go', 'which alias goes in ...', 'is it ok
    # to ...', 'is X case sensitive or not': general question shapes (never a pasted query or someone's own problem: _is_work)
    ("when", r"^when (can|could|is|are|does|do|should) \w+|\bkab (safe|sahi|chalega|chalta|theek|thik)\b|कब (सुरक्षित|सही|ठीक)"),
    ("howto", r"^where (does|do|should|can|to) \w+|\bkahan (lagaye|lagayein|likhe|likhein|lagana|likhna|lagate|likhte|aata|jaata)\b|"
              r"कहाँ (लगाएँ|लिखें)"),
    ("define", r"^which (alias|aliases|columns?|tables?|condition|keyword|clause) (goes|go|should|to|do|is|are)\b|\b(kaun sa|kaunsa|konsa) (alias|column)\b"),
    ("when", r"^(is it|does it) (ok|okay|fine|bad|good|safe|wrong|better|help|matter|right)\b|\b(likhna|lagana|karna) (sahi|theek|thik) hai\b|"
             r"ठीक है क्या|चाहिए क्या"),
    # night 14: 'what makes two queries ...', 'do query kab ek jaisi hoti hain', 'null value ho to kya kare', 'NULL kahan aate
    # hain', 'alias use kar sakte hain': more general shapes (again never someone's own query: _is_work decides that first)
    ("define", r"^what makes\b|\bkahan (aate|aati|aata|jaate|jaati|hote|hoti)\b|कहाँ (आते|आती|आता|जाते|जाती|होते|होती)"),
    ("when", r"\bkab (hoti|hota|hote|deti|deta|dete|milti|milta)\b|कब .*(होती|होता|होते|देती|देता|देते|मिलती) (है|हैं)"),
    ("when", r"कब .*चाहिए"),                                             # 'X कब लगाना चाहिए' (E1 night 2)
    ("define", r"^how (does|do|is|are) .* (handle|treat|deal with|handled|treated)\b"),
    # E1 night 2: 'how does sqlite decide / pick / store ...', 'how is X stored': how a database does something, a lesson
    ("define", r"^how (does|do|is|are) .* (decides?|decided|chooses?|chosen|picks?|picked|stores?|stored|keeps?|kept|works? out|reads?)\b"),
    # E1 night 3: 'how does sqlite sort nulls', 'how does a database order / compare / treat / handle X': how it behaves, a lesson
    ("define", r"^how (does|do|is|are) (?!.*\b(my|our|mera|meri|mere|hamara|hamari)\b).* (sorts?|sorted|orders?|ordered|compares?|"
               r"compared|treats?|treated|handles?|handled|rounds?|rounded|divides?|divided)\b"),
    ("howto", r"\b(to )?kya (kare|karein|karen|karu|karun|karna chahiye)\b|क्या करें|(कर|ले|लिख) सकते (हैं|है)"),
]
# a general yes/no question ('is mysql case sensitive', 'does a foreign key create an index'): answered when its words name a
# known concept; never when it is about their own work ('should I add an index' after a query is a follow-up), and never a
# reason to call an unknown question a concept question
SHAPES.append(("compare", r"^(compare|contrast)\b|^how (does|do|is|are) .* differ\b"))
SHAPES.append(("define", r"^(name|explain|describe|outline|list|state|walk (me )?through|give an? (overview|explanation))\b|"
                         r"^(in|on|for|with) (my\s?sql|maria\s?db|postgre\w*|innodb|sql server|oracle|sqlite)\b|"
                         r"^(how|why|what|which|when|where)\b(?=(?:\s+\S+){4})(?!.*\b(i|we|my|our|me|us|here|this|it|mera|meri|mere|hamara|hamari)\b)"))
SHAPES.append(("yesno", r"^(is|are|does|do|can|could|should|will|would)\b(?!.*\b(i|we|my|our|me|us|this|these|it|its|mera|meri|hamara)\b)"))
SHAPE_RE = [(n, re.compile(p, re.I)) for n, p in SHAPES]

# a question about the person's own query, error or database is real work for the checker / diagnoser, not a concept
OWN_WORK = re.compile(
    r"\b(my|this|that|the above|our|mera|meri|mere|ye|yeh|iss|isme|ismein|upar wali) (sql )?(query|queries|statement|code|error)\b|"
    r"\b(error|errors|fail(s|ed|ing)?|failure|slow(ly|er)?|not working|doesn.?t work|isn.?t working|stuck|crash\w*|denied|refused|"
    r"time(d)? ?out|exception|warning|broken|hang(s|ing)?|nahi chal\w*|kaam nahi|atak\w*|dheem\w*|dhire)\b|"
    r"\b(sqlstate|errno|err(or)? ?code)\b|\b[0-9]{4,5}\b|एरर|त्रुटि|धीम|काम नहीं|चल नहीं|"
    r"(ये|यह|इस|इसे|इसको|मेरी|मेरा|हमारी|ऊपर वाली)\s*(sql\s*)?(क्वेरी|query|स्टेटमेंट)", re.I)
SLOW = re.compile(r"\bslow(ly|er|s)?\b|\bdheem\w*|\bdhire\b|धीम\w*|\btime(d)? ?outs?\b", re.I)   # symptoms: work only with their own thing
SLOW_TOPIC = re.compile(r"\bslow[- ]quer(y|ies)(\s+log)?\b|\bslow log\b", re.I)
OWN_THING = re.compile(r"\b(my|our|this|mera|meri|mere|hamara|hamari|humara|apna|apni|ye|yeh|iss|query|queries|"
                       r"database|databases|db|site|website|app|application|server|page|report|reports|api|system|login|dashboard)\b|"
                       r"मेरा|मेरी|मेरे|हमारा|हमारी|ये|यह|इस|क्वेरी|डेटाबेस|साइट", re.I)
# another field's file (a spreadsheet's duplicates are the office agent's work)
OTHER_FIELD = re.compile(r"\b(excel|spreadsheets?|sheets?|xlsx?|csv|vlookup|xlookup|pivot table|word file|docx|google sheets?)\b|एक्सेल|शीट", re.I)
# a question about getting a database's rows INTO a spreadsheet is a database lesson (S3), not a question about a sheet
from app.products.shared.bridge import DB_TO_SHEET
# the words that make an unknown 'what is X' a question about databases (so it is answered honestly here, not elsewhere)
DB_MARK = re.compile(r"\b(sql|mysql|maria ?db|postgre\w*|query|queries|table|tables|column|columns|rows?|database|databases|"
                     r"db|dbms|rdbms|schema|clause|keyword|statement|index(es)?|key|keys|join\w*|engine)\b|"
                     r"क्वेरी|टेबल|डेटाबेस|एसक्यूएल", re.I)
PERSONAL = re.compile(r"\b(my|mera|meri|mere|our|hamara|hamari|apna|apni|connect\w*|backup|restore|export|import|install\w*|"
                      r"size|version|password|login|user\w*|server|host|port|kitna|kitni|kitne)\b|मेरा|मेरी|हमारा", re.I)


# a general question about how databases behave, worded the way exams and docs ask it (night T1)
LESSON_LEAD = re.compile(r"^\s*(why|how|what|which|when|explain|describe|compare|contrast|name|list|outline|give|state|"
                         r"walk (me )?through|is|are|does|do|can|in (my\s?sql|maria\s?db|postgre\w*|innodb)\b)", re.I)
MINE = re.compile(r"\b(my|our|mine|this|that|these|those|the above|mera|meri|mere|hamara|hamari|ye|yeh|iss)\b", re.I)
FAIL_WORDS = re.compile(r"\b(errors?|fail(s|ed|ing)?|failure|throws?|exception|warnings?)\b", re.I)

LETTER = r"[\wऀ-ॿ]"                     # a letter, Devanagari vowel signs included (\w alone misses them)


def _plain_len(term: str) -> int:
    """How specific a term is: the length of its plain words (lookarounds and regex signs don't count; for a|b, the first)."""
    out, depth, i = [], 0, 0
    while i < len(term):
        if term.startswith("(?", i) and not term.startswith("(?:", i):
            depth, i = depth + 1, i + 2
            continue
        ch = term[i]
        if depth:
            depth += {"(": 1, ")": -1}.get(ch, 0)
        elif ch == "\\":
            i += 2
            continue
        elif ch.isalnum() or ch in " |" or "ऀ" <= ch <= "ॿ":
            out.append(ch)
        i += 1
    return len("".join(out).split("|")[0].strip())


@lru_cache(maxsize=1)
def pack() -> dict:
    data = json.loads(PACK.read_text(encoding="utf-8"))
    for c in data["concepts"]:
        c["_groups"] = [[re.compile(rf"(?<!{LETTER})" + t.replace(r"\w", LETTER) + rf"(?!{LETTER})", re.I) for t in g]
                        for g in c["terms"]]
        c["_weight"] = [sum(_plain_len(t) for t in g) + 6 * (len(g) - 1) for g in c["terms"]]
    # how common each term group is: the number of OTHER concepts whose own phrasings it also matches. A long question names
    # several things ('LAST_VALUE ... OVER (PARTITION BY ...) ... frame'); the rare, telling word decides its topic, not the
    # words every window or every engine lesson shares (night T1)
    said = [(c["id"], _clean(p)) for c in data["concepts"] for ph in c["phrasings"].values() for p in ph]
    n = len(data["concepts"])
    for c in data["concepts"]:
        c["_idf"] = [[math.log((n + 1) / (1 + len({cid for cid, p in said if rx.search(p)}))) for rx in g] for g in c["_groups"]]
    return data


def concepts() -> list[dict]:
    return pack()["concepts"]


def by_id(cid: str) -> dict | None:
    return next((c for c in concepts() if c["id"] == cid), None)


def _clean(text: str) -> str:
    t = (text or "").strip()
    t = re.sub(r"[\"“”‘’`]", " ", t)
    t = re.sub(r"[?!.,;:()]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def shape(text: str) -> str | None:
    t = _clean(text)
    for name, rx in SHAPE_RE:
        if rx.search(t):
            return name
    if len(t) >= LONG and DB_MARK.search(t) and not SCENARIO_MINE.search(t) and not SCENARIO_JOB.search(t):
        return "define"                         # 'In a query with both GROUP BY and a window function, which runs first': a
    return None                                 # long docs/exam-style question with no question word up front


SCENARIO_JOB = re.compile(r"^(check|review|fix|optimi[sz]e|improve|rewrite|write|make|create|build|design|convert|tune|audit|"
                          r"analy[sz]e|run|show|list|find|get|give me)\b|\b(create|alter|drop)\s+(table|index|view)\b|"
                          r"\bselect\b.*\bfrom\b|\b(insert into|delete from)\b|\bupdate\s+\w+\s+set\b", re.I)
SCENARIO_MINE = re.compile(r"\b(i|we|my|our|me|us|mera|meri|mere|hamara|hamari|apna|apni)\b|मेरा|मेरी|हमारा", re.I)


def engine_named(text: str) -> str | None:
    """The database the question names ('in mysql', 'postgres mein'), if any."""
    for eid, (rx, _label) in ENGINES.items():
        if re.search(rx, text or "", re.I):
            return eid
    from app.products.dbaba.dbknow import engines as E

    return E._misspelt(text or "")                    # 'postgrasql', 'mysq': the name typed with a slip


def _score(c: dict, t: str) -> int:
    best = 0
    for g, w in zip(c["_groups"], c["_weight"]):
        if all(rx.search(t) for rx in g):
            best = max(best, w)
    return best


def _score_long(c: dict, t: str, calls: str = "") -> float:
    """A long question's score for a concept: its most telling matched term group (the rarer its words across all lessons, the
    more it says), plus a little for each other group of the concept it also matches. A function the question calls
    ('LAST_VALUE(x) OVER ...', 'GROUP_CONCAT(...) fails') is what it asks about, so a group naming it counts more."""
    hit = []
    for g, idf in zip(c["_groups"], c["_idf"]):
        if all(rx.search(t) for rx in g):
            v = max(idf) + 0.3 * (sum(idf) - max(idf))
            hit.append(v * 1.3 if calls and any(rx.search(calls) for rx in g) else v)
    return max(hit) + 0.2 * (len(hit) - 1) if hit else 0


SQL_CALL = re.compile(r"\b([A-Za-z_][A-Za-z_0-9]*)\(")          # 'LAG(x)', not prose like 'Index (Filtered Index)'
NOT_CALLS = {"in", "values", "and", "or", "on", "as", "exists", "not", "from", "select", "where", "over", "using", "e", "eg", "ie",
             "a", "b", "c", "d", "and", "with"}


def _calls(text: str) -> str:
    """The functions a question calls, as words ('LAST_VALUE revenue OVER' -> 'LAST_VALUE')."""
    return " ".join(n for n in SQL_CALL.findall(text or "") if n.lower() not in NOT_CALLS)


LONG = 80                                      # a question this long is usually worded like a docs or exam question
LONG_MIN = 4.5                                 # in one, a lesson needs a word at least this telling (about 1 lesson in 20 uses it)


def _is_work(text: str) -> bool:
    """A pasted query, a pasted error, or a complaint about their own query/database: the checker's or diagnoser's job."""
    from app.products.shared.core import query_in

    if query_in(text) or re.search(r"\bselect\b[\s\S]+\bfrom\b|\b(update|delete\s+from|insert\s+into)\b\s+[`\"]?\w+[`\"]?\s+(set|where|values)\b",
                                   text or "", re.I):
        return True
    try:
        from app.products.dbaba.dbknow import reasoning

        facts = reasoning.evidence(text)
        # a question that only NAMES a setting ('what is ONLY_FULL_GROUP_BY') is a concept; a pasted message or code is work
        if facts and not all(re.fullmatch(r"[A-Za-z_]+|[A-Za-z_]+(?: [A-Za-z_]+){1,3}", f.get("proof", "")) for f in facts.values()):
            return True
    except Exception:  # noqa: BLE001
        pass
    if OTHER_FIELD.search(text or "") and not DB_TO_SHEET.search(text or ""):
        return True
    lesson = re.sub(r"'[^']*'", " ", text or "")              # a year or code inside a quoted value is no error number
    if OWN_WORK.search(text or "") and not OWN_WORK.search(lesson):
        return False
    if (LESSON_LEAD.search(lesson) and not MINE.search(lesson) and not SLOW.search(lesson)
            and not OWN_WORK.search(FAIL_WORDS.sub(" ", lesson))):
        return False                            # 'why does GROUP_CONCAT fail in PostgreSQL': how a database behaves, a lesson
    if OWN_WORK.search(text or ""):
        # 'slow' alone in a general question ('why is a big OFFSET slow', 'do indexes slow down inserts', 'how to find slow
        # queries') is a lesson; with the person's own query, database, site or app it is their problem, for the checker
        rest = SLOW_TOPIC.sub(" ", text or "")
        if OWN_WORK.search(SLOW.sub(" ", rest)) or (SLOW.search(rest) and OWN_THING.search(rest)):
            return True
        return False
    return False


ENGINE_PAIRS = {"mysql_vs_postgresql", "mysql_vs_mariadb", "sqlite_vs_mysql", "sqlite_vs_postgresql", "postgresql_vs_sqlite",
                "mariadb_vs_postgresql"}


def _names_engine(c, eng):
    """A lesson whose own phrasings name this database ('full outer join in mariadb', 'first 10 rows in sql server') is
    about it; the database's intro lesson is the exception ('sql server me index kya hai' asks about indexes)."""
    return not c["id"].endswith("_intro") and any(re.search(ENGINES[eng][0], p, re.I) for v in c.get("phrasings", {}).values() for p in v)


def match(text: str) -> dict | None:
    """{'concept': <concept>, 'shape': ..., 'engine': ...} for a basic/concept question; {'concept': None, ...} for a
    database concept question we don't know yet; None when it isn't a concept question at all."""
    if text and "\n" in text.strip() and not re.search(r"(?i)\b(?:select|insert|update|delete|create|alter|with)\b[\s\S]*?"
                                                       r"\b(?:from|into|set|table|as)\b[\s\S]*[;(=]|```|^\s*at\s|Traceback", text):
        text = re.sub(r"\s*\n\s*", " ", text.strip())          # a question wrapped over lines (no code in it): one line
    if not text or len(text) > 300 or "\n" in text.strip():
        return None
    sh = shape(text)
    if sh is None or _is_work(text):
        return None
    t = _clean(text)
    long_q = len(t) >= LONG
    calls = _calls(text)
    scored = sorted((((_score_long(c, t, calls) if long_q else _score(c, t)), c) for c in concepts()), key=lambda x: -x[0])
    top, best = scored[0]
    if top and sh == "compare":                 # 'X vs Y': a comparison concept that names both, when there is one
        pair = [(s, c) for s, c in scored if s and c.get("kind") == "compare"]
        if pair and pair[0][0] >= top * 0.6:
            top, best = pair[0]
    if top and best.get("id") in ENGINE_PAIRS:   # 'X in MySQL vs PostgreSQL': the topic's own lesson, when there is one
        topic = [(s_, c) for s_, c in scored if s_ and c.get("id") not in ENGINE_PAIRS]
        if topic and topic[0][0] >= (LONG_MIN if long_q else top * 0.6):
            top, best = topic[0]
    if long_q and top and best.get("id") in ENGINE_PAIRS:
        top = 0                                 # a long question that only names databases: its topic isn't one I know yet
    if long_q and top and top < LONG_MIN:
        top = 0                                 # only an everyday word matched ('index', 'like'): not this lesson
    eng = engine_named(text)
    if top and eng:                             # a database's own concept answers a question that names that database (E1)
        own = [(s, c) for s, c in scored if s and c.get("engine") == eng]
        if own and own[0][0] >= top * 0.6:
            top, best = own[0]
    if top and eng and sh != "compare" and best.get("engine") != eng and not _names_engine(best, eng):   # 'savepoint in sql server': the words 'sql server' alone must not pick a lesson
        bare = re.sub(ENGINES[eng][0], " ", t, flags=re.I)  # about databases in general when the rest of the question has a topic
        sc = (lambda c: _score_long(c, bare, calls)) if long_q else (lambda c: _score(c, bare))
        if not sc(best):
            alt = sorted(((sc(c), c.get("engine") == eng, c) for c in concepts()), key=lambda x: (-x[0], not x[1]))
            if alt[0][0] and (not long_q or alt[0][0] >= LONG_MIN):
                top, best = alt[0][0], alt[0][2]
    if top and sh == "task" and best.get("kind") != "howto":
        return None                             # 'list all indexes': a job on their database, not a lesson
    if top and sh == "puzzle" and PERSONAL.search(t):
        return None                             # 'my join returns duplicates': their own problem, for the checker
    if top:
        return {"concept": best, "shape": sh, "engine": eng}
    if sh in ("define", "compare", "when") and DB_MARK.search(t) and not PERSONAL.search(t):
        return {"concept": None, "shape": sh, "engine": engine_named(text)}
    return None


def nearest(text: str, k: int = 3) -> list[dict]:
    """The known concepts closest to an unknown question (shared words), for 'did you mean'."""
    words = {w for w in re.findall(r"[a-z]{3,}", _clean(text).lower())} - {"what", "the", "and", "sql", "mysql", "hai", "kya", "hota",
                                                                         "between", "difference", "how", "does", "mean", "query"}
    scored = []
    for c in concepts():
        bag = set(re.findall(r"[a-z]{3,}", (c["title"]["en"] + " " + " ".join(c["phrasings"]["en"])).lower()))
        n = len(words & bag)
        if n:
            scored.append((n, c))
    scored.sort(key=lambda x: -x[0])
    out = [c for _, c in scored[:k]]
    for cid in ("select", "join", "group_by", "index"):
        if len(out) >= k:
            break
        c = by_id(cid)
        if c and c not in out:
            out.append(c)
    return out


def _lang(text: str) -> str:
    from app.core.text import detect_language

    return {"Hindi": "hindi", "Hinglish": "hinglish"}.get(detect_language(text), "en")


LABELS = {
    "en": {"example": "Example", "result": "Result", "mistake": "Common mistake", "engines": "Database differences", "preview":
           "First look at what will change (preview)", "change": "Then the change (run it inside a transaction; keep a backup)",
           "notes": "general SQL guidance, not lab-tested on", "related": "Related", "unknown":
           "I don't have a checked answer for that concept yet, so I won't guess. I've noted the question so DBaba learns it.",
           "near": "Closest things I can explain now:", "for": "for", "lab": "run on MariaDB and PostgreSQL", "lab_sqlite": "run on SQLite",
           "lab_sqlserver": "run on SQL Server 2022"},
    "hinglish": {"example": "Example", "result": "Result", "mistake": "Aam galti", "engines": "Database ka farak", "preview":
                 "Pehle dekho kya badlega (preview)", "change": "Phir badlaav (transaction mein chalao; backup rakho)",
                 "notes": "general SQL samajh, lab mein test nahi hua:", "related": "Ye bhi dekho", "unknown":
                 "Is concept ka jaancha hua jawab abhi mere paas nahi hai, isliye andaza nahi lagaunga. Sawaal note kar liya hai taaki DBaba ise seekhe.",
                 "near": "Abhi ye samjha sakta hoon:", "for": "", "lab": "MariaDB aur PostgreSQL pe chalaya", "lab_sqlite": "SQLite pe chalaya",
                 "lab_sqlserver": "SQL Server 2022 pe chalaya"},
    "hindi": {"example": "उदाहरण", "result": "नतीजा", "mistake": "आम गलती", "engines": "डेटाबेस का फ़र्क", "preview":
              "पहले देखिए क्या बदलेगा (preview)", "change": "फिर बदलाव (transaction में चलाइए; backup रखिए)",
              "notes": "सामान्य SQL समझ, लैब में जाँचा नहीं गया:", "related": "यह भी देखें", "unknown":
              "इस concept का जाँचा हुआ जवाब अभी मेरे पास नहीं है, इसलिए अंदाज़ा नहीं लगाऊँगा। सवाल नोट कर लिया है ताकि DBaba इसे सीखे।",
              "near": "अभी ये समझा सकता हूँ:", "for": "", "lab": "MariaDB और PostgreSQL पर चलाया", "lab_sqlite": "SQLite पर चलाया",
              "lab_sqlserver": "SQL Server 2022 पर चलाया"},
}


def _sql_for(ex: dict, engine: str | None) -> list[tuple[str, str]]:
    """[(label, sql)] of the example for the named engine, or each engine's version when they differ."""
    sql = ex.get("sql") or {}
    if engine == "sqlserver" and "sqlserver" in sql:  # SQL Server's own T-SQL version (run on SQL Server in the lab)
        return [("", sql["sqlserver"])]
    if "all" in sql:
        return [("", sql["all"])]
    if set(sql) == {"sqlite"}:                        # a SQLite concept's example (E1): written in SQLite's own words
        return [("", sql["sqlite"])]
    fam = {"mysql": "mysql", "mariadb": "mysql", "postgresql": "postgresql"}.get(engine or "")
    if fam and fam in sql:
        return [("", sql[fam])]
    return [({"mysql": "MySQL / MariaDB", "postgresql": "PostgreSQL"}.get(k, k), v) for k, v in sql.items() if k != "sqlserver"]


def _rows(ex: dict, engine: str | None):
    """The stored rows of an example: SQL Server's own where it rightly answers differently and the person asked about it."""
    if engine == "sqlserver" and ex.get("sqlserver_result") is not None:
        return ex["sqlserver_result"]
    return ex.get("result")


def _ran(ex: dict, engine: str | None, L: dict) -> str:
    if set(ex.get("sql") or {}) == {"sqlite"}:
        return L["lab_sqlite"]
    return L["lab_sqlserver"] if engine == "sqlserver" else L["lab"]


def _result(rows: list, cols: list) -> str:
    if not rows:
        return "(no rows)"
    shown = [" | ".join(cols)] if cols else []
    shown += [" | ".join("NULL" if v is None else str(v) for v in r) for r in rows[:6]]
    if len(rows) > 6:
        shown.append(f"... ({len(rows)} rows)")
    return "\n".join(shown)


def answer(m: dict, text: str) -> tuple[str, list[str]]:
    """The reply (in the language asked) and up to 3 taps for related concepts."""
    lang = _lang(text)
    L = LABELS[lang]
    c = m["concept"]
    eng = m.get("engine")
    if c is None:
        near = nearest(text)
        lines = [L["unknown"], "", L["near"]] + [f"- {x['title'][lang] if lang in x['title'] else x['title']['en']}" for x in near]
        return "\n".join(lines), [x["phrasings"][lang][0] for x in near]
    title = c["title"].get(lang) or c["title"]["en"]
    out = [f"{title}", "", c["answer"][lang]]
    for ex in c.get("examples", []):
        out.append("")
        head = ex.get("label", {}).get(lang) or ex.get("label", {}).get("en") or ""
        if ex.get("preview"):
            out.append(f"{L['preview']}:")
            for lab, q in _sql_for({"sql": ex["preview"]}, eng):
                out.append((f"-- {lab}\n" if lab else "") + q)
            if ex.get("preview_result") is not None:
                out.append(f"{L['result']}:\n{_result(ex['preview_result'], ex.get('preview_columns') or [])}")
            out.append("")
            out.append(f"{L['change']}:")
        else:
            ran = _ran(ex, eng, L)
            out.append(f"{L['example']}{(' — ' + head) if head else ''} ({ran}):")
        for lab, q in _sql_for(ex, eng):
            out.append((f"-- {lab}\n" if lab else "") + q)
        if _rows(ex, eng) is not None:
            out.append(f"{L['result']}:\n{_result(_rows(ex, eng), ex.get('columns') or [])}")
        elif isinstance(ex.get("changed"), int) and ex.get("preview"):
            out.append({"en": f"Rows changed: {ex['changed']}", "hinglish": f"Badli rows: {ex['changed']}",
                        "hindi": f"बदली rows: {ex['changed']}"}[lang])
    out += ["", f"{L['mistake']}: {c['mistake'][lang]}"]
    notes = c.get("engines") or {}
    if notes:
        if eng and eng in notes:
            label = ENGINES[eng][1]
            notes_only = eng in NOTES_ONLY and eng not in c.get("proven", [])
            pre = f"{label} ({L['notes']} {label})" if notes_only and lang == "en" else (
                f"{label} ({L['notes']})" if notes_only else label)
            out += ["", f"{L['engines']} — {pre}: {notes[eng]}"]
        elif eng in NOTES_ONLY:
            out += ["", f"{L['engines']} — {ENGINES[eng][1]}: " + (
                "I have no lab-tested notes for it yet; the answer above is general SQL." if lang == "en" else
                "iske lab-tested notes abhi nahi hain; upar ka jawab general SQL hai." if lang == "hinglish" else
                "इसके लैब में जाँचे notes अभी नहीं हैं; ऊपर का जवाब सामान्य SQL है।")]
        else:
            keys = [k for k in ("mysql", "mariadb", "postgresql") if k in notes]
            if "sqlite" in c.get("proven", []) and "sqlite" in notes:
                keys = ["sqlite"] + keys                  # a SQLite concept: its own (lab-tested) note first
            if eng:
                keys = [eng] + [k for k in keys if k != eng] if eng in notes else keys
            out += ["", f"{L['engines']}:"] + [f"- {ENGINES[k][1]}: {notes[k]}" for k in keys]
    rel = [by_id(r) for r in c.get("related", [])]
    taps = [r["phrasings"][lang][0] for r in rel if r][:3]
    return "\n".join(out).strip(), taps


def card(m: dict, text: str) -> dict | None:
    """The same answer as answer(), in parts for the page: the explanation goes in the chat, the worked examples (each query
    with the rows it returned on MariaDB and PostgreSQL) and the database differences go in the side panel."""
    c = m.get("concept")
    if c is None:
        return None
    lang = _lang(text)
    L = LABELS[lang]
    eng = m.get("engine")
    exs = []
    for ex in c.get("examples", []):
        item = {"label": ex.get("label", {}).get(lang) or ex.get("label", {}).get("en") or "",
                "sql": [{"label": lab, "query": q} for lab, q in _sql_for(ex, eng)]}
        if ex.get("preview"):
            item["preview"] = {"sql": [{"label": lab, "query": q} for lab, q in _sql_for({"sql": ex["preview"]}, eng)],
                               "columns": ex.get("preview_columns") or [], "rows": ex.get("preview_result") or []}
        if _rows(ex, eng) is not None:
            item["columns"], item["rows"] = ex.get("columns") or [], _rows(ex, eng)
        elif isinstance(ex.get("changed"), int):
            item["changed"] = ex["changed"]
        exs.append(item)
    notes = c.get("engines") or {}
    keys = [k for k in ("mysql", "mariadb", "postgresql") if k in notes]
    if "sqlite" in c.get("proven", []) and "sqlite" in notes:
        keys = ["sqlite"] + keys
    if eng and eng in notes:
        keys = [eng]
    diffs = [{"engine": ENGINES[k][1], "note": notes[k]} for k in keys]
    return {"id": c["id"], "lang": lang, "title": c["title"].get(lang) or c["title"]["en"], "answer": c["answer"][lang],
            "mistake": c["mistake"][lang], "examples": exs, "engines": diffs,
            "labels": {**{k: L[k] for k in ("example", "result", "mistake", "engines", "preview", "change", "lab")},
                       **({"lab": L["lab_sqlserver"]} if eng == "sqlserver" else {}),
                       **({"lab": L["lab_sqlite"]} if exs and all(set(e.get("sql") or {}) == {"sqlite"} for e in c.get("examples", [])) else {})}}
