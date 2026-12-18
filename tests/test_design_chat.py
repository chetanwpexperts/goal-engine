"""DBaba designs a database from an idea, in the chat: English, Hinglish and Hindi, follow-ups on the same design, and one
question when no idea is named (app/products/dbaba/sqldesign.py)."""

from tests.test_ml import say


def test_an_idea_gets_its_design_in_each_language(client, ml_mode):
    en = say(client, "design a database for my online tiffin service idea")
    assert en["relation"] == "concept"
    assert en["reply"].startswith("Database design for your tiffin idea (MySQL):")
    assert "subscriptions" in en["reply"] and "payments" in en["reply"]
    assert "Same design for PostgreSQL" in en["options"]

    hl = say(client, "mere tiffin business ke liye database bana do")
    assert hl["reply"].startswith("Aapke tiffin idea ke liye database design")
    assert "Kharcha aur munafa jodo" in hl["options"]

    hi = say(client, "मेरे जिम के लिए डेटाबेस डिज़ाइन कर दो")
    assert hi["relation"] == "concept"
    assert hi["reply"].startswith("Aapke gym idea ke liye database design")
    assert "check_ins" in hi["reply"]


def test_follow_ups_change_the_same_design(client, ml_mode):
    first = say(client, "design a database for my online tiffin service idea")
    gid = first["goal"]["id"]
    pg = say(client, "Same design for PostgreSQL", gid)
    assert pg["goal"]["id"] == gid
    assert pg["reply"].startswith("Database design for your tiffin idea (PostgreSQL):")
    more = say(client, "Add expenses and profit", gid)
    assert more["reply"].startswith("Database design for your tiffin idea, with expenses and profit (PostgreSQL):")
    assert "expenses" in more["reply"]
    assert "Add expenses and profit" not in more["options"]


def test_no_idea_named_gets_one_question_then_the_design(client, ml_mode):
    ask = say(client, "design a database for my startup")
    assert ask["relation"] == "agent_plan"
    assert "Gym" in ask["options"] and "Tiffin delivery" in ask["options"]
    gym = say(client, "Gym", ask["goal"]["id"])
    assert gym["relation"] == "concept"
    assert "gym idea" in gym["reply"] and "check_ins" in gym["reply"]


def test_how_to_and_theory_questions_are_not_taken_as_a_design(client, ml_mode):
    from app.products.dbaba import sqldesign

    for t in ["how do I design a database", "what is a database schema", "connect my database",
              "डेटाबेस क्या होता है", "my query is slow", "create table orders (id int)"]:
        assert not sqldesign.is_request(t), t
