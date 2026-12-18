"""Batch 4 of the advanced SQL topics: standard SQL that every database shares, with each database's own way where they
differ. Each answer is built for the person's own tables and checked by tests/practice/expert/test_expert_std.py on
MySQL 8.4, MariaDB 10.11, PostgreSQL 16 and SQL Server 2022.

Every SQL string here is text shown to the person; the app never runs it."""

import re

from app.products.dbaba.sqlexpert import _t, key_col, pick, topic

# nosec B608 throughout: SQL text shown to the person, never run by the app


def _tab(tabs, i, name, cols):
    items = list(tabs.items())
    return items[i] if len(items) > i else (name, cols)


def _other(cols, *taken):
    return next((c for c in cols if c not in taken), cols[-1])


NEXT_DAY = {"mysql": "DATE_ADD({}, INTERVAL 1 DAY)", "mariadb": "DATE_ADD({}, INTERVAL 1 DAY)",
            "postgresql": "{} + 1", "sqlserver": "DATEADD(day, 1, {})"}
TODAY = {"mysql": "CURRENT_DATE", "mariadb": "CURRENT_DATE", "postgresql": "CURRENT_DATE",
         "sqlserver": "CAST(GETDATE() AS DATE)"}
BEGIN = {"mysql": "START TRANSACTION;", "mariadb": "START TRANSACTION;", "postgresql": "BEGIN;", "sqlserver": "BEGIN TRANSACTION;"}


# ---------------------------------------------------------------- 31. NOT IN and a NULL in the list
@topic("not_in_null", [r"\bnot in\b", r"\bnull|three.valued|\b3vl\b|unknown|no rows|returns? nothing|empty result"], 2,
       must=(0,), avoid=r"\bintersect\b|\bexcept\b|\bfaster\b|\bperformance\b|which is (better|quicker)")
def _not_in(text, tabs, idx, eng):
    a, acols = _tab(tabs, 0, "all_users", ["id"])
    b, bcols = _tab(tabs, 1, "banned_users", ["user_id"])
    ak, bk = key_col(acols) or acols[0], key_col(bcols) or bcols[0]
    own = re.search(r"\bFROM\s+([A-Za-z_]\w*)\s+WHERE\s+(?:\w+\.)?([A-Za-z_]\w*)\s+NOT\s+IN\s*\(\s*SELECT\s+(?:\w+\.)?"
                    r"([A-Za-z_]\w*)\s+FROM\s+([A-Za-z_]\w*)", text or "", re.I)
    if own:   # their own NOT IN query says which table is outside and which is the list
        a, ak, bk, b = own.groups()
    sql = (f"-- returns no rows as soon as {b}.{bk} holds one NULL:\n"
           f"SELECT {ak} FROM {a} WHERE {ak} NOT IN (SELECT {bk} FROM {b});\n\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"-- safe 1: NOT EXISTS (ignores the NULL row)\n"
           f"SELECT x.{ak}\nFROM {a} AS x\nWHERE NOT EXISTS (SELECT 1 FROM {b} AS y WHERE y.{bk} = x.{ak});\n\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"-- safe 2: keep NOT IN, but leave the NULLs out of the list\n"
           f"SELECT {ak} FROM {a}\nWHERE {ak} NOT IN (SELECT {bk} FROM {b} WHERE {bk} IS NOT NULL);")  # nosec B608 - SQL text shown to the person, never run by the app
    return {
        "title": _t("NOT IN with a NULL in the list returns nothing", "List mein NULL ho to NOT IN kuch nahi deta",
                    "List में NULL हो तो NOT IN कुछ नहीं देता"),
        "points": _t(
            [f"With {a} = 1, 2, 3 and {b} = 2, NULL the first query returned no rows on all four databases in the lab.",
             f"x NOT IN (2, NULL) means x <> 2 AND x <> NULL. x <> NULL is UNKNOWN, not TRUE, so for 1 and 3 the whole "
             f"condition is UNKNOWN (TRUE AND UNKNOWN), and WHERE keeps only TRUE rows. For 2 it is FALSE.",
             "Both rewrites returned 1 and 3 on all four. So did LEFT JOIN ... WHERE the key IS NULL. IN is not hit the "
             "same way: IN (2, NULL) still found 2, because TRUE OR UNKNOWN is TRUE."],
            [f"{a} = 1, 2, 3 aur {b} = 2, NULL ke saath pehli query ne lab mein chaaron databases par ek bhi row nahi di.",
             "x NOT IN (2, NULL) ka matlab x <> 2 AND x <> NULL. x <> NULL UNKNOWN hai, TRUE nahi, to 1 aur 3 ke liye poori "
             "condition UNKNOWN banti hai, aur WHERE sirf TRUE rows rakhta hai. 2 ke liye FALSE.",
             "Dono rewrites ne chaaron par 1 aur 3 diye, LEFT JOIN ... key IS NULL ne bhi. IN par asar nahi: IN (2, NULL) ne "
             "2 dhoond liya, kyunki TRUE OR UNKNOWN = TRUE."],
            [f"{a} = 1, 2, 3 और {b} = 2, NULL के साथ पहली query ने lab में चारों databases पर एक भी row नहीं दी।",
             "x NOT IN (2, NULL) का मतलब x <> 2 AND x <> NULL है। x <> NULL UNKNOWN है, TRUE नहीं, तो 1 और 3 के लिए पूरी "
             "condition UNKNOWN बनती है, और WHERE सिर्फ़ TRUE rows रखता है। 2 के लिए FALSE।",
             "दोनों rewrites ने चारों पर 1 और 3 दिए, LEFT JOIN ... key IS NULL ने भी। IN पर असर नहीं: IN (2, NULL) ने 2 ढूँढ "
             "लिया, क्योंकि TRUE OR UNKNOWN = TRUE।"]),
        "sql": sql,
        "mistake": _t(f"Trusting NOT IN because {b}.{bk} has no NULL today: one NULL later empties the result without any "
                      f"error. NOT EXISTS stays right either way.",
                      f"Aaj {b}.{bk} mein NULL nahi, isliye NOT IN par bharosa: kal ek NULL aaya to result bina error khaali. "
                      "NOT EXISTS dono haalat mein sahi rehta hai.",
                      f"आज {b}.{bk} में NULL नहीं, इसलिए NOT IN पर भरोसा: कल एक NULL आया तो result बिना error खाली। NOT "
                      "EXISTS दोनों हालात में सही रहता है।"),
    }


# ---------------------------------------------------------------- 32. logical processing order, aliases in WHERE
ALIAS_RULE = {
    "mysql": ("MySQL 8 also takes the alias in GROUP BY and HAVING (it did in the lab); that is a MySQL extension, not standard.",
              "MySQL 8 alias ko GROUP BY aur HAVING mein bhi le leta hai (lab mein liya); ye MySQL ki apni chhoot hai, standard nahi.",
              "MySQL 8 alias को GROUP BY और HAVING में भी ले लेता है (lab में लिया); यह MySQL की अपनी छूट है, standard नहीं।"),
    "mariadb": ("MariaDB also takes the alias in GROUP BY and HAVING (it did in the lab); that is an extension, not standard.",
                "MariaDB alias ko GROUP BY aur HAVING mein bhi le leta hai (lab mein liya); ye apni chhoot hai, standard nahi.",
                "MariaDB alias को GROUP BY और HAVING में भी ले लेता है (lab में लिया); यह अपनी छूट है, standard नहीं।"),
    "postgresql": ("PostgreSQL takes the alias in GROUP BY but not in HAVING: HAVING total > 2 failed with 'column \"total\" "
                   "does not exist' in the lab.",
                   "PostgreSQL alias ko GROUP BY mein leta hai, HAVING mein nahi: lab mein HAVING total > 2 'column \"total\" "
                   "does not exist' se fail hua.",
                   "PostgreSQL alias को GROUP BY में लेता है, HAVING में नहीं: lab में HAVING total > 2 'column \"total\" does "
                   "not exist' से fail हुआ।"),
    "sqlserver": ("SQL Server follows the standard strictly: the alias failed in GROUP BY and HAVING too (error 207, Invalid "
                  "column name) and worked only in ORDER BY.",
                  "SQL Server standard ko sakhti se maanta hai: alias GROUP BY aur HAVING mein bhi fail hua (error 207, Invalid "
                  "column name), sirf ORDER BY mein chala.",
                  "SQL Server standard को सख़्ती से मानता है: alias GROUP BY और HAVING में भी fail हुआ (error 207, Invalid "
                  "column name), सिर्फ़ ORDER BY में चला।"),
}
WHERE_ERR = {"mysql": "error 1054 (Unknown column)", "mariadb": "error 1054 (Unknown column)",
             "postgresql": "'column does not exist'", "sqlserver": "error 207 (Invalid column name)"}


@topic("logical_order", [r"logical (query )?(processing )?order|processing order|order of (execution|evaluation)|"
                         r"(what|which) order\b.{0,40}\b(process|run|execut|evaluat)|"
                         r"written order|execution order|evaluat\w+ order",
                         r"alias\w*\b.{0,60}\b(where|having)\b|(where|having)\b.{0,60}\balias|"
                         r"can'?t (use|reference) .{0,30}alias"], 1)
def _logical(text, tabs, idx, eng):
    t, cols = _tab(tabs, 0, "orders", ["category", "price"])
    num = pick(cols, "num") or cols[-1]
    grp = _other(cols, num)
    sql = (f"-- the alias doesn't exist yet when WHERE runs:\n"
           f"SELECT {num} * 2 AS doubled FROM {t} WHERE doubled > 100;   -- fails\n\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"-- name it one level down, then filter on it:\n"
           f"SELECT doubled\nFROM (SELECT {num} * 2 AS doubled FROM {t}) AS d\nWHERE doubled > 100;\n\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"-- in HAVING, repeat the expression (works on all four):\n"
           f"SELECT {grp}, SUM({num}) AS total\nFROM {t}\nGROUP BY {grp}\nHAVING SUM({num}) > 100\nORDER BY total;   "  # nosec B608 - SQL text shown to the person, never run by the app
           f"-- ORDER BY can use the alias")
    order = ("1 FROM (with JOIN and ON), 2 WHERE, 3 GROUP BY, 4 HAVING, 5 window functions (OVER), 6 SELECT list, "
             "7 DISTINCT, 8 ORDER BY, 9 OFFSET / FETCH (LIMIT, TOP).")
    return {
        "title": _t("The order a SELECT is worked out in, and why an alias can't go in WHERE",
                    "SELECT kis kram mein chalta hai, aur alias WHERE mein kyun nahi chalta",
                    "SELECT किस क्रम में चलता है, और alias WHERE में क्यों नहीं चलता"),
        "points": _t(
            ["The logical order: " + order + " Each step sees only what the steps before it made.",
             f"Aliases are made in step 6, after WHERE (2) and HAVING (4), so those steps can't see them. In the lab the "
             f"alias in WHERE failed on all four databases; on {_lbl(eng)} with {WHERE_ERR[eng]}. ORDER BY (8) comes later, "
             f"so the alias worked there on all four.",
             ALIAS_RULE[eng][0] + " Window functions come after WHERE: in the lab ROW_NUMBER numbered only the rows WHERE "
             "kept, and SELECT DISTINCT with COUNT(*) OVER () still counted every row, because DISTINCT runs after it."],
            ["Logical kram: " + order + " Har step sirf pichhle steps ka banaya hua dekhta hai.",
             f"Alias step 6 mein bante hain, WHERE (2) aur HAVING (4) ke baad, isliye ye unhe nahi dekh paate. Lab mein WHERE "
             f"wala alias chaaron databases par fail hua; {_lbl(eng)} par {WHERE_ERR[eng]}. ORDER BY (8) baad mein aata hai, "
             f"isliye wahan alias chaaron par chala.",
             ALIAS_RULE[eng][1] + " Window functions WHERE ke baad aate hain: lab mein ROW_NUMBER ne sirf WHERE se bachi rows "
             "ginni, aur SELECT DISTINCT ke saath COUNT(*) OVER () ne saari rows gini, kyunki DISTINCT uske baad chalta hai."],
            ["Logical क्रम: " + order + " हर step सिर्फ़ पिछले steps का बनाया हुआ देखता है।",
             f"Alias step 6 में बनते हैं, WHERE (2) और HAVING (4) के बाद, इसलिए वे उन्हें नहीं देख पाते। Lab में WHERE वाला "
             f"alias चारों databases पर fail हुआ; {_lbl(eng)} पर {WHERE_ERR[eng]}। ORDER BY (8) बाद में आता है, इसलिए वहाँ "
             f"alias चारों पर चला।",
             ALIAS_RULE[eng][2] + " Window functions WHERE के बाद आते हैं: lab में ROW_NUMBER ने सिर्फ़ WHERE से बची rows "
             "गिनीं, और SELECT DISTINCT के साथ COUNT(*) OVER () ने सारी rows गिनीं, क्योंकि DISTINCT उसके बाद चलता है।"]),
        "sql": sql,
        "mistake": _t("Leaning on MySQL's alias in HAVING: the same query fails on PostgreSQL and SQL Server. Repeating the "
                      "expression, or a derived table, runs everywhere.",
                      "MySQL ke HAVING wale alias par tikna: wahi query PostgreSQL aur SQL Server par fail hoti hai. Expression "
                      "dobara likhna, ya derived table, har jagah chalta hai.",
                      "MySQL के HAVING वाले alias पर टिकना: वही query PostgreSQL और SQL Server पर fail होती है। Expression "
                      "दोबारा लिखना, या derived table, हर जगह चलता है।"),
    }


def _lbl(eng):
    from app.products.dbaba.sqlexpert import LABEL
    return LABEL[eng]


# ---------------------------------------------------------------- 33. relational division: has every required item
@topic("relational_division", [r"relational division|\bfor all\b|every (\w+ )?(listed|required|skill|item|product|course)|"
                               r"all (of )?the (required|listed)|possess\w* (all|every)|has all|have all",
                               r"required|must have|listed|needed|dynamic"], 2, must=(0,))
def _division(text, tabs, idx, eng):
    m = re.search(r"\b([A-Za-z_]*required[A-Za-z_]*|[A-Za-z_]*needed[A-Za-z_]*)\s*\(", text or "")
    req = m.group(1) if m else next((n for n in tabs if re.search(r"requir|need|wanted|list", n, re.I)), None)
    having = [n for n in tabs if n != req and len(tabs[n]) >= 2]   # the table of who has what, not the list itself
    t, cols = (having[0], tabs[having[0]]) if having else _tab(tabs, 0, "candidate_skills", ["cand_id", "skill"])
    shared = [c for c in cols if c in (tabs.get(req) or [])]
    item = shared[0] if shared else None
    who = key_col(cols, avoid=(item,) if item else ()) or next((c for c in cols if c != item), cols[0])
    item = item or _other(cols, who)
    req = req or (list(tabs)[1] if len(tabs) > 1 else f"required_{item}s")
    sql = (f"-- every {who} for whom no required {item} is missing:\n"
           f"SELECT DISTINCT c.{who}\nFROM {t} AS c\nWHERE NOT EXISTS (\n"
           f"  SELECT 1 FROM {req} AS r\n  WHERE NOT EXISTS (\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"    SELECT 1 FROM {t} AS x\n    WHERE x.{who} = c.{who} AND x.{item} = r.{item}))\nORDER BY c.{who};\n\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"-- the same by counting (DISTINCT matters):\n"
           f"SELECT c.{who}\nFROM {t} AS c\nJOIN {req} AS r ON r.{item} = c.{item}\nGROUP BY c.{who}\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"HAVING COUNT(DISTINCT c.{item}) = (SELECT COUNT(DISTINCT {item}) FROM {req});")  # nosec B608 - SQL text shown to the person, never run by the app
    return {
        "title": _t(f"Every {who} that has all the required {item}s", f"Har {who} jiske paas saare zaroori {item} hain",
                    f"हर {who} जिसके पास सारे ज़रूरी {item} हैं"),
        "points": _t(
            [f"The double NOT EXISTS reads as: no required {item} exists that this {who} doesn't have. Both queries read "
             f"{req} when they run, so adding a row there changes the answer at once (in the lab a third required {item} "
             f"nobody had left no rows).",
             f"Both gave the same rows on all four databases. Counting needs COUNT(DISTINCT): in the lab plain COUNT(*) "
             f"took one {who} with the same {item} twice as a match, and dropped one who had both but one of them twice.",
             f"They differ when {req} is empty: NOT EXISTS returned every {who} (nothing is missing), the count query "
             f"returned none. Pick the one that matches what an empty list should mean."],
            [f"Double NOT EXISTS ka matlab: koi aisa zaroori {item} nahi jo is {who} ke paas na ho. Dono queries chalte waqt "
             f"{req} padhti hain, to wahan row badhao to jawab turant badalta hai (lab mein teesra {item} kisi ke paas nahi "
             "tha, koi row nahi aayi).",
             f"Dono ne chaaron databases par same rows di. Ginti mein COUNT(DISTINCT) chahiye: lab mein saada COUNT(*) ne ek "
             f"{who} ko, jiske paas same {item} do baar tha, match maan liya, aur ek sahi wale ko chhod diya.",
             f"Farak tab aata hai jab {req} khaali ho: NOT EXISTS ne har {who} diya, ginti wali ne koi nahi. Khaali list ka "
             "jo matlab aapko chahiye, wahi query lijiye."],
            [f"Double NOT EXISTS का मतलब: कोई ऐसा ज़रूरी {item} नहीं जो इस {who} के पास न हो। दोनों queries चलते वक़्त {req} "
             f"पढ़ती हैं, तो वहाँ row बढ़ाओ तो जवाब तुरंत बदलता है (lab में तीसरा {item} किसी के पास नहीं था, कोई row नहीं आई)।",
             f"दोनों ने चारों databases पर एक जैसी rows दीं। गिनती में COUNT(DISTINCT) चाहिए: lab में सादा COUNT(*) ने एक "
             f"{who} को, जिसके पास एक ही {item} दो बार था, match मान लिया, और एक सही वाले को छोड़ दिया।",
             f"फ़र्क तब आता है जब {req} खाली हो: NOT EXISTS ने हर {who} दिया, गिनती वाली ने कोई नहीं। खाली list का जो मतलब "
             "आपको चाहिए, वही query लीजिए।"]),
        "sql": sql,
        "mistake": _t(f"Using WHERE {item} IN (...) GROUP BY {who}: that finds anyone with at least one required {item}, "
                      f"not all of them.",
                      f"WHERE {item} IN (...) GROUP BY {who} likhna: isse kam se kam ek {item} wale milte hain, saare wale nahi.",
                      f"WHERE {item} IN (...) GROUP BY {who} लिखना: इससे कम से कम एक {item} वाले मिलते हैं, सारे वाले नहीं।"),
    }


# ---------------------------------------------------------------- 34. merging overlapping and adjacent date ranges
@topic("interval_merge", [r"overlap|adjacent|contiguous|continuous|touching|back.to.back",
                          r"interval|range|period|start.?date|end.?date|subscription|booking|stay",
                          r"merge|combine|collapse|coalesc|\bpack"], 3, avoid=r"without overlaps|portion of|period for")
def _merge(text, tabs, idx, eng):
    t, cols = _tab(tabs, 0, "subscriptions", ["user_id", "start_date", "end_date"])
    s = next((c for c in cols if re.search(r"start|from|begin|check_?in|arriv|open", c, re.I)), cols[1] if len(cols) > 2 else "start_date")
    e = next((c for c in cols if re.search(r"end|to$|until|stop|finish|check_?out|depart|clos", c, re.I)), cols[-1] if len(cols) > 2 else "end_date")
    u = key_col(cols, avoid=(s, e)) or _other(cols, s, e)
    nxt = NEXT_DAY[eng].format("prev_end")
    sql = (f"WITH ordered AS (\n  SELECT {u}, {s}, {e},\n"
           f"         MAX({e}) OVER (PARTITION BY {u} ORDER BY {s}, {e}\n"
           f"                         ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS prev_end\n  FROM {t}\n),\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"flagged AS (\n  SELECT {u}, {s}, {e},\n"
           f"         CASE WHEN prev_end IS NULL OR {s} > {nxt} THEN 1 ELSE 0 END AS new_range\n  FROM ordered\n),\n"
           f"grouped AS (\n  SELECT {u}, {s}, {e},\n"
           f"         SUM(new_range) OVER (PARTITION BY {u} ORDER BY {s}, {e} ROWS UNBOUNDED PRECEDING) AS range_no\n"
           f"  FROM flagged\n)\n"
           f"SELECT {u}, MIN({s}) AS merged_start, MAX({e}) AS merged_end\nFROM grouped\n"
           f"GROUP BY {u}, range_no\nORDER BY {u}, merged_start;")
    return {
        "title": _t("Merging overlapping and back-to-back ranges", "Overlap aur lagaatar ranges ko jodna",
                    "Overlap और लगातार ranges को जोड़ना"),
        "points": _t(
            [f"A row starts a new range only when it begins after the latest {e} seen so far for that {u}, plus one day so "
             f"that Jan 1 to 20 and Jan 21 to 25 join up. The running SUM of those starts numbers the ranges, and GROUP BY "
             f"folds each one into one row.",
             "In the lab, Jan 1 to 10, Jan 8 to 20 and Jan 21 to 25 became Jan 1 to 25, and Feb 1 to 28 swallowed Feb 3 "
             "to 5 and Feb 10 to 12, on all four databases.",
             f"Use MAX over all earlier rows, not LAG: with LAG, Feb 10 to 12 was compared with Feb 3 to 5 only and came "
             f"out as a separate range in the lab. If {e} is a timestamp, drop the one day and compare {s} > prev_end."],
            [f"Koi row nayi range tab shuru karti hai jab woh us {u} ke ab tak ke sabse bade {e} ke ek din baad se bhi aage "
             "shuru ho, taaki Jan 1-20 aur Jan 21-25 jud jaayein. Un shuruaaton ka running SUM ranges ko number deta hai, aur "
             "GROUP BY har range ko ek row banata hai.",
             "Lab mein Jan 1-10, Jan 8-20 aur Jan 21-25 milkar Jan 1-25 bane, aur Feb 1-28 ne Feb 3-5 aur Feb 10-12 ko "
             "andar le liya, chaaron databases par.",
             f"Pichhli saari rows ka MAX lijiye, LAG nahi: LAG ke saath lab mein Feb 10-12 sirf Feb 3-5 se mila aur alag range "
             f"ban gaya. {e} timestamp ho to ek din hata kar {s} > prev_end rakhiye."],
            [f"कोई row नई range तब शुरू करती है जब वह उस {u} के अब तक के सबसे बड़े {e} के एक दिन बाद से भी आगे शुरू हो, "
             "ताकि Jan 1-20 और Jan 21-25 जुड़ जाएँ। उन शुरुआतों का running SUM ranges को नंबर देता है, और GROUP BY हर "
             "range को एक row बनाता है।",
             "Lab में Jan 1-10, Jan 8-20 और Jan 21-25 मिलकर Jan 1-25 बने, और Feb 1-28 ने Feb 3-5 और Feb 10-12 को अंदर ले "
             "लिया, चारों databases पर।",
             f"पिछली सारी rows का MAX लीजिए, LAG नहीं: LAG के साथ lab में Feb 10-12 सिर्फ़ Feb 3-5 से मिला और अलग range बन "
             f"गया। {e} timestamp हो तो एक दिन हटाकर {s} > prev_end रखिए।"]),
        "sql": sql,
        "mistake": _t("Comparing each row with the previous row only (LAG): a long range followed by a short one hides the "
                      "overlap with the rows after it.",
                      "Har row ko sirf pichhli row se milana (LAG): ek lambi range ke baad chhoti aaye to aage ki rows ka overlap "
                      "chhup jaata hai.",
                      "हर row को सिर्फ़ पिछली row से मिलाना (LAG): एक लंबी range के बाद छोटी आए तो आगे की rows का overlap छिप "
                      "जाता है।"),
    }


# ---------------------------------------------------------------- 35. default RANGE frame vs ROWS on tied order values
@topic("range_vs_rows", [r"\brows between\b|\brange between\b|default frame|window frame|\bframe\b|"
                         r"sum\s*\(\s*\w+\s*\)\s*over\s*\(\s*order by|row.by.row",
                         r"\bsame\b|\btie|duplicate|equal|identical|share",
                         r"sum\s*\(|running|cumulative|balance|total"], 2, must=(0,), avoid=r"last_value|first_value")
def _frames(text, tabs, idx, eng):
    t, cols = _tab(tabs, 0, "transactions", ["txn_id", "txn_date", "amt"])
    m = re.search(r"sum\s*\(\s*(\w+)\s*\)", text or "", re.I)
    val = m.group(1) if m else (pick(cols, "num") or "amt")
    m = re.search(r"order by\s+(\w+)", text or "", re.I)
    od = m.group(1) if m else (pick(cols, "time") or "txn_date")
    tie = key_col(cols, avoid=(od, val)) or "txn_id"
    sql = (f"SELECT {tie}, {od}, {val},\n"
           f"       SUM({val}) OVER (ORDER BY {od}) AS default_frame,          -- RANGE: ties share one total\n"
           f"       SUM({val}) OVER (ORDER BY {od}, {tie}\n"
           f"                        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS running_balance\n"
           f"FROM {t}\nORDER BY {od}, {tie};")  # nosec B608 - SQL text shown to the person, never run by the app
    return {
        "title": _t("RANGE (the default) and ROWS give different running totals on ties",
                    "Barabar values par RANGE (default) aur ROWS ke running total alag aate hain",
                    "बराबर values पर RANGE (default) और ROWS के running total अलग आते हैं"),
        "points": _t(
            [f"With ORDER BY and no frame, the frame is RANGE BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW. RANGE takes "
             f"every row with the same {od} as the current row (its peers) together.",
             f"In the lab, amounts 10, then 5 and 7 on the same day, then 1: the default gave 10, 22, 22, 23, and ROWS gave "
             f"10, 15, 22, 23, on all four databases. The two same-day rows both showed the day's end total under RANGE.",
             f"ROWS counts row by row, but which of the tied rows comes first is not fixed, so add a tie-breaker like "
             f"{tie} to the ORDER BY. Then a running balance is the same on every run."],
            [f"ORDER BY ho aur frame na likho to frame RANGE BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW hota hai. RANGE same "
             f"{od} wali saari rows (peers) ko ek saath leta hai.",
             "Lab mein 10, phir ek hi din 5 aur 7, phir 1: default ne 10, 22, 22, 23 diya aur ROWS ne 10, 15, 22, 23, chaaron "
             "databases par. RANGE mein us din ki dono rows ne din ke ant ka total dikhaya.",
             f"ROWS row by row ginta hai, par barabar rows mein pehle kaun aayega ye tay nahi, isliye ORDER BY mein {tie} "
             "jaisa tie-breaker jodiye. Tab running balance har baar same aata hai."],
            [f"ORDER BY हो और frame न लिखें तो frame RANGE BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW होता है। RANGE एक ही "
             f"{od} वाली सारी rows (peers) को साथ लेता है।",
             "Lab में 10, फिर एक ही दिन 5 और 7, फिर 1: default ने 10, 22, 22, 23 दिया और ROWS ने 10, 15, 22, 23, चारों "
             "databases पर। RANGE में उस दिन की दोनों rows ने दिन के अंत का total दिखाया।",
             f"ROWS row by row गिनता है, पर बराबर rows में पहले कौन आएगा यह तय नहीं, इसलिए ORDER BY में {tie} जैसा "
             "tie-breaker जोड़िए। तब running balance हर बार एक जैसा आता है।"]),
        "sql": sql,
        "mistake": _t("Leaving the frame out for a statement balance: rows on the same day jump straight to the day's total, "
                      "so the balance after the first of them is wrong.",
                      "Statement balance mein frame chhod dena: same din ki rows seedha din ke total par pahunchti hain, to unmein "
                      "pehli ke baad ka balance galat dikhta hai.",
                      "Statement balance में frame छोड़ देना: एक ही दिन की rows सीधे दिन के total पर पहुँचती हैं, तो उनमें पहली "
                      "के बाद का balance गलत दिखता है।"),
    }


# ---------------------------------------------------------------- 36. slowly changing dimension type 2
@topic("scd2_merge", [r"\bscd\b|slowly changing|type.?2|valid_from|valid_to|is_current|keep (the )?history",
                      r"merge|upsert|staging|\bstg_|changes?|load"], 2, must=(0,))
def _scd2(text, tabs, idx, eng):
    names = list(tabs.items())
    dim = next(((n, c) for n, c in names if any(re.search(r"is_current|valid_", x) for x in c)), ("dim_customer",
               ["sk_id", "cust_id", "tier", "valid_from", "valid_to", "is_current"]))
    stg = next(((n, c) for n, c in names if n != dim[0]), ("stg_customer", ["cust_id", "tier"]))
    d, dcols = dim
    s, scols = stg
    k = next((c for c in scols if c in dcols and re.search(r"_id$|^id$", c)), scols[0])
    attrs = [c for c in scols if c != k and c in dcols] or [c for c in scols if c != k] or ["tier"]
    vf = next((c for c in dcols if re.search(r"valid_from|start|from", c)), "valid_from")
    vt = next((c for c in dcols if re.search(r"valid_to|end|until", c)), "valid_to")
    cur = next((c for c in dcols if re.search(r"current", c)), "is_current")
    today = TODAY[eng]
    changed = " OR ".join(f"d.{a} <> s.{a}" for a in attrs)
    col_list = ", ".join([k] + attrs)
    s_list = ", ".join(f"s.{c}" for c in [k] + attrs)
    if eng == "sqlserver":
        sql = (f"INSERT INTO {d} ({col_list}, {vf}, {vt}, {cur})\n"
               f"SELECT {col_list}, {today}, NULL, 1\nFROM (\n"  # nosec B608 - SQL text shown to the person, never run by the app
               f"  MERGE {d} AS d\n  USING {s} AS s\n     ON d.{k} = s.{k} AND d.{cur} = 1\n"
               f"  WHEN MATCHED AND ({changed}) THEN\n"
               f"    UPDATE SET d.{vt} = {today}, d.{cur} = 0              -- close the old version\n"
               f"  WHEN NOT MATCHED BY TARGET THEN\n"
               f"    INSERT ({col_list}, {vf}, {vt}, {cur}) VALUES ({s_list}, {today}, NULL, 1)\n"
               f"  OUTPUT $action AS act, {s_list}\n) AS m\nWHERE m.act = 'UPDATE';                  -- open its new version")
    else:
        sql = (f"{BEGIN[eng]}\n\n-- 1. close the current version of every {k} whose values changed\n"
               f"UPDATE {d}\nSET {vt} = {today}, {cur} = 0\nWHERE {cur} = 1\n"
               f"  AND EXISTS (SELECT 1 FROM {s} AS s\n"  # nosec B608 - SQL text shown to the person, never run by the app
               f"              WHERE s.{k} = {d}.{k} AND (" + " OR ".join(f"s.{a} <> {d}.{a}" for a in attrs) + "));\n\n"
               f"-- 2. open a version for every {k} that now has none (the changed ones and the new ones)\n"
               f"INSERT INTO {d} ({col_list}, {vf}, {vt}, {cur})\n"
               f"SELECT {s_list}, {today}, NULL, 1\nFROM {s} AS s\n"  # nosec B608 - SQL text shown to the person, never run by the app
               f"WHERE NOT EXISTS (SELECT 1 FROM {d} AS d WHERE d.{k} = s.{k} AND d.{cur} = 1);\n\nCOMMIT;")
    note = {
        "sqlserver": ("SQL Server's MERGE closes the old row, and its OUTPUT hands the changed rows to the outer INSERT, so "
                      "one statement does both. In the lab: the changed customer got a closed row and a new current one, a "
                      "new customer got one row, and an unchanged one was left alone.",
                      "SQL Server ka MERGE purani row band karta hai, aur uska OUTPUT badli rows bahar wale INSERT ko deta hai, "
                      "to ek statement dono kaam karta hai. Lab mein badle customer ki purani row band hui aur nayi current bani, "
                      "naye customer ki ek row aayi, aur bina badlaav wala waisa hi raha.",
                      "SQL Server का MERGE पुरानी row बंद करता है, और उसका OUTPUT बदली rows बाहर वाले INSERT को देता है, तो एक "
                      "statement दोनों काम करता है। Lab में बदले customer की पुरानी row बंद हुई और नई current बनी, नए customer "
                      "की एक row आई, और बिना बदलाव वाला वैसा ही रहा।"),
        "postgresql": ("PostgreSQL 16 has MERGE, but MERGE ... RETURNING failed in the lab (it comes in PostgreSQL 17), so "
                       "MERGE can't feed the new rows on. Two statements in one transaction gave the right rows.",
                       "PostgreSQL 16 mein MERGE hai, par lab mein MERGE ... RETURNING fail hua (ye PostgreSQL 17 mein aata hai), "
                       "to MERGE nayi rows aage nahi de sakta. Ek transaction mein do statements ne sahi rows di.",
                       "PostgreSQL 16 में MERGE है, पर lab में MERGE ... RETURNING fail हुआ (यह PostgreSQL 17 में आता है), तो "
                       "MERGE नई rows आगे नहीं दे सकता। एक transaction में दो statements ने सही rows दीं।"),
    }.get(eng, (f"{_lbl(eng)} has no MERGE (error 1064 in the lab), so it is two statements in one transaction. In the lab "
                "they gave the changed customer a closed row and a new current one, and the new customer one row.",
                f"{_lbl(eng)} mein MERGE nahi (lab mein error 1064), isliye ek transaction mein do statements. Lab mein badle "
                "customer ki purani row band hui aur nayi current bani, aur naye customer ki ek row aayi.",
                f"{_lbl(eng)} में MERGE नहीं (lab में error 1064), इसलिए एक transaction में दो statements। Lab में बदले customer "
                "की पुरानी row बंद हुई और नई current बनी, और नए customer की एक row आई।"))
    return {
        "title": _t("Slowly changing dimension type 2: close the old row, add the new one",
                    "SCD type 2: purani row band karo, nayi jodo", "SCD type 2: पुरानी row बंद करो, नई जोड़ो"),
        "points": _t(
            [note[0],
             f"The match is on {k} and {cur} = 1, so only the current version is compared; closed versions stay as history.",
             f"<> treats a change from or to NULL as no change (NULL <> 'x' is UNKNOWN). If {', '.join(attrs)} can be NULL, "
             f"compare with IS DISTINCT FROM where the database has it, or COALESCE both sides."],
            [note[1],
             f"Match {k} aur {cur} = 1 par hota hai, to sirf current version milaya jaata hai; band versions history rehte hain.",
             f"<> NULL se ya NULL tak ke badlaav ko badlaav nahi maanta (NULL <> 'x' UNKNOWN hai). {', '.join(attrs)} NULL ho "
             "sakta ho to IS DISTINCT FROM (jahan ho) ya dono taraf COALESCE se milaiye."],
            [note[2],
             f"Match {k} और {cur} = 1 पर होता है, तो सिर्फ़ current version मिलाया जाता है; बंद versions history रहते हैं।",
             f"<> NULL से या NULL तक के बदलाव को बदलाव नहीं मानता (NULL <> 'x' UNKNOWN है)। {', '.join(attrs)} NULL हो सकता "
             "हो तो IS DISTINCT FROM (जहाँ हो) या दोनों तरफ़ COALESCE से मिलाइए।"]),
        "sql": sql,
        "mistake": _t(f"Running the INSERT before the UPDATE: a changed {k} still has a current row at that moment, so no "
                      f"new version is added, and the UPDATE then closes its only row (in the lab the new value was lost).",
                      f"UPDATE se pehle INSERT chalana: us waqt badle {k} ki current row abhi bhi hai, to naya version nahi "
                      "judta, aur phir UPDATE uski akeli row band kar deta hai (lab mein nayi value kho gayi).",
                      f"UPDATE से पहले INSERT चलाना: उस वक़्त बदले {k} की current row अभी भी है, तो नया version नहीं जुड़ता, "
                      "और फिर UPDATE उसकी अकेली row बंद कर देता है (lab में नई value खो गई)।"),
    }


# ---------------------------------------------------------------- 37. first and last value per group, the frame bug
@topic("first_last_value", [r"last_value|first.touch|last.touch|first and last|first (\w+ )?and (the )?last|first_value",
                            r"frame|range between|unbounded|\bbug\b|attribution|channel|window|wrong|per user|each user"], 2,
       must=(0,))
def _firstlast(text, tabs, idx, eng):
    t, cols = _tab(tabs, 0, "touchpoints", ["user_id", "touch_ts", "channel"])
    ts = pick(cols, "time") or cols[1]
    u = key_col(cols, avoid=(ts,)) or cols[0]
    v = _other(cols, u, ts)
    w = f"PARTITION BY {u} ORDER BY {ts}"
    sql = (f"SELECT DISTINCT {u},\n"
           f"       FIRST_VALUE({v}) OVER ({w}) AS first_{v},\n"
           f"       LAST_VALUE({v})  OVER ({w}\n"
           f"                          ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING) AS last_{v}\n"
           f"FROM {t}\nORDER BY {u};\n\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"-- the same last value without a frame: the first value of the reversed order\n"
           f"-- FIRST_VALUE({v}) OVER (PARTITION BY {u} ORDER BY {ts} DESC)")
    return {
        "title": _t(f"First and last {v} per {u}, and the LAST_VALUE frame trap",
                    f"Har {u} ka pehla aur aakhri {v}, aur LAST_VALUE ka frame wala jaal",
                    f"हर {u} का पहला और आख़िरी {v}, और LAST_VALUE का frame वाला जाल"),
        "points": _t(
            [f"With ORDER BY and no frame, the frame ends at the current row, so LAST_VALUE returns the current row's own "
             f"{v}. In the lab a {u} with ads, mail, seo got ads, mail, seo as 'last', on all four databases.",
             f"ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING makes the frame the whole group, so every row gets "
             f"the real last {v}: seo in the lab. FIRST_VALUE is right without it, because the frame always starts at the "
             f"first row.",
             f"If two rows share the last {ts}, either one can come back. Add a tie-breaker column to ORDER BY when that "
             f"matters."],
            [f"ORDER BY ho aur frame na ho to frame current row par khatam hota hai, isliye LAST_VALUE current row ka hi {v} "
             f"deta hai. Lab mein ads, mail, seo wale {u} ko 'last' mein ads, mail, seo mila, chaaron databases par.",
             f"ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING se frame poora group ban jaata hai, to har row ko asli "
             f"aakhri {v} milta hai: lab mein seo. FIRST_VALUE ko iski zaroorat nahi, frame hamesha pehli row se shuru hota hai.",
             f"Do rows ka aakhri {ts} same ho to koi bhi aa sakti hai. Zaroori ho to ORDER BY mein tie-breaker jodiye."],
            [f"ORDER BY हो और frame न हो तो frame current row पर ख़त्म होता है, इसलिए LAST_VALUE current row का ही {v} देता "
             f"है। Lab में ads, mail, seo वाले {u} को 'last' में ads, mail, seo मिला, चारों databases पर।",
             f"ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING से frame पूरा group बन जाता है, तो हर row को असली "
             f"आख़िरी {v} मिलता है: lab में seo। FIRST_VALUE को इसकी ज़रूरत नहीं, frame हमेशा पहली row से शुरू होता है।",
             f"दो rows का आख़िरी {ts} एक हो तो कोई भी आ सकती है। ज़रूरी हो तो ORDER BY में tie-breaker जोड़िए।"]),
        "sql": sql,
        "mistake": _t("Writing LAST_VALUE(...) OVER (PARTITION BY ... ORDER BY ...) and checking only users with one row: "
                      "for them it looks right, and it is wrong for everyone else.",
                      "LAST_VALUE(...) OVER (PARTITION BY ... ORDER BY ...) likh kar sirf ek row wale users check karna: unke liye "
                      "sahi dikhta hai, baaki sab ke liye galat hai.",
                      "LAST_VALUE(...) OVER (PARTITION BY ... ORDER BY ...) लिखकर सिर्फ़ एक row वाले users check करना: उनके "
                      "लिए सही दिखता है, बाकी सबके लिए गलत है।"),
    }


# ---------------------------------------------------------------- 38. anti-join: NOT EXISTS vs LEFT JOIN ... IS NULL
PLAN = {
    "mysql": ("MySQL 8.4 ran NOT EXISTS as a 'Nested loop antijoin' with the column nullable or not. LEFT JOIN ... IS NULL "
              "became an antijoin only when the column was NOT NULL; with a nullable column it stayed a left join plus a "
              "filter. NOT IN became an antijoin only on the NOT NULL column.",
              "MySQL 8.4 ne NOT EXISTS ko dono haalat mein 'Nested loop antijoin' chalaya. LEFT JOIN ... IS NULL sirf NOT NULL "
              "column par antijoin bana; nullable par left join plus filter raha. NOT IN sirf NOT NULL column par antijoin bana.",
              "MySQL 8.4 ने NOT EXISTS को दोनों हालात में 'Nested loop antijoin' चलाया। LEFT JOIN ... IS NULL सिर्फ़ NOT NULL "
              "column पर antijoin बना; nullable पर left join plus filter रहा। NOT IN सिर्फ़ NOT NULL column पर antijoin बना।"),
    "mariadb": ("MariaDB 10.11 showed 'Not exists' on the LEFT JOIN only when the column was NOT NULL: it stops reading the "
                "inner table at the first match for each row. With a nullable column it didn't.",
                "MariaDB 10.11 ne LEFT JOIN par 'Not exists' sirf NOT NULL column par dikhaya: har row ke liye pehle match par "
                "andar wali table padhna band. Nullable column par nahi.",
                "MariaDB 10.11 ने LEFT JOIN पर 'Not exists' सिर्फ़ NOT NULL column पर दिखाया: हर row के लिए पहले match पर अंदर "
                "वाली table पढ़ना बंद। Nullable column पर नहीं।"),
    "postgresql": ("PostgreSQL 16 planned NOT EXISTS and LEFT JOIN ... IS NULL the same way, a Hash Anti Join, nullable or not. "
                   "NOT IN never became an anti join, even on a NOT NULL column: it stayed a hashed SubPlan filter.",
                   "PostgreSQL 16 ne NOT EXISTS aur LEFT JOIN ... IS NULL dono ko ek jaisa, Hash Anti Join, chalaya, nullable ho "
                   "ya nahi. NOT IN kabhi anti join nahi bana, NOT NULL column par bhi: hashed SubPlan filter raha.",
                   "PostgreSQL 16 ने NOT EXISTS और LEFT JOIN ... IS NULL दोनों को एक जैसा, Hash Anti Join, चलाया, nullable हो या "
                   "नहीं। NOT IN कभी anti join नहीं बना, NOT NULL column पर भी: hashed SubPlan filter रहा।"),
    "sqlserver": ("SQL Server 2022 ran NOT EXISTS as a Left Anti Semi Join. LEFT JOIN ... IS NULL stayed a Left Outer Join "
                  "with a filter after it. NOT IN on the nullable column added a second anti semi join with a Row Count Spool "
                  "to check for NULLs; on the NOT NULL column it matched NOT EXISTS.",
                  "SQL Server 2022 ne NOT EXISTS ko Left Anti Semi Join chalaya. LEFT JOIN ... IS NULL Left Outer Join plus filter "
                  "raha. Nullable column par NOT IN ne NULL dekhne ke liye Row Count Spool ke saath doosra anti semi join joda; "
                  "NOT NULL column par woh NOT EXISTS jaisa tha.",
                  "SQL Server 2022 ने NOT EXISTS को Left Anti Semi Join चलाया। LEFT JOIN ... IS NULL Left Outer Join plus "
                  "filter रहा। Nullable column पर NOT IN ने NULL देखने के लिए Row Count Spool के साथ दूसरा anti semi join जोड़ा; "
                  "NOT NULL column पर वह NOT EXISTS जैसा था।"),
}
EXPLAIN = {"mysql": "-- put EXPLAIN FORMAT=TREE in front of each query", "mariadb": "-- put EXPLAIN in front of each query",
           "postgresql": "-- put EXPLAIN (ANALYZE, BUFFERS) in front of each query",
           "sqlserver": "SET SHOWPLAN_TEXT ON;   -- then run each query, and SET SHOWPLAN_TEXT OFF;"}


@topic("anti_join", [r"anti.?join|not exists|left (outer )?join\b.{0,60}\bis null|is null\b.{0,60}left join",
                     r"nullable|\bnull\b|optimi[sz]er|\bplan\b|performance|short.?circuit|faster|\bvs\b|versus|compare"], 2,
       must=(0,), avoid=r"\bnot in\b.{0,80}\(\s*\d|returns? nothing")
def _anti(text, tabs, idx, eng):
    a, acols = _tab(tabs, 0, "customers", ["id"])
    b, bcols = _tab(tabs, 1, "orders", ["customer_id"])
    ak = acols[0] if acols[0].lower() == "id" else (key_col(acols) or acols[0])
    bk = next((c for c in bcols if c != "id" and re.search(r"_id$", c)), key_col(bcols) or bcols[0])
    sql = (f"-- every {a} row with no {b} row: the safe default\n"
           f"SELECT x.{ak}\nFROM {a} AS x\nWHERE NOT EXISTS (SELECT 1 FROM {b} AS y WHERE y.{bk} = x.{ak});\n\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"-- the same rows; test the join column itself for NULL\n"
           f"SELECT x.{ak}\nFROM {a} AS x\nLEFT JOIN {b} AS y ON y.{bk} = x.{ak}\nWHERE y.{bk} IS NULL;\n\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"-- see what your database does with each:\n{EXPLAIN[eng]}")
    return {
        "title": _t("Rows with no match: NOT EXISTS or LEFT JOIN ... IS NULL",
                    "Bina match wali rows: NOT EXISTS ya LEFT JOIN ... IS NULL",
                    "बिना match वाली rows: NOT EXISTS या LEFT JOIN ... IS NULL"),
        "points": _t(
            [f"Both returned the same rows on all four databases in the lab (20,000 rows against 20,000, half unmatched), "
             f"with {b}.{bk} nullable and NOT NULL. An anti join stops looking at the first match for each row, so a row "
             f"with many matches costs no more than one with a single match.",
             PLAN[eng][0],
             f"So NOT EXISTS is the form every optimizer here turned into an anti join, and it is also safe from the NOT IN "
             f"NULL trap. In the LEFT JOIN form, test the joined column ({bk}); testing a column that can be NULL in a "
             f"matched row returns extra rows."],
            [f"Lab mein dono ne chaaron databases par same rows di (20,000 ke saamne 20,000, aadhi bina match), {b}.{bk} "
             "nullable aur NOT NULL dono haalat mein. Anti join har row ke liye pehle match par rukta hai, to kai match wali "
             "row bhi ek match jitni hi mehngi.",
             PLAN[eng][1],
             f"Isliye NOT EXISTS woh roop hai jise yahan ke har optimizer ne anti join banaya, aur ye NOT IN ke NULL jaal se "
             f"bhi bacha hai. LEFT JOIN roop mein jude hue column ({bk}) ko test kariye; jo column match hui row mein bhi NULL "
             "ho sakta hai, use test karne se faltu rows aati hain."],
            [f"Lab में दोनों ने चारों databases पर एक जैसी rows दीं (20,000 के सामने 20,000, आधी बिना match), {b}.{bk} "
             "nullable और NOT NULL दोनों हालात में। Anti join हर row के लिए पहले match पर रुकता है, तो कई match वाली row भी एक "
             "match जितनी ही महँगी।",
             PLAN[eng][2],
             f"इसलिए NOT EXISTS वह रूप है जिसे यहाँ के हर optimizer ने anti join बनाया, और यह NOT IN के NULL जाल से भी बचा है। "
             f"LEFT JOIN रूप में जुड़े हुए column ({bk}) को test कीजिए; जो column match हुई row में भी NULL हो सकता है, उसे "
             "test करने से फ़ालतू rows आती हैं।"]),
        "sql": sql,
        "mistake": _t("Switching NOT EXISTS to NOT IN for speed: a single NULL in the list returns no rows, and on "
                      "PostgreSQL it also loses the anti join.",
                      "Speed ke liye NOT EXISTS ko NOT IN banana: list mein ek NULL se koi row nahi aati, aur PostgreSQL par anti "
                      "join bhi chala jaata hai.",
                      "Speed के लिए NOT EXISTS को NOT IN बनाना: list में एक NULL से कोई row नहीं आती, और PostgreSQL पर anti "
                      "join भी चला जाता है।"),
    }


# ---------------------------------------------------------------- 39. cross-tab with zeros for missing cells
@topic("crosstab_zero", [r"cross.?tab|pivot|one row per|as columns|columns? (for )?q1|turn \w+ into columns",
                         r"sum\s*\(\s*case|case when|missing|0\.00|\bzero|\bnull|quarter|\bqtr|month"], 2, must=(0,),
       avoid=r"excel|spreadsheet|xlsx|google sheet")
def _crosstab(text, tabs, idx, eng):
    t, cols = _tab(tabs, 0, "quarterly_rev", ["dept", "qtr", "rev"])
    val = pick(cols, "num") or cols[-1]
    cat = next((c for c in cols if re.search(r"qtr|quarter|month|period|year|type|status|category", c, re.I) and c != val),
               cols[1] if len(cols) > 2 else cols[0])
    grp = _other(cols, val, cat)
    m = re.search(r"in\s*\(((?:\s*'[^']+'\s*,?)+)\)", text or "", re.I)
    vals = re.findall(r"'([^']+)'", m.group(1)) if m else ["Q1", "Q2", "Q3", "Q4"]
    m = re.search(r"\b(\w*total\w*)\b", text or "", re.I)
    total = m.group(1) if m else "total"
    names = [re.sub(r"\W", "_", v) for v in vals]
    lines = [f"       SUM(CASE WHEN {cat} = '{v}' THEN {val} ELSE 0.00 END) AS {n}," for v, n in zip(vals, names)]
    sql = (f"SELECT {grp},\n" + "\n".join(lines) + f"\n       SUM({val}) AS {total}\nFROM {t}\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"GROUP BY {grp}\nORDER BY {grp};")
    return {
        "title": _t(f"One row per {grp}, a column per {cat}, 0.00 where nothing was recorded",
                    f"Har {grp} ki ek row, har {cat} ka column, khaali jagah 0.00",
                    f"हर {grp} की एक row, हर {cat} का column, खाली जगह 0.00"),
        "points": _t(
            [f"SUM(CASE WHEN ... THEN {val} END) without ELSE gives NULL for a {grp} with no row in that {cat}; it did in the "
             f"lab. ELSE 0.00 makes it 0.00.",
             f"Write 0.00, not 0: on PostgreSQL ELSE 0 showed the missing cell as 0 in the lab, and ELSE 0.00 showed 0.00. "
             f"MySQL, MariaDB and SQL Server showed 0.00 either way, with {val} as DECIMAL(12,2) in the lab.",
             f"This works on all four databases. A {grp} with no rows at all doesn't appear; start FROM the list of "
             f"{grp}s with a LEFT JOIN if every one must show."],
            [f"ELSE ke bina SUM(CASE WHEN ... THEN {val} END) us {grp} ke liye NULL deta hai jiski us {cat} mein row nahi; lab "
             "mein yahi hua. ELSE 0.00 use 0.00 banata hai.",
             f"0 nahi, 0.00 likhiye: lab mein PostgreSQL par ELSE 0 ne khaali cell 0 dikhaya, ELSE 0.00 ne 0.00. MySQL, MariaDB "
             f"aur SQL Server ne dono tarah 0.00 dikhaya (lab mein {val} DECIMAL(12,2) tha).",
             f"Ye chaaron databases par chalta hai. Jis {grp} ki koi row hi nahi, woh nahi dikhega; har ek chahiye to {grp} ki "
             "list se LEFT JOIN kariye."],
            [f"ELSE के बिना SUM(CASE WHEN ... THEN {val} END) उस {grp} के लिए NULL देता है जिसकी उस {cat} में row नहीं; lab में "
             "यही हुआ। ELSE 0.00 उसे 0.00 बनाता है।",
             f"0 नहीं, 0.00 लिखिए: lab में PostgreSQL पर ELSE 0 ने खाली cell 0 दिखाया, ELSE 0.00 ने 0.00। MySQL, MariaDB और "
             f"SQL Server ने दोनों तरह 0.00 दिखाया (lab में {val} DECIMAL(12,2) था)।",
             f"यह चारों databases पर चलता है। जिस {grp} की कोई row ही नहीं, वह नहीं दिखेगा; हर एक चाहिए तो {grp} की list से "
             "LEFT JOIN कीजिए।"]),
        "sql": sql,
        "mistake": _t(f"Using MAX(CASE ...) instead of SUM: with two rows for the same {grp} and {cat} it keeps one and drops "
                      f"the other (in the lab two rows of 4 and 1 gave 5 with SUM and 4 with MAX).",
                      f"SUM ki jagah MAX(CASE ...): same {grp} aur {cat} ki do rows ho to ek rehti hai, doosri chhoot jaati hai "
                      f"(lab mein 4 aur 1 wali do rows ne SUM se 5 diya, MAX se 4).",
                      f"SUM की जगह MAX(CASE ...): एक ही {grp} और {cat} की दो rows हों तो एक रहती है, दूसरी छूट जाती है (lab में 4 "
                      f"और 1 वाली दो rows ने SUM से 5 दिया, MAX से 4)।"),
    }


# ---------------------------------------------------------------- 40. exact median with ROW_NUMBER and COUNT
@topic("median_rownumber", [r"\bmedian\b|middle value|middle two",
                            r"row_number|count\s*\(\s*\*\s*\)\s*over|without percentile|portable|\bansi\b|pure sql|middle"],
       2, must=(0,))
def _median(text, tabs, idx, eng):
    t, cols = _tab(tabs, 0, "exam_scores", ["class_id", "score"])
    val = pick(cols, "num") or cols[-1]
    grp = key_col(cols, avoid=(val,)) or _other(cols, val)
    sql = (f"SELECT {grp}, AVG({val} * 1.0) AS median_{val}\nFROM (\n"
           f"  SELECT {grp}, {val},\n"
           f"         ROW_NUMBER() OVER (PARTITION BY {grp} ORDER BY {val}) AS rn,\n"
           f"         COUNT(*)     OVER (PARTITION BY {grp})                AS cnt\n"
           f"  FROM {t}\n) AS r\n"  # nosec B608 - SQL text shown to the person, never run by the app
           f"WHERE rn BETWEEN cnt / 2.0 AND cnt / 2.0 + 1   -- 1 middle row when cnt is odd, 2 when even\n"
           f"GROUP BY {grp}\nORDER BY {grp};")
    return {
        "title": _t(f"The exact median of {val} per {grp} with ROW_NUMBER", f"ROW_NUMBER se har {grp} ka sahi median",
                    f"ROW_NUMBER से हर {grp} का सही median"),
        "points": _t(
            [f"Number the rows by {val} inside each {grp} and count them. For 5 rows, 2.5 to 3.5 keeps row 3; for 4 rows, "
             f"2 to 3 keeps rows 2 and 3, and AVG gives their mean.",
             f"In the lab, groups of 10, 20, 30, 40 / 5, 7, 9 / 8 / 3, 4 gave 25, 7, 8 and 3.5 on all four databases, "
             f"the same as PostgreSQL's percentile_cont(0.5).",
             "Dividing by 2.0 keeps it the same everywhere. The common (cnt + 1) / 2 and (cnt + 2) / 2 is whole-number "
             "division only on PostgreSQL and SQL Server: on MySQL and MariaDB / gives a decimal, and that version returned "
             "30 instead of 25 and 4 instead of 3.5 in the lab."],
            [f"Har {grp} ke andar {val} ke hisaab se rows ko number dijiye aur ginti kijiye. 5 rows par 2.5 se 3.5 row 3 rakhta "
             "hai; 4 rows par 2 se 3 rows 2 aur 3 rakhta hai, aur AVG unka mean deta hai.",
             "Lab mein 10, 20, 30, 40 / 5, 7, 9 / 8 / 3, 4 wale groups ne chaaron databases par 25, 7, 8 aur 3.5 diye, jo "
             "PostgreSQL ke percentile_cont(0.5) jaise hi hain.",
             "2.0 se bhaag dene par har jagah same chalta hai. Aam (cnt + 1) / 2 aur (cnt + 2) / 2 sirf PostgreSQL aur SQL "
             "Server par poore number ka bhaag hai: MySQL aur MariaDB par / decimal deta hai, aur lab mein usne 25 ki jagah 30 "
             "aur 3.5 ki jagah 4 diya."],
            [f"हर {grp} के अंदर {val} के हिसाब से rows को नंबर दीजिए और गिनती कीजिए। 5 rows पर 2.5 से 3.5 row 3 रखता है; 4 rows "
             "पर 2 से 3 rows 2 और 3 रखता है, और AVG उनका mean देता है।",
             "Lab में 10, 20, 30, 40 / 5, 7, 9 / 8 / 3, 4 वाले groups ने चारों databases पर 25, 7, 8 और 3.5 दिए, जो PostgreSQL "
             "के percentile_cont(0.5) जैसे ही हैं।",
             "2.0 से भाग देने पर हर जगह एक जैसा चलता है। आम (cnt + 1) / 2 और (cnt + 2) / 2 सिर्फ़ PostgreSQL और SQL Server पर "
             "पूरे नंबर का भाग है: MySQL और MariaDB पर / decimal देता है, और lab में उसने 25 की जगह 30 और 3.5 की जगह 4 दिया।"]),
        "sql": sql,
        "mistake": _t(f"AVG({val}) on a whole-number column in SQL Server: it averages to a whole number too (3.5 came back as 3 "
                      f"in the lab). Multiply by 1.0 first, as above.",
                      f"SQL Server mein whole-number column par AVG({val}): jawab bhi poora number aata hai (lab mein 3.5 ki jagah "
                      "3). Upar ki tarah pehle 1.0 se guna kariye.",
                      f"SQL Server में whole-number column पर AVG({val}): जवाब भी पूरा नंबर आता है (lab में 3.5 की जगह 3)। ऊपर "
                      "की तरह पहले 1.0 से गुणा कीजिए।"),
    }
