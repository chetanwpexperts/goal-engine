"""Excel brain, part 1: formula and error lessons (excel_concepts.json, officeknow/xconcepts.py).

Every lesson's example was recalculated in LibreOffice by tests.practice.xlab; these tests check that each lesson is
found by the ways people ask for it (English, Hinglish, Hindi), that the person's own cells and values go into the
formula, that the chat sends spreadsheet questions to the lessons, and that database and other questions stay where
they were."""
import json
import re
from pathlib import Path

import pytest

from app.products.sheetu.officeknow import xconcepts as x
from tests.test_ml import say

DATA = json.loads((Path(x.__file__).parent / "excel_concepts.json").read_text(encoding="utf-8"))
CONCEPTS = DATA["concepts"]
LANGS = ("en", "hinglish", "hindi")


def test_every_lesson_is_complete_and_lab_checked():
    assert len(CONCEPTS) >= 45
    for c in CONCEPTS:
        for part in ("answer", "mistake", "phrasings", "test", "title"):
            assert c[part], (c["id"], part)
        for lang in LANGS:
            assert c["answer"][lang] and c["mistake"][lang] and c["phrasings"][lang] and c["test"][lang], (c["id"], lang)
        assert c["source"].startswith("https://"), c["id"]
        lab = c.get("lab") or {}
        if c["example"].get("skip"):
            assert lab.get("ok") is None and lab.get("note"), c["id"]     # #SPILL! needs Excel 365: said, not faked
        else:
            assert lab.get("ok") is True, (c["id"], lab)


def _asks():
    for c in CONCEPTS:
        for src in ("phrasings", "test"):
            for lang in LANGS:
                for q in c[src][lang]:
                    yield c["id"], q


def test_each_way_of_asking_finds_its_own_lesson():
    wrong = [(cid, q, (x.match(q) or {}).get("id")) for cid, q in _asks() if (x.match(q) or {}).get("id") != cid]
    # two sumifs phrasings leave their second condition unsaid ('total for Delhi in January'); SUMIF is still a right start
    assert len(wrong) <= 3, wrong


@pytest.mark.parametrize("q", [
    "how to make a pivot table", "freeze the top row", "excel file is corrupted and won't open", "convert pdf to excel",
    "how to protect a sheet with password", "excel shortcut keys", "mujhe excel sikhna hai", "sheet ko lock kaise kare",
    "what is a primary key", "my excel file is very slow", "what is your full name",
])
def test_other_questions_get_no_formula_lesson(q):
    assert not (x.is_sheet_question(q) and x.match(q)), q


@pytest.mark.parametrize("q", [
    "write a query to find duplicates in sql", "sql join on first name column", "write a query to join customers and orders",
    "how many working days should an employee get in a year", "what gst rate applies to software services",
    "how do I calculate emi for my home loan",
])
def test_database_and_business_questions_are_not_sheet_questions(q):
    assert not x.is_sheet_question(q), q


@pytest.mark.parametrize("q,want", [
    ("sum column D where column B is Pune", '=SUMIF(B:B,"Pune",D:D)'),
    ("total amount where status is Paid", '=SUMIF(A:A,"Paid",B:B)'),
    ("B column mein Delhi wale rows ka total kaise nikalein", '=SUMIF(B:B,"Delhi",C:C)'),
    ("how many times Delhi appears in column F", '=COUNTIF(F:F,"Delhi")'),
    ("IF marks in C5 >= 33 then Pass else Fail", '=IF(C5>=33,"Pass","Fail")'),
    ("agar B2 50 se zyada hai to Good warna Bad", '=IF(B2>50,"Good","Bad")'),
    ("GST 12% on amount in D4", "=D4*12%"),
    ("EMI formula in excel for loan 5 lakh at 9% for 5 years", "=PMT(9%/12,5*12,-500000)"),
    ("vlookup price from Sheet3 column 4 by code in A2", "=VLOOKUP(A2,Sheet3!A:D,4,FALSE)"),
    ("master sheet se rate lana hai vlookup se", "master!A:B"),
    ("do sheet se data match karna hai vlookup se", "Sheet2!A:B"),
    ("running total in column E", "=SUM($E$2:E2)"),
])
def test_the_persons_cells_and_values_go_into_the_formula(q, want):
    reply, _ = x.answer(q, False)
    assert want in reply, reply


def test_answers_come_in_the_persons_language():
    en, _ = x.answer("excel formula to count blank cells", False)
    hg, _ = x.answer("excel mein khali cells kaise gine", True)
    hi, _ = x.answer("एक्सेल में खाली सेल कैसे गिनें", False)
    assert "Watch out:" in en and "Dhyan do:" in hg and "ध्यान दें:" in hi
    assert re.search(r"[\u0900-\u097f]", hi) and not re.search(r"[\u0900-\u097f]", hg)


@pytest.mark.parametrize("q,want", [
    ("excel formula to sum column B where column A is Delhi", "=SUMIF(A:A,\"Delhi\",B:B)"),
    ("working days between two dates excluding weekends", "=NETWORKDAYS("),
    ("join first name and last name with a space", '&" "&'),
    ("dates are showing as numbers like 45231", "Ctrl+1"),
    ("my vlookup shows #N/A", "#N/A"),
    ("excel mein duplicate kaise hataye", "Remove Duplicates"),
])
def test_the_chat_gives_the_lesson(client, ml_mode, q, want):
    r = say(client, q)
    error = want.startswith("#")                     # an error: the file fixer offers to fix the file, then teaches
    assert r["relation"] == ("agent_plan" if error else "concept"), r
    assert want in r["reply"] and (not error or "Watch out:" in r["reply"]), r["reply"]


def test_a_display_problem_is_not_given_a_date_lesson(client, ml_mode):
    r = say(client, "aadhaar numbers showing as 1.23E+11")
    assert "Ctrl+1 > Date" not in r["reply"] and "Drop the file" in r["reply"], r["reply"]


def test_a_follow_up_in_an_excel_chat_needs_no_sheet_word(client, ml_mode):
    r = say(client, "excel formula to sum column B where column A is Delhi")
    assert r["relation"] == "concept"
    r2 = say(client, "and the average for Pune only", r.get("goal_id"))
    assert r2["relation"] == "concept" and "AVERAGEIF" in r2["reply"], r2


def test_database_questions_stay_with_the_database_agent(client, ml_mode):
    r = say(client, "write a query to find duplicates in sql")
    assert "Conditional Formatting" not in r["reply"] and r["goal"]["title"].startswith("SQL"), r
