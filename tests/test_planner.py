"""The startup planner: a few taps about a new idea, then a one-page plan, ending with a tap that designs its database
(app/products/planner/planner.py)."""

import pytest

from app.products.planner import planner as P
from tests.test_ml import say


def _walk(client, first, taps):
    r = say(client, first)
    gid = r["goal"]["id"]
    seen = [r]
    for t in taps:
        r = say(client, t, gid)
        seen.append(r)
    return gid, seen


def test_an_idea_in_english_gets_its_one_page_plan(client, ml_mode):
    gid, seen = _walk(client, "I want to start a tiffin service in Panchkula",
                      ["People (customers)", "₹1–5 lakh", "Just me", "Both"])
    assert [s["options"][0] for s in seen[:4]] == ["People (customers)", "Under ₹1 lakh", "Just me", "Online"]
    plan = seen[-1]
    assert plan["relation"] == "concept"
    text = plan["reply"]
    assert text.startswith("Startup plan: tiffin service in Panchkula")
    for part in ["Who pays:", "How it makes money:", "First version (₹1–5 lakh):", "Team (just you):",
                 "Budget split, for every ₹1 lakh:", "First 90 days:", "Numbers to watch each week:", "FSSAI", "Udyam",
                 "GST", "Plan for:"]:
        assert part in text, part
    assert plan["options"] == ["Design the database for my tiffin idea", "Change the budget", "Start a new plan"]
    assert plan["goal"]["title"] == "Startup plan: tiffin service in Panchkula"

    db = say(client, plan["options"][0], gid)                 # the last tap hands the idea to the database designer
    assert db["reply"].startswith("Database design for your tiffin idea")


def test_hinglish_with_no_idea_yet_asks_for_it_first(client, ml_mode):
    gid, seen = _walk(client, "mujhe apna business shuru karna hai",
                      ["Coaching classes", "Log (customers)", "₹1 lakh se kam", "2–3 log", "Dono"])
    assert seen[0]["reply"].startswith("Chaliye, plan banate hain") and "Coaching classes" in seen[0]["options"]
    plan = seen[-1]["reply"]
    assert plan.startswith("Startup plan: Coaching classes")
    assert "Pehle 90 din:" in plan and "Team (2–3 log):" in plan and "Budget kam hai" in plan
    assert seen[-1]["options"][0] == "Mere coaching idea ka database design karo"


def test_hindi_gets_its_plan(client, ml_mode):
    gid, seen = _walk(client, "मैं 3 लाख में सैलून खोलना चाहती हूँ", ["Log (customers)", "Sirf main"])
    assert seen[0]["options"] == ["Log (customers)", "Businesses", "Dono"]     # salon and budget known; a salon is local
    plan = seen[-1]
    assert plan["relation"] == "concept" and "Pehla version (₹1–5 lakh)" in plan["reply"]
    assert "Shop & Establishment" in plan["reply"]


def test_answers_given_up_front_skip_their_questions(client, ml_mode):
    r = say(client, "I want to start a salon with 3 lakh budget, just me")
    gid = r["goal"]["id"]
    assert r["options"] == ["People (customers)", "Businesses", "Both"]     # idea, budget, team and place are known
    plan = say(client, "People (customers)", gid)
    assert plan["relation"] == "concept" and "Team (just you)" in plan["reply"] and "Shop & Establishment" in plan["reply"]


def test_change_the_budget_and_start_again(client, ml_mode):
    gid, seen = _walk(client, "I have an idea for an app that tracks water usage in apartments",
                      ["Businesses", "Under ₹1 lakh", "2–3 people"])
    assert seen[-1]["relation"] == "concept" and "software / app" in seen[-1]["reply"]
    ask = say(client, "Change the budget", gid)
    assert ask["options"][0] == "Under ₹1 lakh"
    again = say(client, "Over ₹25 lakh", gid)
    assert "First version (over ₹25 lakh)" in again["reply"]
    new = say(client, "Start a new plan", gid)
    assert new["reply"].startswith("Happy to plan it with you")


def test_a_question_mid_plan_about_something_else_is_let_go(client, ml_mode):
    r = say(client, "I have a startup idea")
    gid = r["goal"]["id"]
    assert r["reply"].startswith("Happy to plan it with you")
    other = say(client, "write a query to list customers who ordered last month", gid)
    assert not other["reply"].startswith("Who pays")


@pytest.mark.parametrize("text, want", [
    ("I want to start a tiffin service", True), ("i have a startup idea", True), ("business plan for my bakery", True),
    ("ghar se pickle bechne ka kaam shuru karna hai", True), ("naukri chhod ke chhota sa cafe kholna chahta hoon", True),
    ("मेरे पास एक स्टार्टअप आइडिया है", True), ("kaun sa business karu", True),
    ("my business is not doing well", False), ("design a database for my tiffin idea", False),
    ("how to start mysql server", False), ("my website is down", False), ("start the engine", False),
])
def test_what_counts_as_starting_something(text, want):
    assert P.is_request(text) is want


@pytest.mark.parametrize("text, band", [("₹1–5 lakh", "1to5"), ("50k", "lt1"), ("around 2 lakh", "1to5"), ("15 lakh", "5to25"),
                                        ("1 crore", "gt25"), ("Under ₹1 lakh", "lt1"), ("₹25 lakh se zyada", "gt25"),
                                        ("80000", "lt1"), ("300000", "1to5")])
def test_budget_bands(text, band):
    assert P.budget_of(text) == band


def test_every_kind_has_every_part_in_both_languages():
    for name, k in P.know()["kinds"].items():
        for f in ["value", "money", "test"]:
            assert len(k[f]) == 2 and all(k[f]), (name, f)
        assert set(k["first"]) == {"lean", "mid", "big"} and set(k["customer"]) == {"b2c", "b2b"}
        assert sum(s[2] for s in k["split"]) == 100, name
        assert len(k["roles"]) >= 3 and len(k["track"]) >= 3 and len(k["plan_for"]) >= 2, name
        for budget in ["lt1", "1to5", "5to25", "gt25"]:
            for team in ["1", "2to3", "4to10", "big"]:
                for hi in (False, True):
                    page = P.page({"idea": "x", "kind": name, "payer": "both", "budget": budget, "team": team,
                                   "where": "both", "hi": hi})
                    assert "Udyam" in page and "{" not in page, (name, budget, team, hi)
