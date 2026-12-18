"""How SQL Server takes a CREATE TABLE (E2 night 3).

The general design rules (keys, money, dates kept as text, repeating groups ...) still come from sqlschema. This module swaps the
MySQL/PostgreSQL engine facts in them for SQL Server's own, each made live on SQL Server 2022 in the lab
(/dbknow/dialects/sqlserver.json 'schema_rules', tests/practice/test_e2_sqlserver3.py):

- sizes: NVARCHAR/NCHAR up to 4000, VARCHAR/CHAR up to 8000 (Msg 2717 / 131); longer text is (N)VARCHAR(MAX)
- a row's fixed part up to 8060 bytes (Msg 1975)
- an index key up to 900 bytes for the clustered primary key, 1700 for other indexes (created, then Msg 1946 on a long value);
  (N)VARCHAR(MAX) can't be a key at all (Msg 1919)
- reserved words as names (Msg 156 / 102): [brackets] or another name
- ON DELETE / UPDATE CASCADE (or SET NULL / SET DEFAULT) that loops back or reaches one table two ways (Msg 1785)
- a foreign key needs the same type AND the same length as the key it points at (Msg 1778 / 1753), a key or UNIQUE there
  (Msg 1776) and the parent made first (Msg 1767); nothing indexes the child's column
- UNIQUE lets in one NULL only (Msg 2627 on the second)
- a primary key column can't be declared NULL (Msg 8111); one IDENTITY per table (Msg 2744), on a whole-number type (Msg 2749)
- VARCHAR keeps Hindi as ?????? (non-Unicode code page): NVARCHAR keeps it
- DATETIME rounds to 1/300 s ('10:00:00.999' was kept as 10:00:01.000): DATETIME2 keeps what was written
- TIMESTAMP is a row version number, not a date
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

DIALECT = Path(__file__).resolve().parent / "dbknow" / "dialects" / "sqlserver.json"

# general sqlschema findings whose engine facts are MySQL/PostgreSQL's: SQL Server's own versions are said here instead
REPLACED = {"reserved_name", "fk_no_index", "utf8mb3", "myisam_fk", "row_too_big", "timestamp_range", "varchar_length", "text_key",
            "fk_type", "fk_target", "fk_order", "text_default", "ddl_dialect", "two_primary_keys"}

UNICODE_NAMES = re.compile(r"(^|_)(name|names|title|description|desc|address|addr|city|note|notes|comment|comments|message|msg|"
                           r"remark|remarks|bio|about|label|caption|subject|body|content|text|feedback|review|reason|village|"
                           r"district|state|landmark|father|mother|guardian)($|_)", re.I)
# guardian_phone, state_code, father_email: a number or a code that only names whose it is, never text in a language
CODE_NAMES = re.compile(r"(^|_)(phone|mobile|contact_no|number|no|num|code|pin|pincode|zip|email|mail|id|ids|sku|gstin|gst|pan|"
                        r"ifsc|url|uuid)$", re.I)
CASCADE = re.compile(r"\bon\s+(delete|update)\s+(cascade|set\s+null|set\s+default)\b", re.I)


@lru_cache(maxsize=1)
def rules() -> dict:
    return json.loads(DIALECT.read_text(encoding="utf-8")).get("schema_rules", {})


def _bytes(c: dict) -> int | None:
    """The most bytes one value of the column can take in an index key or a row; None for (N)VARCHAR(MAX) / TEXT."""
    b, a = c["base"], (c["args"] or "").strip().lower()
    if a == "max" or b in ("text", "ntext", "image", "xml", "json"):
        return None
    n = int(a.split(",")[0]) if re.fullmatch(r"\d+(\s*,\s*\d+)?", a) else 1
    if b in ("nvarchar", "nchar"):
        return 2 * n
    if b in ("varchar", "char", "varbinary", "binary"):
        return n
    return {"tinyint": 1, "smallint": 2, "int": 4, "integer": 4, "bigint": 8, "bit": 1, "date": 3, "time": 5, "datetime": 8,
            "datetime2": 8, "smalldatetime": 4, "datetimeoffset": 10, "uniqueidentifier": 16, "money": 8, "smallmoney": 4,
            "real": 4, "float": 8, "decimal": 9, "numeric": 9}.get(b, 8)


def _fixed(c: dict) -> int:
    """Bytes a column always takes in the row (variable-length text counts 0 here: SQL Server moves it off the row)."""
    if c["base"] in ("char", "nchar", "binary"):
        return _bytes(c) or 0
    if c["base"] in ("varchar", "nvarchar", "varbinary", "text", "ntext", "image", "xml"):
        return 0
    return _bytes(c) or 0


def _bracket(raw: str) -> str:
    return f"[{raw}]"


def design(sql: str, d: dict, F, found: list) -> list:
    """The general findings minus the MySQL/PostgreSQL engine facts, plus SQL Server's own."""
    out = []
    for f, e in found:
        if f.topic in REPLACED:
            continue
        keep = []
        for a, b, new in e or []:                    # a general rewrite of NVARCHAR text keeps it Unicode (N...)
            if re.match(r"n(?:var)?char\b", sql[a:b], re.I) and re.match(r"(?:var)?char\b", new, re.I):
                new = "N" + new
            keep.append((a, b, new))
        out.append((f, keep))
    R = rules()
    lim = R.get("limits", {})
    reserved = set(R.get("reserved", []))
    tables, order = d["tables"], d["order"]
    pos = {n: i for i, n in enumerate(order)}

    def add(kind, topic, ten, thi, ev, fen, fhi, edits=()):
        from app.products.dbaba.sqlschema import _short

        out.append((F(kind, topic, ten, thi, _short(ev), fen, fhi), list(edits)))

    moved = set()                                    # parent tables already moved up by an fk_order fix
    cascades = []                                    # (child, parent, fk, clause span) for the cascade-path check
    for tn in order:
        t = tables[tn]
        head = f"CREATE TABLE {t['raw']}"

        # ---- reserved words as names
        for kind_, raw, nm, span in [("table", t["raw"], t["name"], t["name_span"])] + \
                [("column", c["raw"], c["name"], c["name_span"]) for c in t["cols"]]:
            if raw[:1] in "[\"`" or "." in raw or nm.lower() not in reserved:
                continue
            from app.products.dbaba.sqlschema import _rename

            add("error", "reserved_name", f"{raw} is a reserved word in SQL Server: the {kind_} can't be named that bare",
                f"{raw} SQL Server mein reserved word hai: {kind_} ka naam bina [ ] ke ye nahi ho sakta", f"{head} ... {raw}",
                f"SQL Server reads {raw} as part of T-SQL, so CREATE TABLE stops (lab: Msg 156 Incorrect syntax near the keyword "
                f"'{raw.upper()}'). Put it in [brackets] everywhere you use it ([{raw}]), or pick another name ({_rename(nm.lower(), kind_)}); "
                f"a new name is kinder to every query that comes later.",
                f"SQL Server {raw} ko T-SQL ka shabd padhta hai (Msg 156). Har jagah [{raw}] likho, ya doosra naam rakho "
                f"({_rename(nm.lower(), kind_)}).", [(span[0], span[1], _bracket(raw))])

        cols = t["cols"]
        # ---- sizes past what a type holds
        for c in cols:
            a = (c["args"] or "").strip()
            if not re.fullmatch(r"\d+", a):
                continue
            n = int(a)
            uni = c["base"] in ("nvarchar", "nchar")
            cap = lim.get("nchar", 4000) if uni else lim.get("char", 8000)
            if c["base"] in ("nvarchar", "nchar", "varchar", "char", "varbinary", "binary") and n > cap:
                big = {"nvarchar": "NVARCHAR(MAX)", "nchar": "NVARCHAR(MAX)", "varchar": "VARCHAR(MAX)", "char": "VARCHAR(MAX)",
                       "varbinary": "VARBINARY(MAX)", "binary": "VARBINARY(MAX)"}[c["base"]]
                code = "Msg 2717" if uni else "Msg 131"
                add("error", "size_over", f"{c['raw']} {c['type_text'].upper()} is longer than SQL Server allows ({cap})",
                    f"{c['raw']} {c['type_text'].upper()} SQL Server ki hadd ({cap}) se lamba hai", f"{c['raw']} {c['type_text']}",
                    f"SQL Server keeps {'NVARCHAR/NCHAR up to 4000 characters' if uni else 'VARCHAR/CHAR up to 8000 bytes'} in a "
                    f"sized column, so this CREATE TABLE stops (lab: {code}, the size ({n}) exceeds the maximum allowed ({cap})). "
                    f"Longer text is {big}, which holds up to 2 GB.",
                    f"SQL Server sized column mein {cap} tak rakhta hai ({code}). Lamba text {big} mein rakho.",
                    [(c["type_span"][0], c["type_span"][1], big)])

        # ---- the fixed part of a row
        fixed = sum(_fixed(c) for c in cols)
        if fixed > lim.get("row", 8060):
            wide = sorted((c for c in cols if c["base"] in ("char", "nchar")), key=lambda c: -_fixed(c))
            edits = [(c["type_span"][0], c["type_span"][0] + len(c["base"]), {"char": "VARCHAR", "nchar": "NVARCHAR"}[c["base"]])
                     for c in wide]
            add("error", "row_too_big", f"{t['raw']}'s fixed-length columns need {fixed:,} bytes: SQL Server allows 8,060 per row",
                f"{t['raw']} ke fixed columns ko {fixed:,} bytes chahiye: SQL Server ek row mein 8,060 deta hai",
                ", ".join(f"{c['raw']} {c['type_text']}" for c in wide[:4]) or head,
                f"CHAR and NCHAR take their full size in every row, and one row's fixed part can't pass 8,060 bytes, so this "
                f"CREATE TABLE stops (lab: Msg 1975 row length exceeds the maximum permissible length of '8060' bytes). VARCHAR / "
                f"NVARCHAR take only what is written, and long values move off the row.",
                f"CHAR/NCHAR har row mein poori jagah lete hain; 8,060 bytes se zyada nahi (Msg 1975). VARCHAR/NVARCHAR likho.", edits)

        # ---- keys: (N)VARCHAR(MAX) can't be one; wide ones fail on a long value
        keys = [("PRIMARY KEY", t["pk"], lim.get("clustered_key", 900))] if t["pk"] else []
        keys += [("UNIQUE", u, lim.get("index_key", 1700)) for u in t["uniques"]]
        keys += [("INDEX", ix["cols"], lim.get("index_key", 1700)) for ix in t["indexes"]]
        keys += [("INDEX", ix, lim.get("index_key", 1700)) for ix in d["later"]["indexes"].get(tn, [])]
        said = set()
        for what, kc, cap in keys:
            cs = [c for c in (_col(t, x) for x in kc) if c]
            if not cs or tuple(kc) + (what,) in said:
                continue
            said.add(tuple(kc) + (what,))
            maxed = [c for c in cs if _bytes(c) is None]
            if maxed:
                c = maxed[0]
                new = "NVARCHAR(450)" if c["base"] in ("nvarchar", "ntext") else "VARCHAR(900)"
                add("error", "key_type", f"{c['raw']} {c['type_text'].upper()} can't be a {what} on SQL Server",
                    f"{c['raw']} {c['type_text'].upper()} SQL Server pe {what} nahi ban sakta", f"{c['raw']} {c['type_text']}",
                    f"An index key needs a size SQL Server can hold in the index; (N)VARCHAR(MAX) and TEXT have none (lab: Msg 1919 "
                    f"is of a type that is invalid for use as a key column in an index). Give it a size: {new} fits a primary key "
                    f"(900 bytes).",
                    f"(N)VARCHAR(MAX) index key nahi ban sakta (Msg 1919). Size do: {new}.",
                    [(c["type_span"][0], c["type_span"][1], new)])
                continue
            total = sum(_bytes(c) or 0 for c in cs)
            if total > cap:
                add("check", "key_too_wide", f"{t['raw']}'s {what} ({', '.join(kc)}) can hold {total:,} bytes: SQL Server keys "
                    f"stop at {cap:,}",
                    f"{t['raw']} ka {what} ({', '.join(kc)}) {total:,} bytes tak: SQL Server key {cap:,} pe rukti hai",
                    ", ".join(f"{c['raw']} {c['type_text']}" for c in cs),
                    f"SQL Server makes this index, then refuses any row whose key is longer than {cap:,} bytes (lab: Msg 1946 the "
                    f"index entry of length 2000 bytes exceeds the maximum length of {cap} bytes). NVARCHAR takes 2 bytes a "
                    f"character, so a key column of NVARCHAR({cap // 2}) or less is always safe; or key on a short code or an id instead.",
                    f"SQL Server index bana deta hai, par {cap:,} bytes se lambi key wali row mana (Msg 1946). NVARCHAR({cap // 2}) "
                    f"ya chhota rakho.")

        # ---- one IDENTITY, on a whole number
        idents = [c for c in cols if re.search(r"\bidentity\b", c["attrs"] or "", re.I)]
        if len(idents) > 1:
            add("error", "two_identity", f"{t['raw']} has {len(idents)} IDENTITY columns: SQL Server allows one",
                f"{t['raw']} mein {len(idents)} IDENTITY columns: SQL Server ek hi deta hai", ", ".join(c["raw"] for c in idents),
                "Only one column per table numbers itself (lab: Msg 2744 Multiple identity columns specified). Keep IDENTITY on the "
                "key; another running number can come from a SEQUENCE (DEFAULT NEXT VALUE FOR seq).",
                "Ek table mein ek hi IDENTITY (Msg 2744). Doosre ke liye SEQUENCE.",
                [(c["attrs_span"][0] + m.start(), c["attrs_span"][0] + m.end(), "")
                 for c in sorted(idents, key=lambda c: c["name"] in t["pk"] or "primary" in (c["attrs"] or "").lower())[:-1]
                 for m in [re.search(r"\s*\bidentity\b\s*(\(\s*\d+\s*,\s*\d+\s*\))?", c["attrs"], re.I)]])
        for c in idents:
            if c["base"] not in ("int", "integer", "bigint", "smallint", "tinyint") and not (
                    c["base"] in ("decimal", "numeric") and re.fullmatch(r"\s*\d+\s*(,\s*0\s*)?", c["args"] or "")):
                add("error", "identity_type", f"{c['raw']} {c['type_text'].upper()} can't number itself on SQL Server",
                    f"{c['raw']} {c['type_text'].upper()} SQL Server pe IDENTITY nahi ho sakta", f"{c['raw']} {c['type_text']}",
                    "IDENTITY needs a whole-number type (lab: Msg 2749 Identity column must be of data type int, bigint, smallint, "
                    "tinyint, or decimal or numeric with a scale of 0). INT holds about 2.1 billion ids; BIGINT more.",
                    "IDENTITY ko poora number type chahiye (Msg 2749): INT ya BIGINT.",
                    [(c["type_span"][0], c["type_span"][1], "INT")])

        # ---- a primary key column declared NULL
        for x in t["pk"]:
            c = _col(t, x)
            if c and re.search(r"(?<!not)\s\bnull\b", " " + (c["attrs"] or ""), re.I) and not re.search(r"\bnot\s+null\b", c["attrs"] or "", re.I):
                m = re.search(r"\bnull\b", c["attrs"], re.I)
                at = c["attrs_span"][0] + m.start()
                add("error", "pk_nullable", f"{c['raw']} is in {t['raw']}'s primary key but is declared NULL",
                    f"{c['raw']} primary key mein hai par NULL likha hai", f"{c['raw']} {c['type_text']}{c['attrs']}",
                    "Every primary key column must hold a value (lab: Msg 8111 Cannot define PRIMARY KEY constraint on nullable "
                    "column). Make it NOT NULL.",
                    "Primary key column NULL nahi ho sakta (Msg 8111). NOT NULL karo.", [(at, at + 4, "NOT NULL")])

        # ---- UNIQUE on a column that may be empty: one NULL only
        for u in t["uniques"]:
            if len(u) != 1:
                continue
            c = _col(t, u[0])
            if not c or c["not_null"] or u == t["pk"]:
                continue
            ix = f"ux_{t['name']}_{c['name']}"[:60]
            add("check", "unique_one_null", f"{t['raw']}.{c['raw']} is UNIQUE and may be empty: SQL Server lets in one NULL only",
                f"{t['raw']}.{c['raw']} UNIQUE hai aur khaali ho sakta hai: SQL Server ek hi NULL leta hai",
                f"{c['raw']} {c['type_text']} UNIQUE",
                f"On SQL Server a UNIQUE column treats NULL as a value, so the second row without a {c['raw']} is refused (lab: "
                f"Msg 2627 the duplicate key value is (<NULL>)); MySQL and PostgreSQL let in any number of NULLs. If {c['raw']} "
                f"can be left out, keep the rule for real values only: drop UNIQUE here and add CREATE UNIQUE INDEX {ix} ON "
                f"{t['raw']} ({c['raw']}) WHERE {c['raw']} IS NOT NULL;",
                f"SQL Server UNIQUE mein ek hi NULL leta hai (Msg 2627). Khaali chhod sakte ho to: CREATE UNIQUE INDEX {ix} ON "
                f"{t['raw']} ({c['raw']}) WHERE {c['raw']} IS NOT NULL;")

        # ---- text in other languages, dates, TIMESTAMP
        for c in cols:
            if c["base"] in ("varchar", "char", "text") and UNICODE_NAMES.search(c["name"]) and not CODE_NAMES.search(c["name"]) \
                    and not _codes_only(sql, c["name"]):
                new = "N" + c["type_text"].upper() if c["base"] != "text" else "NVARCHAR(MAX)"
                add("check", "not_unicode", f"{c['raw']} {c['type_text'].upper()} turns Hindi and other scripts into ????",
                    f"{c['raw']} {c['type_text'].upper()} Hindi ko ???? bana deta hai", f"{c['raw']} {c['type_text']}",
                    f"VARCHAR keeps only the letters of the database's code page; a name in Hindi was stored as ?????? (lab: "
                    f"N'नमस्ते' into VARCHAR(50)). NVARCHAR keeps every script, and text values going in need the N prefix: "
                    f"N'नमस्ते'.",
                    f"VARCHAR mein Hindi ?????? ban gaya (lab). {new} rakho, aur value N'...' se likho.",
                    [(c["type_span"][0], c["type_span"][1], new)])
            elif c["base"] == "datetime":
                add("check", "datetime_round", f"{c['raw']} DATETIME rounds the time to 1/300 of a second",
                    f"{c['raw']} DATETIME time ko 1/300 second tak round karta hai", f"{c['raw']} {c['type_text']}",
                    "DATETIME keeps times in steps of .000, .003 and .007 seconds: '10:00:00.999' was stored as 10:00:01.000 "
                    "(lab), so a range like < '10:00:01' can miss a row. DATETIME2 keeps what was written and is the type for "
                    "new tables.",
                    "DATETIME .999 ko agle second pe le gaya (lab). DATETIME2 rakho.",
                    [(c["type_span"][0], c["type_span"][1], "DATETIME2")])
            elif c["base"] == "timestamp":
                add("wrong", "timestamp_rowversion", f"{c['raw']} TIMESTAMP is a row version number on SQL Server, not a date",
                    f"{c['raw']} TIMESTAMP SQL Server pe date nahi, row version number hai", f"{c['raw']} {c['type_text']}",
                    "On SQL Server TIMESTAMP is ROWVERSION: 8 bytes that change on every update (lab: the row read 0x00000000000007D3). "
                    "For when a row was made or changed use DATETIME2 DEFAULT SYSDATETIME().",
                    "SQL Server ka TIMESTAMP ek version number hai. Date ke liye DATETIME2 DEFAULT SYSDATETIME().",
                    [(c["type_span"][0], c["type_span"][1], "DATETIME2 DEFAULT SYSDATETIME()")])

        # ---- foreign keys
        for fk in t["fks"]:
            ev = sql[fk["span"][0]:fk["span"][1]]
            parent = tables.get(fk["parent"])
            if parent is None:
                if fk["parent"] not in d["later"]["pk"]:
                    pass                                  # a table made elsewhere: nothing to say
                continue
            if pos[fk["parent"]] > pos[tn]:
                add("error", "fk_order", f"{t['raw']} points at {fk['parent']} before {fk['parent']} is created",
                    f"{t['raw']} {fk['parent']} ke banne se pehle usse jud raha hai", ev,
                    f"SQL Server checks a FOREIGN KEY when the table is made, so the parent must exist first (lab: Msg 1767 "
                    f"Foreign key references invalid table). Create {fk['parent']} before {t['raw']}.",
                    f"Pehle {fk['parent']} banao, phir {t['raw']} (Msg 1767).", _move_before(sql, parent, t, moved))
                continue
            if fk["parent"] == tn or True:
                m = CASCADE.search(ev)
                if m:
                    cascades.append((tn, fk["parent"], fk, ev))
            pcols = fk["pcols"] or parent["pk"]
            if len(pcols) != len(fk["cols"]):
                continue
            if not (pcols == parent["pk"] or pcols in parent["uniques"] or pcols == d["later"]["pk"].get(parent["name"])):
                p_col = _col(parent, pcols[0]) if len(pcols) == 1 else None
                add("error", "fk_target", f"{fk['parent']}.{', '.join(pcols)} is not a primary key or UNIQUE",
                    f"{fk['parent']}.{', '.join(pcols)} na primary key hai na UNIQUE", ev,
                    f"A foreign key must point at something that names one parent row (lab: Msg 1776 There are no primary or "
                    f"candidate keys in the referenced table that match). Point it at {fk['parent']}'s primary key, or make "
                    f"{', '.join(pcols)} UNIQUE.",
                    "Foreign key primary key ya UNIQUE pe point kare (Msg 1776).",
                    [(p_col["attrs_span"][1], p_col["attrs_span"][1], " UNIQUE")] if p_col else [])
                continue
            for cc, pc in zip(fk["cols"], pcols):
                ccol, pcol = _col(t, cc), _col(parent, pc)
                if not ccol or not pcol:
                    continue
                if (ccol["base"], (ccol["args"] or "").replace(" ", "").lower()) == (pcol["base"], (pcol["args"] or "").replace(" ", "").lower()):
                    continue
                same_base = ccol["base"] == pcol["base"]
                add("error", "fk_type",
                    f"{t['raw']}.{cc} is {ccol['type_text'].upper()} but {fk['parent']}.{pc} is {pcol['type_text'].upper()}",
                    f"{t['raw']}.{cc} {ccol['type_text'].upper()} hai par {fk['parent']}.{pc} {pcol['type_text'].upper()}", ev,
                    "SQL Server wants both ends of a link to be exactly the same type and size: INT -> BIGINT was refused (lab: Msg "
                    "1778 is not the same data type) and so was NVARCHAR(20) -> NVARCHAR(10) (Msg 1753 not the same length or "
                    f"scale), which MySQL and PostgreSQL both accept. Make {cc} {pcol['type_text'].upper()}.",
                    f"SQL Server dono sire bilkul same type aur size chahta hai ({'Msg 1753' if same_base else 'Msg 1778'}). "
                    f"{cc} ko {pcol['type_text'].upper()} karo.",
                    [(ccol["type_span"][0], ccol["type_span"][1], pcol["type_text"].upper())])

        # ---- the child's column has no index (SQL Server makes none for a FOREIGN KEY)
        missing = [fk for fk in t["fks"] if fk["cols"] and fk["parent"] in tables and pos[fk["parent"]] <= pos[tn]
                   and not _led(t, d, fk["cols"][0])]
        stmts = [f"CREATE INDEX {('ix_' + t['name'] + '_' + '_'.join(fk['cols']))[:60]} ON {t['raw']} ({', '.join(fk['cols'])});"
                 for fk in missing]
        at = t["stmt_end"]
        lead = "" if at > 0 and sql[at - 1:at] == ";" else ";"
        for k, (fk, stmt) in enumerate(zip(missing, stmts)):
            add("check", "fk_no_index", f"{t['raw']}.{', '.join(fk['cols'])} links to {fk['parent']} but has no index",
                f"{t['raw']}.{', '.join(fk['cols'])} {fk['parent']} se juda hai par index nahi",
                f"{t['raw']} ({', '.join(fk['cols'])}) REFERENCES {fk['parent']}",
                f"SQL Server indexes the parent's key but never the child's column (lab: sys.indexes showed only the primary key). "
                f"Without it every join from {fk['parent']} to {t['raw']}, and every DELETE in {fk['parent']}, reads the whole of "
                f"{t['raw']}. Worth adding: {stmt}",
                f"SQL Server child column pe index khud nahi banata. Jodo: {stmt}",
                [(at, at, lead + "".join("\n" + x for x in stmts))] if k == 0 else [])

    # ---- cascades that loop or reach one table two ways (SQL Server refuses the foreign key that would make the second path)
    reach: dict[str, set] = {}
    seen_paths: dict[tuple, int] = {}
    for child, parent, fk, ev in cascades:
        why = None
        if child == parent:
            why = "points back at its own table"
        else:
            # paths from every table above parent (and parent itself) to child, before this link
            ups = {parent} | {a for a, kids in reach.items() if parent in kids}
            for a in ups:
                if child in reach.get(a, set()) or seen_paths.get((a, child)):
                    why = f"gives {a} a second cascading path to {child}"
                    break
        if why:
            m = CASCADE.search(ev)
            s0 = fk["span"][0] + m.start()
            add("error", "cascade_paths", f"{child}'s ON {m.group(1).upper()} {m.group(2).upper()} to {parent} {why}",
                f"{child} ka ON {m.group(1).upper()} {m.group(2).upper()} {parent} tak: {why}", ev,
                f"SQL Server refuses a cascading link that loops or gives one table two cascading paths from another, even where "
                f"MySQL and PostgreSQL accept it (lab: Msg 1785 may cause cycles or multiple cascade paths). Keep this link "
                f"without the cascade (NO ACTION, the default) and delete the child rows first, or in a trigger or a procedure.",
                f"SQL Server loop ya do cascade raaste mana karta hai (Msg 1785). Is link se cascade hatao; child rows pehle delete karo.",
                [(s0 - 1 if sql[s0 - 1:s0] == " " else s0, fk["span"][0] + m.end(), "")])
            continue
        for a in [parent] + [a for a, kids in reach.items() if parent in kids]:
            reach.setdefault(a, set()).add(child)
            reach[a] |= reach.get(child, set())
        seen_paths[(parent, child)] = 1
    return out


def _move_before(sql, parent, child, moved):
    """The edits that move the parent's CREATE TABLE up to just before the child's (once per parent)."""
    if parent["name"] in moved:
        return []
    moved.add(parent["name"])
    prev_end = len(sql[:parent["start"]].rstrip())
    return [(child["start"], child["start"], sql[parent["start"]:parent["end"]] + ";\n"), (prev_end, parent["stmt_end"], "")]


def _codes_only(sql: str, name: str) -> bool:
    """A CHECK (col IN ('pending', 'paid', ...)) with only plain-letter codes: no Hindi can ever be stored, so VARCHAR is right."""
    m = re.search(rf"\bcheck\s*\(\s*\[?{re.escape(name)}\]?\s+in\s*\(([^()]*)\)\s*\)", sql, re.I)
    if not m:
        return False
    vals = re.findall(r"N?'((?:[^']|'')*)'", m.group(1))
    return bool(vals) and all(v.isascii() for v in vals) and not re.search(r"\bN'", m.group(1))


def _col(t, name):
    from app.products.dbaba.sqlschema import _col as c

    return c(t, name)


def _led(t, d, col):
    from app.products.dbaba.sqlschema import _led as led

    return led(t, d, col)
