"""Excel formula and error lessons: the question in English, Hinglish or Hindi, the answer fitted to the person's cells.

excel_concepts.json holds each lesson: the words that pick it (cues: every group must match, none of not_cues), the
formula with slots ({crit_col}, {c1}, ...) and the answer, mistake and phrasings in three languages. Every example in it
was worked out by LibreOffice 24.2 (tests/practice/xlab.py writes the result into "lab"); a function that LibreOffice
doesn't have (XLOOKUP, TEXTSPLIT, UNIQUE) is checked against Microsoft's page and the lab runs its classic form.

  match(text)            -> the lesson, or None
  answer(text, hi)       -> (reply, lesson) or None
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

PATH = Path(__file__).with_name("excel_concepts.json")

# a message about a spreadsheet: without one of these, "rank students by marks" stays a database question
SHEET_RE = re.compile(
    r"\b(excel|eksel|xlsx|xls|spreadsheet|google sheets?|sheet\d*|workbook|formulas?|formule|function|cells?|columns?|col|rows?)\b"
    r"|एक्सेल|शीट|फॉर्मूला|सेल|कॉलम|पंक्ति"
    r"|\b[A-Z]{1,2}[1-9][0-9]{0,5}\b|\b[A-Z]{1,2}:[A-Z]{1,2}\b"
    r"|\b(v|x|h)lookup\b|\b(sumifs?|countifs?|averageifs?|maxifs|minifs|iferror|ifs|index|match|textjoin|concat(enate)?|trim|proper|"
    r"networkdays|datedif|edate|eomonth|pmt|fv|sumproduct|rank(\.eq)?|countblank|counta|unique)\b"
    r"|#(n/a|value|div|ref|name|spill|num)\b|#div/0|circular reference|conditional formatting|text to columns|remove duplicates"
    r"|\b(two|2|do|dono) dates\b|\bdates?\b.{0,25}\b(showing|shows|became|turned|ban gayi|badal)\b|\b(first|last) name\b|\bsurname\b"
    r"|दो तारीख|तारीख.{0,20}संख्या",
    re.I)

# a SQL or database message is DBaba's, even when it says "column"
DB_RE = re.compile(r"\b(sql|mysql|mariadb|postgres(ql)?|sql server|mssql|oracle|sqlite|query|queries|select\s+.+\s+from|"
                   r"database|db|table\s+\w+|join|group by|where\s+\w+\s*=)\b", re.I)
XL_STRONG = re.compile(r"\b(excel|eksel|spreadsheet|google sheets?|sheet\d*|formula|vlookup|xlookup|sumifs?|countifs?|"
                       r"iferror|conditional formatting)\b|एक्सेल|शीट|फॉर्मूला", re.I)

DB_HARD = re.compile(r"\b(sql|mysql|mariadb|postgres(ql)?|mssql|oracle|sqlite|query|queries|database|db)\b", re.I)
DB_ERROR = re.compile(r"^\s*(?:ERROR|FATAL|DETAIL|HINT):\s|\breferenced table\b|\berror\s*:?\s*\d{4,5}\b|\b\w+\.\w*Error\b|constraint failed|\bsqlite\d?\b|\bsqlstate\b|\([0-9A-Z]{5}\)|\bORA-\d{4,5}\b|\bMsg \d{3,5}\b", re.I)
NAME_JOIN = re.compile(r"\b(first|last) name\b|\bsurname\b", re.I)

DEVANAGARI = re.compile(r"[\u0900-\u097f]")


# \b treats Hindi vowel signs as non-letters, so 'जहाँ' or 'वाले' never end on a \b; this edge counts them as letters
_W = r"[\w\u0900-\u097f]"
_EDGE = rf"(?:(?<!{_W})(?={_W})|(?<={_W})(?!{_W}))"


def _rx(p: str) -> re.Pattern:
    return re.compile(re.sub(r"(?<!\\)\\b", lambda _m: _EDGE, p), re.I)


@lru_cache(maxsize=1)
def concepts() -> list[dict]:
    data = json.loads(PATH.read_text(encoding="utf-8"))
    for c in data["concepts"]:
        c["_cues"] = [_rx(p) for p in c.get("cues", [])]
        c["_not"] = [_rx(p) for p in c.get("not_cues", [])]
        c["_keys"] = [_rx(p) for p in c.get("keys", [])]
        c["_need"] = [_rx(p) for p in c.get("need", [])]
    _model.cache_clear()
    _other.cache_clear()
    return data["concepts"]


@lru_cache(maxsize=1)
def _other() -> list[str]:
    """Excel questions that aren't a formula lesson (pivot tables, charts, passwords...): when one of these is the closer
    match, no lesson is picked and the office agent answers as before."""
    data = json.loads(PATH.read_text(encoding="utf-8"))
    return [p for lst in (data.get("other") or {}).values() for p in lst]


def lang_of(text: str, hi: bool = False) -> str:
    if DEVANAGARI.search(text or ""):
        return "hindi"
    return "hinglish" if hi else "en"


def _norm(text: str) -> str:
    t = (text or "").lower()
    t = re.sub(r"\b[a-z]{1,2}[0-9]{1,6}\b", " cellref ", t)          # B2, C10: any cell
    t = re.sub(r"\b(column|col|coloumn|colum)\s+[a-z]{1,2}\b|\b[a-z]{1,2}\s+column\b", " column ", t)
    t = re.sub(r"\d+(\.\d+)?", " 9 ", t)
    return re.sub(r"\s+", " ", t).strip()


@lru_cache(maxsize=1)
def _model():
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.pipeline import FeatureUnion

    docs, owner = [], []
    for i, c in enumerate(concepts()):
        for lang, lst in c["phrasings"].items():
            for p in lst:
                docs.append(_norm(p))
                owner.append(i)
        for t in (c.get("title") or {}).values():
            docs.append(_norm(t))
            owner.append(i)
    for p in _other():
        docs.append(_norm(p))
        owner.append(-1)
    vec = FeatureUnion([("c", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True)),
                        ("w", TfidfVectorizer(analyzer="word", ngram_range=(1, 2), sublinear_tf=True, token_pattern=r"(?u)[^\s]+"))])
    mat = vec.fit_transform(docs)
    return vec, mat, owner


CUE_ALL, CUE_ONE, KEY, NOT_PENALTY, ACCEPT, OTHER_ERROR = 0.15, 0.05, 0.45, 0.45, 0.40, 0.3


def _scores(text: str) -> list[tuple[float, dict]]:
    import numpy as np

    vec, mat, owner = _model()
    q = vec.transform([_norm(text)])
    sims = (mat @ q.T).toarray().ravel() / 2.0          # two vectorisers, each unit length: back to 0..1
    best = np.zeros(len(concepts()))
    other = 0.0
    for s, i in zip(sims, owner):
        if i < 0:
            other = max(other, s)
        elif s > best[i]:
            best[i] = s
    out = []
    keyed = {c["id"] for c in concepts() if any(rx.search(text) for rx in c["_keys"])}
    if len({col for col, _ in _criteria(text)}) >= 2:
        # 'sum K when column J is Delivered and column E is Online': two conditions, so SUMIFS (or COUNTIFS for a count)
        keyed |= {c["id"] for c in concepts() if c["id"] in ("sumifs", "countifs") and c["_need"][0].search(text)}
    part = _name_part(text)
    if part:
        keyed.add(part)                                   # 'names like Anita Kumari Verma, I want Anita': the first name
    error_named = any(c.get("kind") == "error" and c["id"] in keyed for c in concepts())
    for i, c in enumerate(concepts()):
        sc = float(best[i])
        hits = [bool(rx.search(text)) for rx in c["_cues"]]
        if hits and all(hits):
            sc += CUE_ALL
        else:
            sc += CUE_ONE * sum(hits)
        own_key = c["id"] in keyed
        if own_key:
            sc += KEY
        if any(rx.search(text) for rx in c["_not"]):
            sc -= NOT_PENALTY
        elif not own_key and other >= best[i]:
            sc = min(sc, ACCEPT - 0.01)                  # closer to a non-formula Excel question: not this lesson
        if not own_key and not all(rx.search(text) for rx in c["_need"]):
            sc = min(sc, ACCEPT - 0.01)                  # a SUMIF lesson needs a word for adding up, a COUNTIF one for counting
        if c.get("kind") == "error" and error_named and not own_key:
            sc -= OTHER_ERROR                            # '#REF!' named: not the #NAME? lesson, however alike the rest reads
        out.append((sc, c))
    return out


NAME_SEQ = re.compile(r"\b((?-i:[A-Z][a-z]+)(?:\s+(?-i:[A-Z][a-z]+)){1,3})\b")


def _name_part(text: str) -> str | None:
    """An example full name and the part wanted from it: 'like Anita Kumari Verma, I just want Anita' -> first_name."""
    for m in NAME_SEQ.finditer(text or ""):
        words = m.group(1).split()
        rest = text[m.end():]
        if not re.search(r"\b(want|need|get|keep|only|just|chahiye|sirf)\b", rest, re.I):
            continue
        for w in re.findall(r"\b(?-i:[A-Z][a-z]+)\b", rest):
            if w == words[0] and w != words[-1]:
                return "first_name"
            if w == words[-1]:
                return "last_name"
    return None


def candidates(text: str) -> list[tuple[float, dict]]:
    out = [(s, c) for s, c in _scores(text or "") if s >= ACCEPT]
    ids = {c["id"]: s for s, c in out}
    # a more specific lesson beats the general one it builds on (sumifs over sumif, iferror over #DIV/0!...) when its own
    # deciding words are in the message ('two conditions', 'hide the error')
    beaten = {b for s, c in out for b in c.get("beats", []) if b in ids and any(rx.search(text or "") for rx in c["_keys"])}
    out = [(s, c) for s, c in out if c["id"] not in beaten]
    return sorted(out, key=lambda sc: -sc[0])


def match(text: str) -> dict | None:
    found = candidates(text)
    return found[0][1] if found else None


def xl_signal(text: str) -> bool:
    """Excel named, or the person's own cells (B2) or column letters (column C, in F): a spreadsheet, not a table."""
    t = text or ""
    if XL_STRONG.search(t):
        return True
    if any(m.group(1).isupper() and m.group(1).upper() not in NOT_CELL for m in CELL_RE.finditer(t)):
        return True
    return any(next(g for g in m.groups() if g).isupper() for m in COL_RE.finditer(t)) or bool(BARE_COL.search(t))


def is_sheet_question(text: str) -> bool:
    """A spreadsheet question, not a database one: a sheet word, and no SQL word unless Excel is named outright."""
    t = text or ""
    if not SHEET_RE.search(t) and not BARE_COL.search(t):
        return False
    if DB_ERROR.search(t) and not XL_STRONG.search(t):
        return False                                  # 'ERROR 1040 (HY000): Too many connections': a database error
    if XL_STRONG.search(t) or not DB_RE.search(t):
        return True
    # 'join first name and last name' is a sheet task; 'sql join on the name column' is not
    return not DB_HARD.search(t) and bool(NAME_JOIN.search(t))


# ---------------------------------------------------------------- the person's own cells, columns and values
COL_RE = re.compile(r"(?:\b(?:column|coloumn|colum|col)\b\s*[-:]?\s*((?-i:[A-Z]{1,2})|[a-z](?![\w]))(?![\w])"
                    r"|\b((?-i:[A-Z]{1,2})|[b-z])\s+(?:column|col)\b|कॉलम\s*([A-Za-z]{1,2})\b|\b([A-Za-z]{1,2})\s*कॉलम)", re.I)
CELL_RE = re.compile(r"(?<![A-Za-z0-9!$])\$?([A-Za-z]{1,2})\$?([1-9][0-9]{0,5})(?![A-Za-z0-9])")
CRIT_WORD = re.compile(r"\b(where|if|whose|when|for which|jahan|jaha|jinka|jinki|jisme|jismein|agar)\b|जहाँ|जिनका|अगर", re.I)
VALUE_AFTER = re.compile(
    r"^\s*(?:(?:is|are)\s+(?:marked|labell?ed|tagged|set to)(?:\s+as)?|marked(?:\s+as)?|is|=|==|equals?(?: to)?|says?|shows?|has|have|contains?|mein|me|में|has the value|value is|ka value|ki value)\s+"
    r"(?:(?:sirf|only|just|jo|wahi)\s+)?(?:\"([^\"]+)\"|'([^']+)'|([^\s,.?\"']+(?:\s+(?!and\b|aur\b|then\b|to\b|ka\b|ki\b|ke\b|hai\b|ho\b|है\b|or\b|kitni\b|kitne\b|baar\b|wale\b|wali\b|times\b|appears\b|only\b)[A-Za-z][^\s,.?\"']*)?))",
    re.I)
NUM_RE = re.compile(r"(\d+(?:\.\d+)?)")
SHEET_NAME_RE = re.compile(r"\b(sheet\s?\d+)\b|\bfrom\s+(?:the\s+)?['\"]?([A-Za-z][\w ]{0,20}?)['\"]?\s+sheet\b|\b(?!(?:do|dono|dusri|doosri|dusre|doosre|ek|is|us|kisi|wo|woh|ye|yeh|other|another|this|that|same|har)\s)([A-Za-z][\w]{0,20})\s+sheet\s+se\b",
                           re.I)
NOT_CELL = {"ID", "PDF", "MS", "OK", "AM", "PM"}


# 'regions are in A and amounts in F': a capital letter alone after 'in' is a column
BARE_COL = re.compile(r"\b(?:in|from)\s+((?-i:[A-HJ-Z]))(?![\w'])(?=\s+(?:and|aur|&)\b|\s*[,.?;:)]|\s*$)")


def _cols(text: str) -> list[tuple[int, str]]:
    out = []
    for m in COL_RE.finditer(text):
        out.append((m.start(), next(g for g in m.groups() if g).upper()))
    seen = {p for p, _ in out}
    out += [(m.start(), m.group(1)) for m in BARE_COL.finditer(text) if m.start() not in seen]
    return sorted(out)


def _cells(text: str) -> list[str]:
    out = []
    for m in CELL_RE.finditer(text):
        col, row = m.group(1), m.group(2)
        if col.upper() in NOT_CELL:
            continue
        if col.islower() and len(col) == 2:
            continue                                   # "in2": a word
        out.append(col.upper() + row)
    return out


def _value_after(text: str, pos: int) -> str | None:
    m = VALUE_AFTER.search(text[pos:])
    if not m:
        return None
    v = next(g for g in m.groups() if g)
    v = re.sub(r"\s+(hai|he|ho|है)$", "", v.strip(), flags=re.I)
    v = re.sub(r"^(jo|jis|jisme|jahan|wo|woh|जो|जिसमें)\s+", "", v, flags=re.I)      # 'column C mein jo Paid hai
    if re.match(r"(kitne|kitni|kitna|kaise|kya|how|what|which|कितने|कितनी|क्या)\b", v, re.I):
        return None                                    # 'column D me kitne log 60 se upar': a question, not a value
    return v or None


HEADER_VALUE = re.compile(r"\b(?:where|if|whose|jahan|jaha)\s+(?:the\s+)?([A-Za-z]+)\s+(?:is|=|equals|says|hai)\s+(?:\"([^\"]+)\"|'([^']+)'|([A-Za-z0-9][\w-]*))",
                          re.I)
LOOSE_VALUE = re.compile(r"\"([^\"]+)\"|'([^']{2,})'|\btimes\s+(\S+)\s+(?:appears|occurs|comes|is there)|\btimes\s+(?:does|do|did|is|has)\s+(\S+)\s+(?:appear|occur|come|show)|(?:kitni|kitne)\s+baar\s+(\S+)\s+(?:likha|aaya|aata|aa)|(\S+)\s+(?:kitni|kitne)\s+baar(?!\s+\S+\s+(?:likha|aaya|aata|aa)\b)"
                         r"|(\S+)\s+(?:wale|wali|wala|वाली|वाले|वाला)(?!\S)|\bonly\s+(?:for\s+)?((?-i:[A-Z])[\w-]+)|\bsirf\s+((?-i:[A-Z])[\w-]+)"
                         r"|कितनी\s+बार\s+(\S+)\s+(?:लिखा|आया)|(\S+)\s+कितनी\s+बार(?!\s+\S+\s+(?:लिखा|आया))"
                         r"|\b(?:for|in|of)\s+the\s+((?-i:[A-Z])[\w-]+)\s+(?:region|city|department|dept|branch|zone|team|area|state|store|category|product)\b"
                         r"|\b(?:for|to|by)\s+((?-i:[A-Z])[\w-]+(?:\s+(?-i:[A-Z])[\w-]+){0,2})(?=\s*[?.!,]|\s*$)|\bthe\s+((?-i:[A-Z])[\w-]+)\s+(?:entries|rows|cells|values|ones)\b", re.I)
# 'column A has salesperson names': what a column holds, not a condition on it
DESC_RE = re.compile(r"\b(?:column|col)\s+((?-i:[A-Z]{1,2}))\s+(?:has|have|holds|contains|is|mein|me)\s+(?:the\s+)?((?:[a-z]+\s+){0,2}"
                     r"(?:names?|amounts?|dates?|values?|numbers?|sales|prices?|marks|salary|salaries|totals?|quantity|quantities|qty|items?|"
                     r"products?|cities|city|regions?|status|codes?|ids?|emails?|phones?|scores?|revenue|costs?|departments?|categories|category|branch(?:es)?|zones?|teams?|stores?|states?|areas?))\b")
DESC_IN = re.compile(r"\b((?:[a-z]+\s+){0,2}(?:names?|amounts?|dates?|values?|numbers?|sales|prices?|marks|salary|salaries|totals?|"
                     r"quantity|quantities|qty|items?|products?|cities|city|regions?|status|codes?|ids?|emails?|phones?|scores?|revenue|"
                     r"costs?|departments?|categories|category|branch(?:es)?|zones?|teams?|stores?|states?|areas?))\s+(?:are\s+|is\s+)?in\s+(?:column|col)\s+((?-i:[A-Z]{1,2}))\b")
# 'regions are in A and amounts in F': the same, with the column letter alone
DESC_BARE = re.compile(r"\b((?:[a-z]+\s+){0,2}(?:names?|amounts?|dates?|values?|numbers?|sales|prices?|marks|salary|salaries|totals?|"
                       r"quantity|quantities|qty|items?|products?|cities|city|regions?|status|codes?|ids?|emails?|phones?|scores?|revenue|"
                       r"costs?|departments?|categories|category|branch(?:es)?|zones?|teams?|stores?|states?|areas?))\s+(?:are\s+|is\s+)?in\s+((?-i:[A-Z]{1,2}))(?![\w'])")
TOTAL_CELL = re.compile(r"\b(?:total|grand total|kul|sum)\s+(?:is\s+|are\s+)?(?:in|at|mein|me)\s+\$?([A-Za-z]{1,2})\$?([1-9]\d{0,5})\b|कुल\s+\$?([A-Za-z]{1,2})\$?([1-9]\d{0,5})", re.I)
MONTHS_N = re.compile(r"\b(\d{1,3})\s*(months?|mahine|mahina|महीने|महीना|years?|saal|साल)\b", re.I)
AMOUNT_WORDS = re.compile(r"\b(amounts?|sales|prices?|marks|salary|salaries|totals?|quantity|quantities|qty|revenue|costs?|scores?|values?|numbers?)$",
                          re.I)
CMP_RE = re.compile(r"(>=|<=|<>|>|<|=)\s*(-?\d+(?:\.\d+)?)")
CMP_WORDS = [(r"(?:more than|greater than|above|over|se zyada|se jyada|se adhik|से ज़्यादा|से अधिक|से ऊपर|se upar)", ">"),
             (r"(?:at least|or more|ya zyada|या ज़्यादा)", ">="), (r"(?:less than|below|under|se kam|से कम)", "<")]


def _compare(text: str) -> tuple[str, str] | None:
    """'above 90' -> ('>', '90'); '>= 40' -> ('>=', '40')."""
    m = CMP_RE.search(text)
    if m:
        return m.group(1), m.group(2)
    for w, op in CMP_WORDS:
        mm = re.search(r"(\d+(?:\.\d+)?)\s*" + w + r"|" + w + r"\s*(\d+(?:\.\d+)?)", text, re.I)
        if mm:
            return op, next(g for g in mm.groups() if g)
    return None
HI_NAMES = {"दिल्ली": "Delhi", "मुंबई": "Mumbai", "पुणे": "Pune", "पास": "Pass", "फेल": "Fail"}
STOP_VALUES = {"the", "a", "an", "column", "row", "cell", "jo", "ye", "is", "kitni", "kitne", "sirf", "only", "har", "mein", "me", "में",
               "excel", "sheet", "naam", "name", "value", "word", "shabd", "entry", "item"}
RANGE_RE = re.compile(r"(?<![A-Za-z0-9$])\$?([A-Za-z]{1,2})\$?([1-9]\d{0,5}):\$?([A-Za-z]{1,2})\$?([1-9]\d{0,5})(?![A-Za-z0-9])")


def _header_value(text: str) -> tuple[str, str] | None:
    """'where status is Paid' -> ('status', 'Paid'): a column named by its header, not its letter."""
    m = HEADER_VALUE.search(text)
    if not m or m.group(1).lower() in ("column", "col", "it", "this", "value", "cell"):
        return None
    return m.group(1), next(g for g in m.groups()[1:] if g)


def _loose_value(text: str) -> str | None:
    for m in LOOSE_VALUE.finditer(text):
        v = next(g for g in m.groups() if g)
        if v.lower() in STOP_VALUES or COL_RE.fullmatch(v):
            continue
        return HI_NAMES.get(v, v)
    return None


def _criteria(text: str) -> list[tuple[str, str]]:
    """[(column, value)] in the order written: 'where column A is Delhi and column C is Paid'."""
    pairs = []
    for m in COL_RE.finditer(text):
        letter = next(g for g in m.groups() if g).upper()
        v = _value_after(text, m.end())
        if v and not COL_RE.match(v) and not re.fullmatch(r"[A-Z]{1,2}", v):
            pairs.append((letter, v))
    return pairs


def slots(c: dict, text: str) -> tuple[dict, bool]:
    """The lesson's slots from the message; (values, used_defaults)."""
    kind = c.get("slots", "none")
    fill = dict(c.get("fill") or {})
    got = {}
    t = text or ""
    if kind in ("crit", "crit2"):
        desc = {m.group(1): m.group(2) for m in DESC_RE.finditer(t)}
        desc.update({m.group(2): m.group(1) for m in DESC_IN.finditer(t)})
        desc.update({m.group(2): m.group(1) for m in DESC_BARE.finditer(t) if m.group(2) not in desc})
        crit = [(col, v) for col, v in _criteria(t) if desc.get(col) != v and not desc.get(col, "").startswith(v)
                and not (desc.get(col) and v.lower().startswith(desc[col].lower()))]    # 'column B has sales for ...'

        cols = [col for _, col in _cols(t)]
        if desc and "val_col" in fill:
            amount = [col for col, h in desc.items() if AMOUNT_WORDS.search(h)]
            if amount:
                got["val_col"] = amount[0]
            rest = [col for col in desc if col not in amount]
            if rest and not crit:
                got["crit_col"] = rest[0]
        elif desc and not crit and len(desc) == 1:
            got["crit_col"] = next(iter(desc))
        cmp_ = None if crit else _compare(t)
        if crit:
            got["crit_col"], got["crit_val"] = crit[0]
        elif cmp_ and not _header_value(t):
            got["crit_val"] = cmp_[0] + cmp_[1]              # 'scored above 90' -> ">90"
            if len(cols) == 1 and "val_col" not in fill:
                got["crit_col"] = cols[0]
        else:
            hv = _header_value(t)
            if hv:
                got["crit_val"] = hv[1]
                got["_header"] = hv[0]
            else:
                v = _loose_value(t)
                if v:
                    got["crit_val"] = v
                    if len(cols) == 1 and "val_col" not in fill:
                        got["crit_col"] = cols[0]      # 'how many times Delhi appears in column F'
        if kind == "crit2" and not crit[1:]:
            hvs = [(m.group(1), next(g for g in m.groups()[1:] if g)) for m in re.finditer(
                r"\b([A-Za-z]+)\s+(?:is|=|equals|says)\s+(?:\"([^\"]+)\"|'([^']+)'|([A-Za-z0-9][\w-]*))", t, re.I)
                   if m.group(1).lower() not in ("column", "col", "it", "this")]
            if len(hvs) >= 2 and "crit_col" not in got:
                got["crit_val"], got["crit2_val"] = hvs[0][1], hvs[1][1]
                got["_header"], got["_header2"] = hvs[0][0], hvs[1][0]
        if kind == "crit2" and len(crit) > 1:
            got["crit2_col"], got["crit2_val"] = crit[1]
        others = [col for col in cols if col not in {p[0] for p in crit} and col != got.get("crit_col")]
        if "val_col" in got:
            pass
        elif "val_col" in fill and others:
            got["val_col"] = others[0]
        elif "val_col" in fill and not crit and len(cols) >= 2:
            got["val_col"] = cols[0]                   # 'sum column B where column A ...' with no value found
            got["crit_col"] = cols[1]
        cc, vc = got.get("crit_col", fill.get("crit_col")), got.get("val_col", fill.get("val_col"))
        if "val_col" in fill and "val_col" not in got and cc and cc == vc:
            # 'B column mein Delhi wale rows ka total': B holds the condition, so the amounts sit in another column
            got["val_col"] = "A" if cc == "Z" else chr(ord(cc[-1]) + 1) if len(cc) == 1 else "C"
            got["_guess_val"] = True
    elif kind == "lookup":
        cells = _cells(t)
        if cells:
            got["key"] = cells[0]
        m = SHEET_NAME_RE.search(t)
        if m:
            name = next(g for g in m.groups() if g).strip()
            got["sheet"] = name.replace(" ", "") if re.fullmatch(r"sheet\s?\d+", name, re.I) else (f"'{name}'" if " " in name else name)
            if got["sheet"].lower().startswith("sheet"):
                got["sheet"] = "Sheet" + got["sheet"][5:]
        n = re.search(r"\b(?:column|col)\s*(?:no\.?|number)?\s*(\d{1,2})\b|\b(\d{1,2})(?:st|nd|rd|th)\s+column\b", t, re.I)
        if n:
            got["col"] = next(g for g in n.groups() if g)
            if 2 <= int(got["col"]) <= 26:
                got["last"] = chr(64 + int(got["col"]))      # the table has to reach the column it returns
    elif kind == "if":
        cells = _cells(t) or [col + "2" for _, col in _cols(t)][:1]     # 'if column E is more than 40': E2, copied down
        if cells:
            got["c1"] = cells[0]
        m = re.search(r"(>=|<=|<>|>|<|=|\bequals?(?: to)?\b|\bis equal to\b)\s*(-?\d+(?:\.\d+)?)", t, re.I)
        words = [(r"(?:more than|greater than|above|over|se zyada|se jyada|se adhik|से ज़्यादा|से अधिक)", ">"),
                 (r"(?:at least|or more|ya zyada|या ज़्यादा)", ">="), (r"(?:less than|below|under|se kam|से कम)", "<")]
        tv = re.search(r"\b" + re.escape(cells[0]) + r"\s+(?:is|=|==|says|equals|mein|me|में|has)\s+[\"']?((?-i:[A-Z])\w*|yes|no|haan|nahi)[\"']?"
                       r"(?:\s+(?:hai|है))?\s+(?:then|to|तो|show)\b", t, re.I) if cells else None
        if m:
            got["op"], got["num"] = ("=" if m.group(1)[0].isalpha() else m.group(1)), m.group(2)
        elif tv:
            got["op"], got["num"] = "=", '"' + tv.group(1) + '"'   # 'agar C2 mein Yes hai to ...' -> C2="Yes"
        else:
            for w, op in words:
                mm = re.search(r"(\d+(?:\.\d+)?)\s*" + w + r"|" + w + r"\s*(\d+(?:\.\d+)?)", t, re.I)
                if mm:
                    got["op"], got["num"] = op, next(g for g in mm.groups() if g)
                    break
        y = re.search(r"\b(?:then|show|to|तो)\s+[\"']?([A-Za-z][\w ]{0,20}?)[\"']?\s+(?:else|otherwise|warna|nahi to|वरना|नहीं तो)\s+[\"']?([A-Za-z][\w ]{0,20}?)[\"']?(?:[.?!,]|$)",
                      t, re.I)
        if y:
            got["yes"], got["no"] = (re.sub(r"^(show|display|write|likho|dikhao)\s+", "", g.strip(), flags=re.I) for g in y.groups())
    elif kind == "pct":
        cells = _cells(t)
        if cells:
            got["c1"] = cells[0]
        m = re.search(r"(\d+(?:\.\d+)?)\s*(?:%|percent|pratishat|प्रतिशत)", t, re.I)
        if m:
            got["rate"] = m.group(1)
    elif kind == "loan" and len(_cells(t)) >= 2:
        # 'loan amount in B1, yearly interest in B2 and months in B3': the formula points at those cells
        prev, roles = 0, {}
        for m in CELL_RE.finditer(t):
            seg = t[prev:m.start()][-40:]
            prev = m.end()
            near = [(mm.end(), role) for role, rx in LOAN_ROLES if role not in roles
                    for mm in re.finditer(rx, seg, re.I)]
            if near:
                roles[max(near)[1]] = m.group(1).upper() + m.group(2)
        if {"principal", "rate"} <= roles.keys() and ("months" in roles or "years" in roles):
            got["_loan_cells"] = roles
    elif kind == "loan":
        amt = re.search(r"(\d[\d,]*(?:\.\d+)?)\s*(lakh|lac|lakhs|crore|cr|k)?\b(?!\s*(?:%|percent|years?|yrs?|saal|months?))", t, re.I)
        rate = re.search(r"(\d+(?:\.\d+)?)\s*(?:%|percent)", t, re.I)
        yrs = re.search(r"(\d+(?:\.\d+)?)\s*(?:years?|yrs?|saal|साल)", t, re.I)
        if amt:
            v = float(amt.group(1).replace(",", ""))
            unit = (amt.group(2) or "").lower()
            v *= {"lakh": 1e5, "lac": 1e5, "lakhs": 1e5, "crore": 1e7, "cr": 1e7, "k": 1e3}.get(unit, 1)
            if v >= 100:
                got["principal"] = str(int(v)) if v == int(v) else str(v)
        if rate:
            got["rate"] = rate.group(1)
        if yrs:
            got["years"] = yrs.group(1)
    elif kind == "cells":
        cells = _cells(t)
        cols = [col for _, col in _cols(t)]
        tot = TOTAL_CELL.search(t) if "c2" in fill else None
        if tot:
            # 'sales in B and total in B20': each row's cell over the one total cell, fixed with $ so it copies down
            tc, tr = [g for g in tot.groups() if g][:2]
            tc = tc.upper()
            got["c2"] = f"${tc}${tr}"
            part = [col for col in cols if f"{col}{tr}" != f"{tc}{tr}" or col != tc] or [tc]
            rest = [x for x in cells if x != tc + tr]
            got["c1"] = rest[0] if rest else part[0] + "2"
        else:
            if not cells and cols:
                cells = [col + "2" for col in cols]
            if cells:
                got["c1"] = cells[0]
            if len(cells) > 1 and "c2" in fill:
                got["c2"] = cells[1]
        if "n" in fill:
            mn = MONTHS_N.search(t)
            if mn:
                k = int(mn.group(1))
                got["n"] = str(k * 12 if re.match(r"y|s|स", mn.group(2), re.I) else k)
    elif kind == "cols":
        rng = RANGE_RE.search(t)
        cols = [col for _, col in _cols(t)] or [re.sub(r"\d+", "", x) for x in _cells(t)]
        if rng and rng.group(1).upper() == rng.group(3).upper():
            got["c1"] = rng.group(1).upper()                    # 'D2:D500': that column and those rows
            got["_rows"] = (rng.group(2), rng.group(4))
        elif cols:
            got["c1"] = cols[0]
    out = {**fill, **got, "_got": set(got)}
    used_defaults = any(k not in got for k in fill if k != "n") and not got.get("_loan_cells")
    if "c1" in out:
        out["c1col"] = re.sub(r"[$\d]", "", out["c1"])
    return out, used_defaults


LOAN_ROLES = [("rate", r"\b(interest|rate|byaj)\b|ब्याज|दर"), ("months", r"\b(months?|tenure|mahine|installments?)\b|महीने"),
              ("years", r"\b(years?|saal)\b|साल"), ("principal", r"\b(amount|loan|principal|rakam)\b|राशि|लोन")]
LOAN_CELLS = {
    "en": "={f}\n\nThe rate in {rate} is yearly, so it's divided by 12. {n} is the number of months. The loan amount has a minus so "
          "the EMI shows positive. Total paid: =EMI cell*{n}.",
    "hinglish": "={f}\n\n{rate} wala rate saal ka hai, isliye 12 se divide. {n} mahino ki ginti hai. Loan amount ke aage minus, taaki EMI "
                "positive dikhe. Kul bhugtan: =EMI cell*{n}.",
    "hindi": "={f}\n\n{rate} में दर सालाना है, इसलिए 12 से भाग। {n} महीनों की संख्या है। लोन राशि के आगे माइनस, ताकि EMI धनात्मक दिखे। "
             "कुल भुगतान: =EMI cell*{n}।"}


HEADER_NOTE = {"en": "Put your {h} column's letter in place of {col}.", "hinglish": "{col} ki jagah apne {h} column ka letter likho.",
               "hindi": "{col} की जगह अपने {h} कॉलम का अक्षर लिखें।"}


DEFAULT_NOTE = {"en": "I used example cells; change them to yours.",
                "hinglish": "Maine example cells liye hain; apne cells se badal lo.",
                "hindi": "मैंने उदाहरण के सेल लिए हैं; अपने सेल से बदल लें।"}
WATCH = {"en": "Watch out: ", "hinglish": "Dhyan do: ", "hindi": "ध्यान दें: "}


def _fmt(s: str, vals: dict) -> str:
    return re.sub(r"\{(\w+)\}", lambda m: str(vals.get(m.group(1), m.group(0))), s)


SEP_RE = re.compile(r"\bwith an?\s+(dash|hyphen|comma|slash|underscore)\b|\b(dash|hyphen|comma|slash|underscore)\s+(?:ke saath|laga\w*|se)\b", re.I)
MIN_RE = re.compile(r"\b(lowest|minimum|min|smallest|least|cheapest|sabse kam|minifs)\b|सबसे कम|न्यूनतम", re.I)


def _rows(f: str, vals: dict) -> str:
    """The lesson's example rows 2 to 100 become the person's own range."""
    if not vals.get("_rows"):
        return f
    col, (r1, r2) = re.escape(vals["c1"]), vals["_rows"]
    f = re.sub(rf"(\$?{col}\$?)2(?!\d)", lambda m: m.group(1) + r1, f)
    return re.sub(rf"(\$?{col}\$?)100(?!\d)", lambda m: m.group(1) + r2, f)


def answer(text: str, hi: bool = False, c: dict | None = None) -> tuple[str, dict] | None:
    c = c or match(text)
    if c is None:
        return None
    lang = lang_of(text, hi)
    vals, defaults = slots(c, text)
    one = {"sumifs": "sumif", "countifs": "countif"}.get(c["id"])
    if one and "crit_val" in vals["_got"] and "crit2_val" not in vals["_got"]:
        # one condition found ('sales for the North region'): SUMIFS with a made-up second one would be wrong
        c = next((x for x in concepts() if x["id"] == one), c)
        vals, defaults = slots(c, text)
    vals["f"] = _rows(_fmt(c["formula"], vals), vals)
    sep = SEP_RE.search(text or "") if c["id"] == "join_text" else None
    if sep:
        word = (sep.group(1) or sep.group(2)).lower()
        mark = {"dash": "-", "hyphen": "-", "comma": ", ", "slash": "/", "underscore": "_"}.get(word, "-")
        vals["f"] = vals["f"].replace('" "', f'"{mark}"')
        vals["_sep"] = (mark, word)
    if c["id"] == "maxifs" and MIN_RE.search(text or ""):
        vals["f"] = vals["f"].replace("MAXIFS(", "MINIFS(")
    if c.get("alt"):
        vals["alt"] = _rows(_fmt(c["alt"], vals), vals)
    body = _fmt(c["answer"].get(lang) or c["answer"]["en"], vals)
    if vals.get("_loan_cells"):
        r = vals["_loan_cells"]
        n = r["months"] if "months" in r else f"{r['years']}*12"
        vals["f"] = f"PMT({r['rate']}/12,{n},-{r['principal']})"
        body = LOAN_CELLS[lang].format(f=vals["f"], rate=r["rate"], n=n)
        vals["f"] = "=" + vals["f"]
    if vals.get("_sep"):                                   # 'with a dash': say what the "-" does, not the space
        mark, word = vals["_sep"]
        body = body.replace('The " " puts a space between them.', f'The "{mark}" goes between them.')
        body = body.replace('" " beech mein space daalta hai.', f'"{mark}" beech mein aata hai.')
        body = body.replace('" " बीच में स्पेस डालता है।', f'"{mark}" बीच में आता है।')
    mistake = _fmt(c["mistake"].get(lang) or c["mistake"]["en"], vals)
    parts = [body]
    notes = []
    for hk, ck in (("_header", "crit_col"), ("_header2", "crit2_col")):
        if vals.get(hk):
            notes.append(HEADER_NOTE[lang].format(h=vals[hk], col=vals.get(ck, "A")))
    if vals.get("_guess_val"):
        notes.append(HEADER_NOTE[lang].format(h={"hindi": "राशि"}.get(lang, "amount"), col=vals["val_col"]))
    if notes:
        parts.append(" ".join(notes))
    elif defaults and c.get("slots") not in (None, "none"):
        parts.append(DEFAULT_NOTE[lang])
    parts.append(WATCH[lang] + mistake)
    return "\n\n".join(parts), c
