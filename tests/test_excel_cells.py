"""The cells, columns and numbers a person names go into the formula (Excel paper 4 families)."""
from app.products.sheetu.officeknow import xconcepts as x


def f(q):
    return x.answer(q)[0]


def test_condition_and_amount_columns_named_with_a_bare_letter():
    assert '=MAXIFS(F:F,A:A,"South")' in f("highest sale amount for the South region, regions are in A and amounts in F")
    assert '=MINIFS(D:D,C:C,"Delhi")' in f("lowest price for the Delhi branch, branches in C and prices in D")


def test_months_named_go_into_edate():
    assert "=EDATE(A2,18)" in f("warranty ends 18 months after the purchase date in A2, how do I get that date in excel")
    assert "=EDATE(C5,24)" in f("add 2 years to the date in C5 in excel")


def test_share_of_a_total_cell_is_fixed_with_dollars():
    out = f("what percent of the total target is each person's sale, sales in B and total in B20")
    assert "=B2/$B$20" in out and "example cells" not in out


def test_loan_cells_go_to_their_roles():
    out = f("monthly installment for a loan amount in B1, yearly interest in B2 and months in B3, excel formula")
    assert "=PMT(B2/12,B3,-B1)" in out and "example cells" not in out


def test_surname_also_gives_the_365_formula():
    assert '=TEXTAFTER(A2," ",-1)' in f("pull the surname out of a full name cell in excel")


def test_one_condition_uses_sumif_not_sumifs():
    out, c = x.answer("sum of sales where column A has region names and column B has sales for the North region")
    assert c["id"] == "sumif" and '=SUMIF(A:A,"North",B:B)' in out


def test_error_question_leads_with_the_fix(client, ml_mode):
    from tests.test_ml import say
    r = say(client, "my formula =A2+B2 is giving #VALUE! in excel")
    assert r["reply"].startswith("#VALUE!") and "Drop the file on the card" in r["reply"]
    r = say(client, "vlookup can't look to the left, the name I need is in column A and the id is in column D. what to use")
    assert r["relation"] == "concept" and "INDEX(" in r["reply"]
