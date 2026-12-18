"""The startup planner. Someone with a new business idea answers a few taps (the idea, who pays, the budget, the team, and
online or local when the kind of business doesn't settle it) and gets a one-page plan: who it's for, how it makes money,
a first version that fits the budget, the team, the budget split, the first 90 days, the numbers to watch, the
registrations (India), and what to plan for. The last tap hands the idea to the database designer.

Its pack is app/knowledge/agents/planner.json; what it knows about each kind of business is plan.json beside this file.
State lives in goal.slots["_plan"]: {step, idea, kind, word, payer, budget, team, where, hi}."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from app.core.text import detect_language
from app.domain.models import dumps, loads

STEPS = ["idea", "payer", "budget", "team", "where"]


@lru_cache(maxsize=1)
def know() -> dict:
    return json.loads((Path(__file__).with_name("plan.json")).read_text(encoding="utf-8"))


def _rx(words: list[str]) -> re.Pattern | None:
    parts = []
    for w in sorted(set(words), key=len, reverse=True):
        e = re.escape(w).replace(r"\ ", r"\s+")
        parts.append(rf"\b{e}\b" if w.isascii() else e)
    return re.compile("|".join(parts), re.I) if parts else None


@lru_cache(maxsize=1)
def _kind_rx() -> dict:
    return {k: _rx(v["words"]) for k, v in know()["kinds"].items() if v["words"]}


ORDER = ["marketplace", "food", "gym", "rental", "education", "bookings", "services", "retail", "saas"]


def kind_of(text: str) -> tuple[str, str | None]:
    """(kind, the word that named it). The kind with the most of its words wins; ties go to the more specific one."""
    best = ("general", None, 0)
    for k in ORDER:
        rx = _kind_rx().get(k)
        hits = rx.findall(text or "") if rx else []
        if len(hits) > best[2]:
            best = (k, hits[0].lower(), len(hits))
    return best[0], best[1]


# ------------------------------------------------------------------ is this someone starting something?
START = [
    re.compile(r"\b(?:start(?:ing)?|launch(?:ing)?|open(?:ing)?|begin(?:ning)?|set\s*up|setting\s+up|build(?:ing)?)\s+"
               r"(?:a|an|my|our|my\s+own|our\s+own|own|new|the)?\s*(?:\w+\s+){0,4}?"
               r"(?:business|startup|start-up|company|venture|brand|shop|store|agency|firm|kitchen|cafe|restaurant|gym|salon|"
               r"service|platform|app|institute|academy|coaching|clinic|boutique|bakery|studio|centre|center)\b", re.I),
    re.compile(r"\b(?:startup|start-up|business|app|product)\s+idea\b", re.I),
    re.compile(r"\b(?:i|we)\s+have\s+(?:an?|one|this)\s+(?:\w+\s+){0,2}idea\b", re.I),
    re.compile(r"\bidea\s+(?:for|of)\s+(?:a|an|my)\s+(?:\w+\s+){0,3}(?:business|startup|app|company|platform|service)\b", re.I),
    re.compile(r"\b(?:business|startup)\s+plan\b", re.I),
    re.compile(r"\bplan\s+(?:for\s+)?(?:my|our|a|an)\s+(?:new\s+)?(?:\w+\s+){0,2}(?:startup|business|idea|venture)\b", re.I),
    re.compile(r"\b(?:structure|roadmap)\s+(?:for\s+)?(?:my|our|a)\s+(?:new\s+)?(?:\w+\s+){0,2}(?:startup|business|idea)\b", re.I),
    re.compile(r"\b(?:shuru|start|chalu|kholna|kholni|kholne|khol|launch)\s+(?:karna|karni|karne|kar\w*|chahta|chahti|hai|h)\b", re.I),
    re.compile(r"\b(?:kaam|dhandha|dhanda|vyapar|business|startup)\s+(?:\w+\s+){0,2}(?:shuru|start|chalu)\b", re.I),
    re.compile(r"\b(?:mera|meri|mere|hamara)\s+(?:ek\s+)?(?:\w+\s+){0,2}idea\s+(?:hai|h)\b", re.I),
    re.compile(r"(?:शुरू\s*कर|खोलना|खोलनी|स्टार्टअप|बिज़नेस\s*आइडिया|बिजनेस\s*आइडिया|व्यापार\s*शुरू|बिजनेस\s*शुरू|बिज़नेस\s*शुरू|"
               r"काम\s*शुरू|आइडिया\s*है)"),
]
NOT_START = re.compile(r"\b(?:database|db|schema|tables?|query|sql|excel|spreadsheet|website\s+(?:is|down|slow)|not\s+(?:working|"
                       r"doing)|loss|nuksaan|ghaata|down|slow|error|server|mysql|postgres\w*|backup|car\s+(?:won'?t|doesn'?t)|"
                       r"engine|computer|laptop|phone)\b|डेटाबेस", re.I)
IDEAS_WANTED = re.compile(r"\b(?:which|what|kaun\s*sa|konsa|kaunsa)\s+business\b|\bbusiness\s+ideas?\s+(?:chahiye|do|batao|"
                          r"suggest|please)\b|\b(?:low|kam)\s+investment\b|\bideas?\s+(?:for|to)\s+start\b", re.I)


def is_request(text: str) -> bool:
    t = text or ""
    if not t.strip() or len(t) > 500 or NOT_START.search(t):
        return False
    return any(rx.search(t) for rx in START) or bool(IDEAS_WANTED.search(t))


# ------------------------------------------------------------------ reading the answers
def _num(s: str) -> float:
    return float(s.replace(",", ""))


def budget_of(text: str) -> str | None:
    t = (text or "").lower().replace("₹", " ").replace("लाख", " lakh").replace("हज़ार", " hazaar").replace("हजार", " hazaar")
    t = t.replace("करोड़", " crore").replace("करोड", " crore").replace("rs.", " ").replace("rs", " ").replace("inr", " ")
    if re.search(r"\b(?:no|zero|bina|koi\s+nahi)\s+(?:money|budget|paisa|paise)\b|\bzero\b", t):
        return "lt1"
    if re.search(r"(?:under|below|less\s+than|kam|se\s+kam|tak)\b.{0,12}1\s*(?:lakh|lac|l)\b|1\s*(?:lakh|lac)\s+se\s+kam", t):
        return "lt1"
    if re.search(r"(?:over|above|more\s+than|zyada|se\s+upar|se\s+zyada)\b.{0,12}25\s*(?:lakh|lac)|25\s*(?:lakh|lac)\s+se\s+zyada", t):
        return "gt25"
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:-|–|to|se)\s*(\d+(?:[.,]\d+)?)\s*(lakh|lac|l|k|thousand|hazaar|hazar|crore|cr)\b", t)
    if m:
        amount = _num(m.group(2))
        unit = m.group(3)
    else:
        m = re.search(r"(\d+(?:[.,]\d+)?)\s*(lakh|lac|l|k|thousand|hazaar|hazar|crore|cr)\b", t)
        if not m:
            m2 = re.search(r"\b(\d{4,9})\b", t.replace(",", ""))
            if not m2:
                return None
            amount, unit = float(m2.group(1)) / 100000, "lakh"
        else:
            amount, unit = _num(m.group(1)), m.group(2)
    lakh = amount * {"lakh": 1, "lac": 1, "l": 1, "k": 0.01, "thousand": 0.01, "hazaar": 0.01, "hazar": 0.01,
                     "crore": 100, "cr": 100}[unit]
    return "lt1" if lakh < 1 else "1to5" if lakh <= 5 else "5to25" if lakh <= 25 else "gt25"


def team_of(text: str) -> str | None:
    t = (text or "").lower()
    if re.search(r"\b(?:just\s+me|only\s+me|myself|alone|solo|by\s+myself|akela|akele|sirf\s+main|main\s+(?:hi|akela)|"
                 r"khud)\b|अकेला|सिर्फ\s*मैं", t):
        return "1"
    if re.search(r"more\s+than\s+10|10\s+se\s+zyada|10\+", t):
        return "big"
    m = re.search(r"\b(\d+)\s*(?:-|–|to|se)?\s*(\d+)?\s*(?:people|persons|members|log|logo|co-?founders?|friends|dost|partners?)\b", t)
    if m:
        n = int(m.group(2) or m.group(1))
        return "1" if n <= 1 else "2to3" if n <= 3 else "4to10" if n <= 10 else "big"
    if re.search(r"\b(?:co-?founder|partner|friend|dost|me and|main aur)\b", t):
        return "2to3"
    return None


def payer_of(text: str) -> str | None:
    t = (text or "").lower()
    both = re.search(r"\b(?:both|dono|b2b\s+and\s+b2c)\b|दोनों", t)
    if both:
        return "both"
    if re.search(r"\b(?:businesses|business|companies|company|offices|shops|b2b|corporates?|schools|clinics)\b|कंपनी", t):
        return "b2b"
    if re.search(r"\b(?:people|customers?|consumers?|individuals?|students?|parents|families|log|public|b2c|users?)\b|लोग", t):
        return "b2c"
    return None


def where_of(text: str) -> str | None:
    t = (text or "").lower()
    if re.search(r"\b(?:both|dono)\b|दोनों", t):
        return "both"
    if re.search(r"\bonline\b|ऑनलाइन", t):
        return "online"
    if re.search(r"\b(?:local|offline|shop|dukaan|area|city|shehar|jagah|nearby|paas)\b|लोकल|दुकान", t):
        return "local"
    return None


def clean_idea(text: str) -> str:
    """The idea in the person's own words, without 'I want to start' around it."""
    t = re.sub(r"\s+", " ", (text or "").strip()).rstrip(".?!। ")
    t = re.sub(r"^(?:hi|hello|hey|namaste)\W+", "", t, flags=re.I)
    t = re.sub(r"^(?:i|we)\s+(?:want|wanna|would\s+like|plan|am\s+planning|are\s+planning|need)\s+to\s+(?:start|launch|open|build|"
               r"set\s*up|begin)\s+", "", t, flags=re.I)
    t = re.sub(r"^(?:i|we)\s+have\s+(?:an?|one|this)\s+(?:\w+\s+)?idea\s*(?:for|of|:|-|,|about)?\s*", "", t, flags=re.I)
    t = re.sub(r"^(?:help\s+me\s+)?(?:make\s+a\s+)?(?:startup|business)\s+plan\s+(?:for\s+)?", "", t, flags=re.I)
    t = re.sub(r"^(?:mujhe|mujhko|main|hum|hamein|humein|mera|meri|mere)\s+(?:ek\s+)?", "", t, flags=re.I)
    t = re.sub(r"\s+(?:shuru|start|chalu|kholna|kholni|launch)\s+(?:karna|karni|karne|kar\w*)?\s*(?:hai|h|chahta\s+hoon|chahti\s+hoon|"
               r"chahte\s+hain)?$", "", t, flags=re.I)
    t = re.sub(r"\s+(?:ka|ki|ke)?\s*idea\s+(?:hai|h)$", "", t, flags=re.I)
    t = re.sub(r"^(?:a|an|my|our|own|my\s+own|new)\s+", "", t, flags=re.I)
    t = re.sub(r"^(?:मुझे|मैं|हम|हमें|मेरा|मेरी|मेरे)\s+(?:एक\s+)?", "", t)
    t = re.sub(r"\s+(?:शुरू|खोलना|खोलनी|चालू)\s*(?:करना|करनी|करने)?\s*(?:है|हैं|चाहता\s+हूँ|चाहती\s+हूँ)?$", "", t)
    return t[:160]


GENERIC = set("""i we me my our a an the one this new own have has got want wanna need plan planning start starting launch
idea ideas business startup start-up company venture help make please for of to about with structure roadmap
mujhe mera meri mere hum hamara apna apni apne ek naya nayi kaam dhandha shuru karna karni hai h chahta chahti hoon idea
मेरे मेरा पास एक है स्टार्टअप आइडिया बिजनेस बिज़नेस व्यापार शुरू करना मुझे अपना नया काम""".split())


def has_idea(text: str) -> bool:
    """True when the message names what the business does, beyond 'I have a startup idea'."""
    if IDEAS_WANTED.search(text or ""):
        return False
    if kind_of(text)[0] != "general":
        return True
    words = [w.strip(".,!?;:।\"'()") for w in clean_idea(text).lower().split()]
    words = [w for w in words if w and not w.isdigit()]
    return len([w for w in words if w not in GENERIC]) >= 2


# ------------------------------------------------------------------ the questions
ASK = {
    "idea": (("Happy to plan it with you. What's the idea, in a line?",
              ["Tiffin delivery", "Online store", "Coaching classes", "Salon or spa", "Gym or fitness", "Software or app"]),
             ("Chaliye, plan banate hain. Aapka idea kya hai, ek line mein?",
              ["Tiffin delivery", "Online store", "Coaching classes", "Salon ya spa", "Gym ya fitness", "Software ya app"])),
    "payer": (("Who pays you: people, businesses, or both?", ["People (customers)", "Businesses", "Both"]),
              ("Paise kaun dega: log, businesses, ya dono?", ["Log (customers)", "Businesses", "Dono"])),
    "budget": (("How much can you put in to start?", ["Under ₹1 lakh", "₹1–5 lakh", "₹5–25 lakh", "Over ₹25 lakh"]),
               ("Shuru karne ke liye kitna laga sakte ho?", ["₹1 lakh se kam", "₹1–5 lakh", "₹5–25 lakh", "₹25 lakh se zyada"])),
    "team": (("Who's working on it?", ["Just me", "2–3 people", "4–10 people", "More than 10"]),
             ("Kaam kitne log karenge?", ["Sirf main", "2–3 log", "4–10 log", "10 se zyada"])),
    "where": (("Where will you sell: online, at a local place, or both?", ["Online", "Local place", "Both"]),
              ("Kahan bechoge: online, local jagah par, ya dono?", ["Online", "Local jagah", "Dono"])),
}
NOT_SURE = re.compile(r"^\s*(?:not\s+sure|no\s+idea|don'?t\s+know|pata\s+nahi|nahi\s+pata|kuch\s+nahi|i\s+need\s+ideas?)\W*$", re.I)
AFTER = (["Change the budget", "Start a new plan"], ["Budget badlo", "Naya plan banao"])
CHANGE_BUDGET = re.compile(r"^\s*(?:change\s+the\s+budget|budget\s+badlo|budget\s+change\s+karo)\W*$", re.I)
NEW_PLAN = re.compile(r"^\s*(?:start\s+a\s+new\s+plan|new\s+plan|naya\s+plan\s+banao|naya\s+plan)\W*$", re.I)


def _hi(text: str) -> bool:
    return detect_language(text or "") in ("Hinglish", "Hindi")


def _state(goal) -> dict:
    return ((loads(goal.slots, {}) or {}).get("_plan") or {}) if goal is not None else {}


def _save(db, goal, st: dict) -> None:
    slots = loads(goal.slots, {}) or {}
    slots["_plan"] = st
    goal.slots = dumps(slots)
    goal.missing_info, goal.pending = "[]", None
    goal.intent = goal.intent or "start_business"
    db.commit()


def _fill(st: dict, text: str) -> None:
    """Take whatever this message answers, for any step still open."""
    if st.get("payer") is None:
        st["payer"] = payer_of(text) if st.get("step") == "payer" or re.search(r"\b(?:for|sell\s+to|ke\s+liye)\b", text or "", re.I) else None
    if st.get("budget") is None:
        st["budget"] = budget_of(text) if (st.get("step") == "budget" or re.search(r"lakh|lac|budget|₹|\brs\b|thousand|crore|hazaar|लाख|हज़ार|हजार|करोड़",
                                                                                     text or "", re.I)) else None
    if st.get("team") is None:
        st["team"] = team_of(text) if st.get("step") == "team" or re.search(r"\b(?:me|main|people|log|partner|friend|founder|"
                                                                          r"alone|akela)\b", text or "", re.I) else None
    if st.get("where") is None:
        st["where"] = where_of(text) if st.get("step") == "where" or re.search(r"\bonline\b", text or "", re.I) else None


def _next_step(st: dict) -> str | None:
    fixed = know()["kinds"].get(st.get("kind") or "general", {}).get("where")
    if fixed and not st.get("where"):
        st["where"] = fixed
    for s in STEPS:
        if s == "idea" and st.get("idea"):
            continue
        if s != "idea" and st.get(s):
            continue
        return s
    return None


def _ask(st: dict, hi: bool, lead: str = "") -> tuple[str, list[str]]:
    q, taps = ASK[st["step"]][1 if hi else 0]
    return (lead + q).strip(), list(taps)


def _set_idea(st: dict, text: str) -> None:
    kind, word = kind_of(text)
    st["idea"] = clean_idea(text) or (text or "").strip()[:160]
    st["kind"], st["word"] = kind, word


def turn(db, goal, text: str, hi: bool | None = None) -> tuple[str, list[str], str]:
    """One step of the planner: (reply, taps, relation)."""
    st = _state(goal)
    hi = st.get("hi") if hi is None and "hi" in st else (hi if hi is not None else _hi(text))
    if NEW_PLAN.search(text or "") or not st or (st.get("step") is None and is_request(text) and not CHANGE_BUDGET.search(text)):
        st = {"hi": bool(hi or _hi(text))}
        if has_idea(text) and not NEW_PLAN.search(text or ""):
            _set_idea(st, text)
        _fill(st, text)
    elif CHANGE_BUDGET.search(text or ""):
        st["budget"] = None
        st.pop("done", None)
    elif st.get("step") == "idea":
        if NOT_SURE.search(text or ""):
            st["step"] = "idea"
            _save(db, goal, st)
            lead = ("Koi baat nahi. Inmein se jo sabse kareeb ho wo chuno, ya apna idea ek line mein likho. "
                    if st["hi"] else "No problem. Pick the closest one, or write your own idea in a line. ")
            r, taps = _ask(st, st["hi"], lead)
            return r, taps, "agent_plan"
        _set_idea(st, text)
        _fill(st, text)
    else:
        _fill(st, text)
    hi = st["hi"]
    step = _next_step(st)
    if step is not None:
        if step == st.get("step") and step != "idea":
            lead = ("Taps mein se chuno, ya apne shabdon mein likho. " if hi
                    else "Pick a tap, or write it in your own words. ")
        else:
            lead = ""
        st["step"] = step
        _save(db, goal, st)
        if step == "idea":
            goal.title = "Startup plan"
        r, taps = _ask(st, hi, lead)
        return r, taps, "agent_plan"
    st["step"] = None
    st["done"] = True
    _save(db, goal, st)
    goal.title = ("Startup plan: " + st["idea"])[:200]
    db.commit()
    return page(st), taps_after(st), "concept"


# ------------------------------------------------------------------ the one-page plan
BUDGET_LABEL = {"lt1": ("under ₹1 lakh", "₹1 lakh se kam"), "1to5": ("₹1–5 lakh", "₹1–5 lakh"),
                "5to25": ("₹5–25 lakh", "₹5–25 lakh"), "gt25": ("over ₹25 lakh", "₹25 lakh se zyada")}
TEAM_LABEL = {"1": ("just you", "sirf aap"), "2to3": ("2–3 people", "2–3 log"), "4to10": ("4–10 people", "4–10 log"),
              "big": ("more than 10 people", "10 se zyada log")}
WHERE_LABEL = {"online": ("online", "online"), "local": ("at a local place", "local jagah par"),
               "both": ("online and at a local place", "online aur local dono")}


def lc(s: str) -> str:
    return s[:1].lower() + s[1:]
TIER = {"lt1": "lean", "1to5": "lean", "5to25": "mid", "gt25": "big"}


def _rupees(n: int) -> str:
    s = str(n)
    if len(s) <= 3:
        return "₹" + s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return "₹" + ",".join(parts + [tail])


def page(st: dict) -> str:
    K = know()["kinds"]
    k = K.get(st.get("kind") or "general", K["general"])
    hi = bool(st.get("hi"))
    i = 1 if hi else 0
    payer = st.get("payer") or "b2c"
    tier = TIER.get(st.get("budget") or "lt1", "lean")
    if st.get("budget") == "1to5" and k["first"].get("mid"):
        tier = "lean"
    lines = ["Startup plan: " + st["idea"], ""]

    def sec(en, hn, body):
        lines.append(f"{hn if hi else en}: {body}")

    where = WHERE_LABEL.get(st.get("where") or "", ("", ""))[i]
    sec("What it is", "Kya hai", (f"a {k['en']}" + (f", selling {where}" if where else "")) if not hi
        else (k["hi"] + (f", {where}" if where else "")))
    who = [k["customer"]["b2c"][i]] if payer == "b2c" else [k["customer"]["b2b"][i]] if payer == "b2b" else \
        [k["customer"]["b2c"][i], k["customer"]["b2b"][i]]
    sec("Who pays", "Kaun pay karega", " ".join(who))
    sec("Why they'd pay", "Kyun pay karenge", k["value"][i])
    sec("How it makes money", "Kamai kaise", k["money"][i])
    budget = BUDGET_LABEL[st.get("budget") or "lt1"][i]
    sec(f"First version ({budget})", f"Pehla version ({budget})", k["first"][tier][i])
    roles = [r[i] for r in k["roles"]]
    team = st.get("team") or "1"
    if team == "1":
        body = (f"aap khud {lc(roles[0])}, aur {lc(roles[1])} sambhalo; {' / '.join(lc(r) for r in roles[2:])} ke liye "
                f"freelancer ya part-time help (kaam ke hisaab se pay)." if hi else
                f"you handle {lc(roles[0])}, plus {lc(roles[1])}; get freelance or part-time help for "
                f"{' / '.join(lc(r) for r in roles[2:])} (pay per task).")
    elif team == "2to3":
        body = (f"ek insaan {lc(roles[0])}, ek {lc(roles[1])}; {lc(roles[2])} dono milke, aur hisaab ke liye "
                f"part-time CA." if hi else
                f"one person on {lc(roles[0])}, one on {lc(roles[1])}; share {lc(roles[2])}, and a part-time CA "
                f"for accounts.")
    else:
        body = ((f"har kaam ka ek owner: {', '.join(roles)}. Founder sales aur paisa dekhe." if hi else
                 f"one owner for each: {', '.join(roles)}. The founder keeps sales and money.") +
                ((" Pehle managers rakho, phir unki teams." if hi else " Hire leads first, then their teams.") if team == "big" else ""))
    sec(f"Team ({TEAM_LABEL[team][i]})", f"Team ({TEAM_LABEL[team][i]})", body)
    split = "; ".join(f"{lc(s[i])} {s[2]}% ({_rupees(s[2] * 1000)})" for s in k["split"])
    sec("Budget split, for every ₹1 lakh", "Budget, har ₹1 lakh mein", split)
    lines.append("")
    lines.append("Pehle 90 din:" if hi else "First 90 days:")
    lines.append(("- Din 1–30: " if hi else "- Days 1–30: ") + k["test"][i])
    lines.append(("- Din 31–60: pehla version taiyar karo aur pehle 10 paying customers lao." if hi
                  else "- Days 31–60: get the first version ready and win your first 10 paying customers."))
    lines.append(("- Din 61–90: customers ki baaton se sudhaar karo, daam aise rakho ki kharcha nikle, aur faisla karo: badhana "
                  "hai ya plan badalna hai." if hi else
                  "- Days 61–90: improve from what customers tell you, set prices that cover costs, and decide to grow it "
                  "or adjust the plan."))
    lines.append("")
    lines.append(("Har hafte dekho: " if hi else "Numbers to watch each week: ") + "; ".join(t[i] for t in k["track"]) + ".")
    lines.append("")
    lines.append("Registration (India):")
    reg = list(k.get("register", []))
    for r in reg:
        lines.append("- " + r[i])
    lines.append("- " + ("Shuru mein sole proprietor kaafi hai; sale chalne lage tab Udyam (MSME) registration, free hai, Aadhaar aur PAN se."
                         if hi else "Start as a sole proprietor; once sales start, get Udyam (MSME) registration, free with Aadhaar and PAN."))
    lines.append("- " + ("GST: saalana sale goods mein ₹40 lakh ya services mein ₹20 lakh se upar ho tab (kuch states mein kam). "
                         "Doosre state mein goods bechne ya zyadatar online marketplaces par bechne ke liye aksar shuru se chahiye."
                         if hi else "GST: once yearly sales cross ₹40 lakh for goods or ₹20 lakh for services (lower in some states). "
                         "Selling goods to other states, or on most online marketplaces, usually needs it from the start."))
    lines.append("- " + ("Partners ya investors aayein tab LLP ya Private Limited. Apne state ke liye CA se confirm kar lo."
                         if hi else "Move to an LLP or Private Limited when partners or investors come in. A CA can confirm what applies in your state."))
    lines.append("")
    lines.append("Pehle se socho:" if hi else "Plan for:")
    for p in k["plan_for"]:
        lines.append("- " + p[i])
    if st.get("budget") == "lt1":
        lines.append("- " + ("Budget kam hai, to har kharcha pehle 10 customers aane tak rok kar rakho." if hi
                             else "With a small budget, hold every spend that isn't needed for your first 10 customers."))
    return "\n".join(lines)


def taps_after(st: dict) -> list[str]:
    hi = bool(st.get("hi"))
    k = know()["kinds"].get(st.get("kind") or "general", {})
    word = st.get("word") if st.get("word") and str(st.get("word")).isascii() else k.get("db") or "business"
    design = f"Mere {word} idea ka database design karo" if hi else f"Design the database for my {word} idea"
    return [design] + AFTER[1 if hi else 0]


# ------------------------------------------------------------------ hooks (app/knowledge/agents/planner.json)
def _waiting(goal, text: str) -> bool:
    st = _state(goal)
    if not st:
        return False
    if st.get("done"):
        return bool(CHANGE_BUDGET.search(text or "") or NEW_PLAN.search(text or ""))
    return st.get("step") in STEPS


def _other_field(db, goal, text: str) -> bool:
    """Another agent's field: its words, or the agent itself says it wants this message."""
    from app.engine.mind import packs

    for name in packs.all_packs():
        if name == "planner":
            continue
        if packs.mentions(name, text):
            return True
        wants = packs.hook(name, "wants")
        try:
            if wants is not None and wants(db, goal, text, "new_goal", False):
                return True
        except Exception:  # noqa: BLE001 - another agent's check never breaks the plan
            continue
    return False


def holds_conversation(db, goal, text: str, any_text: bool = False):
    """The planner holds the conversation while it waits on one of its taps."""
    if any_text or goal is None or not _waiting(goal, text):
        return None
    st = _state(goal)
    if not st.get("done") and not _answers(st, text) and _other_field(db, goal, text):
        return None                                   # 'my website is down' mid-plan: let the others have it
    if re.search(r"\b(?:database|db|schema)\b|डेटाबेस", text or "", re.I):
        return None                                   # 'design the database for my idea': the database designer's
    return "planner"


def _answers(st: dict, text: str) -> bool:
    step = st.get("step")
    if step == "idea":
        return kind_of(text)[0] != "general"
    return bool({"payer": payer_of, "budget": budget_of, "team": team_of, "where": where_of}.get(step, lambda _t: None)(text))


def continue_turn(db, goal, agent, text: str):
    reply, taps, relation = turn(db, goal, text)
    return reply, taps, bool(_state(goal).get("hi")), relation


def wants_turn(db, goal, text: str, relation: str, held: bool) -> bool:
    if relation == "safety" or held:
        return False
    if is_request(text):
        return True
    return goal is not None and goal.intent == "start_business" and not _state(goal) and relation == "new_goal"


def take_turn(db, goal, text: str, turn_, visitor_id: str):
    st = _state(goal)
    if st and not NEW_PLAN.search(text or ""):
        slots = loads(goal.slots, {}) or {}
        slots.pop("_plan", None)                     # a new idea in the same chat starts a fresh plan
        goal.slots = dumps(slots)
    return turn(db, goal, text, _hi(text))
