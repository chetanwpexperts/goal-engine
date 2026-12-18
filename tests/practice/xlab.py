"""The Excel lessons' lab: every example in excel_concepts.json is built as a workbook and worked out by LibreOffice.

For each lesson: the example's cells go in (a key like "Sheet2!B3" goes on that sheet; a value starting with "=" is a
formula, a value starting with "'" is a number typed as text), the lesson's formula goes in its cell, LibreOffice opens
the file and works out every formula, and the value it shows is compared with the expected one. The result is written
back into the lesson's "lab" field.

    python -m tests.practice.xlab            # prints each lesson and "problems: 0" when every example holds
    python -m tests.practice.xlab --write    # ... and stores the results in excel_concepts.json
"""

from __future__ import annotations

import csv
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PATH = ROOT / "app" / "products" / "sheetu" / "officeknow" / "excel_concepts.json"


def soffice() -> str | None:
    return shutil.which("soffice") or shutil.which("libreoffice")


def version() -> str:
    exe = soffice()
    out = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=60).stdout if exe else ""
    m = re.search(r"LibreOffice (\d+\.\d+)", out)
    return f"LibreOffice {m.group(1)}" if m else "LibreOffice"


# functions newer than Excel 2007 are stored in the file with the _xlfn. prefix, as Excel itself saves them
NEW_FUNCS = ["RANK.EQ", "RANK.AVG", "MAXIFS", "MINIFS", "IFS", "TEXTJOIN", "CONCAT", "XLOOKUP", "UNIQUE", "FILTER", "TEXTSPLIT",
             "SWITCH", "IFNA", "DAYS", "NETWORKDAYS.INTL"]


def xlfn(formula: str) -> str:
    for f in NEW_FUNCS:
        formula = re.sub(r"(?<![\w.])" + re.escape(f) + r"\(", "_xlfn." + f + "(", formula)
    return formula


def build(c: dict, path: str) -> None:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ex = c["example"]
    for key, v in ex["cells"].items():
        sheet, ref = key.split("!") if "!" in key else ("Sheet1", key)
        if sheet not in wb.sheetnames:
            wb.create_sheet(sheet)
        cell = wb[sheet][ref]
        if isinstance(v, str) and v.startswith("'"):
            cell.value = v[1:]
            cell.data_type = "s"
            cell.number_format = "@"
        else:
            cell.value = v
    ws[ex["at"]] = xlfn(ex["formula"])
    ws[ex["at"]].number_format = "General"
    wb.save(path)


def recalc(paths: list[str], outdir: str) -> dict:
    exe = soffice()
    prof = tempfile.mkdtemp(prefix="lo_prof_")
    subprocess.run([exe, f"-env:UserInstallation=file://{prof}", "--headless", "--convert-to",
                    "csv:Text - txt - csv (StarCalc):44,34,76,1,,0,false,true,false,false,false,-1", "--outdir", outdir, *paths],
                   capture_output=True, timeout=900)
    shutil.rmtree(prof, ignore_errors=True)
    out = {}
    for p in paths:
        stem = Path(p).stem
        sheets = {}
        for f in glob.glob(os.path.join(outdir, f"{stem}-*.csv")):
            with open(f, encoding="utf-8", newline="") as fh:
                sheets[Path(f).stem[len(stem) + 1:]] = list(csv.reader(fh))
        out[p] = sheets
    return out


def cell_value(rows: list[list[str]], ref: str) -> str:
    m = re.fullmatch(r"([A-Z]+)(\d+)", ref)
    col = 0
    for ch in m.group(1):
        col = col * 26 + ord(ch) - 64
    r, c = int(m.group(2)) - 1, col - 1
    if r >= len(rows) or c >= len(rows[r]):
        return ""
    return rows[r][c]


def same(got: str, want) -> bool:
    if isinstance(want, bool):
        return got.strip().upper() == ("TRUE" if want else "FALSE")
    if isinstance(want, (int, float)):
        try:
            return abs(float(got.replace(",", "")) - float(want)) <= max(0.006, abs(float(want)) * 1e-9)
        except ValueError:
            return False
    return got == str(want)


def run(write: bool = False) -> list[str]:
    data = json.loads(PATH.read_text(encoding="utf-8"))
    if not soffice():
        return ["LibreOffice is not installed"]
    eng = version()
    tmp = tempfile.mkdtemp(prefix="xlab_")
    paths = {}
    for c in data["concepts"]:
        if c["example"].get("skip"):
            continue
        p = os.path.join(tmp, f"x_{c['id']}.xlsx")
        build(c, p)
        paths[c["id"]] = p
    res = recalc(list(paths.values()), tmp)
    problems = []
    for c in data["concepts"]:
        if c["example"].get("skip"):
            c["lab"] = {"engine": eng, "ok": None, "note": c["example"]["skip"]}
            print(f"skip {c['id']:<22} {c['example']['skip']}")
            continue
        sheets = res.get(paths[c["id"]]) or {}
        rows = sheets.get("Sheet1") or []
        got = cell_value(rows, c["example"]["at"])
        ok = same(got, c["example"]["expect"])
        c["lab"] = {"engine": eng, "formula": c["example"]["formula"], "result": got, "ok": ok}
        if c.get("lab_note"):
            c["lab"]["note"] = c["lab_note"]
        print(("ok   " if ok else "FAIL ") + f"{c['id']:<22} {c['example']['formula']}  ->  {got!r}  (want {c['example']['expect']!r})")
        if not ok:
            problems.append(c["id"])
    shutil.rmtree(tmp, ignore_errors=True)
    if write and not problems:
        PATH.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("problems:", len(problems), problems or "")
    return problems


if __name__ == "__main__":
    sys.exit(1 if run("--write" in sys.argv) else 0)
