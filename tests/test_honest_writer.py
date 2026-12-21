"""The query writer never shows a query that leaves out part of the request.

Every value, number, named column, asked-for calculation and SQL word the person wrote must have a place in the query
it shows; otherwise the answer is "I can't build that one yet" (exam papers 2-5 found confident wrong answers here).
"""

import pytest

from app.products.dbaba import sqlwrite

LEFT_OUT = [
    # (request, a word the can't-build reason names)
    ("Write a query to calculate total revenue, minimum order value, maximum order value, and average order value for "
     "all 'Completed' orders.", "Completed"),
    ("Write a query to find all products priced between 500 and 2,000 whose product_name contains the word 'Pro'.", "priced"),
    ("Write a query to find all orders placed in the last 30 days from the current timestamp.", "which database"),
    ("Write a query to list cities that have more than 25 registered customers.", "have"),
    ("Write a query to detect orders where orders.total_amount does not match SUM(quantity * unit_price) in order_items.",
     "total_amount"),
    ("Write a query to find customers who signed up in 2025 but have placed zero orders so far (use NOT\nEXISTS ).",
     "NOT EXISTS"),
    ("Write a query to divide employees into 4 salary quartiles within each department using NTILE(4).", "NTILE"),
    ("Given a table of overlapping promotional discount periods promos(promo_id, start_date, end_date), write a query to "
     "detect any two promotions whose date ranges overlap.", ""),
    ("Write a query to find the first order and most recent order amount for every customer in a single row, breaking "
     "same-day ties using order_id.", ""),
    ("Fix this query meant to delete all 'Cancelled' orders from 2024: DELETE * FROM orders WHERE status = 'Cancelled' "
     "AND order_date LIKE '2024%';", "2024"),
]


@pytest.mark.parametrize("request_, named", LEFT_OUT)
def test_left_out_part_is_said_not_guessed(request_, named):
    res = sqlwrite.build(request_)
    assert not res["ok"], res.get("sql")
    assert named in res["cant"]


KEPT = [
    "write a query to list the 10 most expensive products",
    "write a query for customers who joined after 2024-01-01",
    "show orders where status is 'paid' or 'shipped'",
    "count orders per status",
    "decrease fee_paid of enrollments by 20% where status is 'active'",
    "write a query to display each employee's name alongside their direct manager's name",
    "display every department name and its employee count, ensuring departments with 0 employees appear with a count of 0",
]


@pytest.mark.parametrize("request_", KEPT)
def test_full_requests_still_built(request_):
    assert sqlwrite.build(request_)["ok"], request_


def test_reply_says_what_it_needs():
    text, res = sqlwrite.reply("Write a query to list cities that have more than 25 registered customers.")
    assert not res["ok"]
    assert text.startswith("I can't build that one yet") and "'have'" in text and "Here's the query" not in text


@pytest.mark.parametrize("text", [
    "find and fix the problems in this file",
    "check my spreadsheet for duplicates",
    "remove duplicate rows from my excel sheet",
    "clean up customers.xlsx",
])
def test_words_about_a_file_never_become_a_table(text):
    # 'the problems in this file' is about their file: 'problems' is not a table to SELECT from.
    assert not sqlwrite.is_request(text)


@pytest.mark.parametrize("text", [
    "list the employees whose salary is more than 50000",
    "show orders where status is open",
    "write a query to list customers in each city from the orders table",
])
def test_ordinary_query_requests_still_written(text):
    assert sqlwrite.is_request(text)


def test_file_talk_without_a_file_asks_for_the_file(client, ml_mode):
    from tests.test_ml import say
    r = say(client, "find and fix the problems in this file")
    assert "FROM problems" not in r["reply"]
    assert "Attach your Excel, CSV or Word file" in r["reply"]
