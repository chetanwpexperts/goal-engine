"""Advanced SQL questions in the chat: a taught topic gets its lab-proven answer for the person's own tables and
database; anything else advanced gets an honest 'not yet' and is kept to learn; ordinary questions are left alone."""

import pytest

from app.products.dbaba import sqlexpert as X
from tests.practice.expert import questions as Q
from tests.test_ml import say

ALL4 = "Checked on MySQL 8, MariaDB, PostgreSQL, SQL Server."


def fresh(client):
    client.post("/api/new-chat")
    client.cookies.clear()


@pytest.mark.parametrize("topic", sorted(Q.TOPICS))
def test_each_taught_topic_answers_with_its_proof(client, ml_mode, topic):
    fresh(client)
    r = say(client, Q.TOPICS[topic])
    tp = next(t for t in X.TOPICS if t["id"] == topic)
    assert X.match(Q.TOPICS[topic])["topic"] == topic
    assert ALL4 in r["reply"], r["reply"]
    assert "haven't been taught" not in r["reply"]
    assert tp["id"] and r["goal"]["title"].startswith("SQL: ")


def test_answers_use_the_persons_own_tables(client, ml_mode):
    fresh(client)
    r = say(client, Q.QUEUE)
    assert "xl_tasks" in r["reply"] and "SKIP LOCKED" in r["reply"]
    fresh(client)
    r = say(client, Q.HIERARCHY)
    assert "xl_staff" in r["reply"] and "manager_id" in r["reply"]


def test_named_database_gets_its_own_sql(client, ml_mode):
    fresh(client)
    r = say(client, Q.QUEUE + " We run PostgreSQL 16.")
    assert "PostgreSQL:" in r["reply"] and "READ COMMITTED" not in r["reply"]
    fresh(client)
    r = say(client, Q.UPSERT.replace("MySQL 8.0.20+ alias syntax", "SQL Server way to do it") + " This is on SQL Server 2022.")
    assert "SQL Server:" in r["reply"] and "UPDLOCK" in r["reply"] and "ON DUPLICATE KEY" not in r["reply"].split("SQL Server:")[1]


def test_mysql_queue_runs_under_read_committed(client, ml_mode):
    fresh(client)
    r = say(client, Q.QUEUE + " This is MySQL 8.4.")
    assert "SET TRANSACTION ISOLATION LEVEL READ COMMITTED" in r["reply"]


def test_int_and_bigint_ids_are_told_apart():
    big = X.reply(X.match(Q.UPSERT), Q.UPSERT)[0]
    small = X.reply(X.match(Q.UPSERT_INT), Q.UPSERT_INT)[0]
    assert "only cosmetic" in big and "2,147,483,647" not in big
    assert "2,147,483,647" in small and "only cosmetic" not in small


ADVANCED_NOT_TAUGHT = [
    "Explain how PostgreSQL's visibility map, HOT updates and autovacuum freeze interact on a table xl_audit(id, payload) "
    "with 50 million rows, and write the settings and queries to stop transaction ID wraparound before it happens.",
    "Design a sharding strategy for a MySQL table xl_events(tenant_id, event_ts, body) holding 4 billion rows, and write "
    "the query and index plan for cross-shard pagination with stable ordering when tenants move between shards.",
]


@pytest.mark.parametrize("text", ADVANCED_NOT_TAUGHT)
def test_untaught_advanced_question_gets_an_honest_not_yet(client, ml_mode, text):
    fresh(client)
    r = say(client, text)
    assert "haven't been taught" in r["reply"], r["reply"]
    assert "Checked on" not in r["reply"]


def test_hinglish_question_gets_a_hinglish_answer(client, ml_mode):
    fresh(client)
    hl = ("Mujhe batao: xl_tasks(id, status, prio, due_at) table se 20 concurrent worker threads ke liye atomic query "
          "banana hai jo up to 5 pending tasks fetch and mark kare, highest prio first, due_at <= NOW(), zero lock waits, "
          "koi task do baar process na ho.")
    r = say(client, hl)
    assert "chalaa kar check kiya" in r["reply"], r["reply"]


ORDINARY = [
    "what is a primary key",
    "write a query to get top 5 customers by total sales from orders",
    "SELECT * FROM orders WHERE YEAR(created_at) = 2025",
    "mysql me index kaise banate hain",
    "difference between WHERE and HAVING",
]


@pytest.mark.parametrize("text", ORDINARY)
def test_ordinary_questions_are_not_taken(client, ml_mode, text):
    assert X.match(text) is None
    fresh(client)
    r = say(client, text)
    assert "haven't been taught" not in r["reply"] and "Checked on MySQL 8, MariaDB" not in r["reply"]


def test_off_topic_long_question_is_not_taken():
    text = ("Write a detailed marketing plan for my bakery with weekly social media posts, a budget table, and the best "
            "times to post on Instagram, plus how to measure growth over three months.")
    assert X.match(text) is None


# ---------------------------------------------------------------- batch 2: PostgreSQL features
@pytest.mark.parametrize("topic", sorted(Q.PG_TOPICS))
def test_each_postgresql_topic_answers_with_its_proof(client, ml_mode, topic):
    fresh(client)
    r = say(client, Q.PG_TOPICS[topic])
    assert X.match(Q.PG_TOPICS[topic])["topic"] == topic
    assert "PostgreSQL:" in r["reply"] and "Checked on PostgreSQL." in r["reply"], r["reply"]


def test_postgresql_feature_asked_for_another_database_says_so(client, ml_mode):
    fresh(client)
    r = say(client, Q.EXCL + " We are on MySQL 8.")
    assert "This is a PostgreSQL feature" in r["reply"] and "MySQL 8 version isn't taught yet" in r["reply"]
    assert "Checked on PostgreSQL." in r["reply"] and "Checked on MySQL" not in r["reply"]


def test_postgresql_topics_keep_their_own_words():
    big = X.reply(X.match(Q.PATHS), Q.PATHS)[0]
    assert "'BOM'" in big and "'SFO'" in big and "xl_links" in big and "hops < 3" in big
    js = X.reply(X.match(Q.JSONPATH), Q.JSONPATH)[0]
    assert '@.kind == "refund" && @.state == "DONE"' in js and "$.steps[*]" in js
