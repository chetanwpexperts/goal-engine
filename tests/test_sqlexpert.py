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


# ---------------------------------------------------------------- batch 3: MariaDB features (and their neighbours)
CHECKED_ON = {"system_versioning_asof": "MariaDB", "connect_by_breadcrumb": "MariaDB", "delete_returning": "MariaDB, PostgreSQL",
              "sequence_prev_value": "MariaDB", "json_generated_index": "MariaDB, MySQL 8",
              "percentile_window": "MariaDB, SQL Server, PostgreSQL", "semijoin_strategies": "MariaDB",
              "period_without_overlaps": "MariaDB", "intersect_precedence": "MySQL 8, MariaDB, PostgreSQL, SQL Server"}


@pytest.mark.parametrize("topic", sorted(Q.MD_TOPICS))
def test_each_mariadb_topic_answers_with_its_proof(client, ml_mode, topic):
    fresh(client)
    r = say(client, Q.MD_TOPICS[topic])
    assert X.match(Q.MD_TOPICS[topic])["topic"] == topic
    assert f"Checked on {CHECKED_ON[topic]}." in r["reply"], r["reply"]


def test_mariadb_topics_keep_their_own_words():
    seq = X.reply(X.match(Q.SEQ), Q.SEQ)[0]
    assert "START WITH 500 INCREMENT BY 10" in seq and "xl_invoices (invoice_id)" in seq and "xl_invoice_log" in seq
    tree = X.reply(X.match(Q.CONNECT), Q.CONNECT)[0]
    assert "c.up_id = p.folder_id" in tree and "' / '" in tree and "1064" in tree
    semi = X.reply(X.match(Q.SEMI), Q.SEMI)[0]
    assert "xl_people AS c" in semi and "o.mins > 30" in semi
    pct = X.reply(X.match(Q.PCT), Q.PCT)[0]
    assert "PERCENTILE_CONT(0.9)" in pct and "p90_wait_ms" in pct
    gone = X.reply(X.match(Q.DELRET), Q.DELRET)[0]
    assert "RETURNING member_id, login_id;" in gone


def test_feature_named_for_another_database_gets_that_ones_sql_or_says_so():
    def ans(text):
        return X.reply(X.match(text), text)[0]
    pg = ans(Q.PCT + " We use PostgreSQL.")
    assert "GROUP BY route" in pg and "OVER (PARTITION" not in pg
    assert "AVG(wait_ms * 1.0)" in ans(Q.PCT + " On SQL Server.")
    my = ans(Q.JSONIDX + " This is MySQL 8.")
    assert "stays as it is" in my and "WHERE JSON_VALUE(spec, '$.maker') = 'Acme'" in my
    ver = ans(Q.VERSIONED.replace("a MariaDB ", "a ") + " We are on PostgreSQL.")
    assert "This is a MariaDB feature" in ver and "The PostgreSQL version isn't taught yet" in ver
    per = ans(Q.PERIOD.replace("In MariaDB, d", "D") + " Our database is SQL Server.")
    assert "The SQL Server version isn't taught yet" in per


def test_gtid_domains_are_not_taught_yet(client, ml_mode):
    fresh(client)
    text = ("Explain what the three parts of a MariaDB GTID mean and why two primaries writing at once need different "
            "gtid_domain_id values in multi-source replication.")
    r = say(client, text)
    assert "haven't been taught" in r["reply"], r["reply"]


@pytest.mark.parametrize("text", [
    "-- monthly report\nSELECT customer_id, SUM(amount) FROM orders GROUP BY customer_id ORDER BY 2 DESC",
    "ERROR 1055 (42000): Expression #2 of SELECT list is not in GROUP BY clause and contains nonaggregated column 'x.y'",
    "------------------------\nLATEST DETECTED DEADLOCK\n------------------------\n*** (1) TRANSACTION:\nUPDATE a SET b = 1",
    "WITH recent AS (SELECT * FROM orders WHERE created_at > NOW() - INTERVAL 7 DAY) SELECT customer_id, "
    "COUNT(*) FROM recent GROUP BY customer_id HAVING COUNT(*) > 3 ORDER BY 2 DESC LIMIT 10",
])
def test_pasted_queries_errors_and_reports_are_not_exam_questions(text):
    assert X.match(text) is None


@pytest.mark.parametrize("topic", sorted(Q.STD_TOPICS))
def test_each_standard_sql_topic_answers_with_its_proof(client, ml_mode, topic):
    fresh(client)
    r = say(client, Q.STD_TOPICS[topic])
    assert X.match(Q.STD_TOPICS[topic])["topic"] == topic
    assert ALL4 in r["reply"], r["reply"]


def test_standard_sql_topics_keep_their_own_words():
    def ans(text):
        return X.reply(X.match(text), text)[0]
    assert "NOT EXISTS (SELECT 1 FROM xl_leavers AS y WHERE y.emp_ref = x.emp_id)" in ans(Q.NOTIN)
    assert "xl_core_courses" in ans(Q.DIVIDE) and "COUNT(DISTINCT" in ans(Q.DIVIDE)
    merged = ans(Q.MERGEIV)
    assert "MAX(check_out) OVER (PARTITION BY guest_id" in merged and "LAG(" not in merged.split("Common mistake")[0]
    assert "ORDER BY paid_on, pay_id" in ans(Q.FRAMES)
    assert "UNBOUNDED FOLLOWING" in ans(Q.FIRSTLAST)
    assert "ELSE 0.00" in ans(Q.XTAB) and "grand_total" in ans(Q.XTAB)
    assert "cnt / 2.0" in ans(Q.MEDIAN)


def test_scd2_gives_merge_on_sql_server_and_two_steps_elsewhere():
    def ans(text):
        return X.reply(X.match(text), text)[0]
    ms = ans(Q.SCD2.replace("We use PostgreSQL 16.", "We use SQL Server."))
    assert "MERGE xl_dim_plans" in ms and "OUTPUT $action" in ms
    for name in ("MySQL 8", "MariaDB", "PostgreSQL 16"):
        two = ans(Q.SCD2.replace("We use PostgreSQL 16.", f"We use {name}."))
        assert "MERGE" not in two.split("Common mistake")[0].split(":\n", 1)[1] or name == "PostgreSQL 16"
        assert "UPDATE xl_dim_plans" in two and "INSERT INTO xl_dim_plans" in two


def test_one_column_tables_are_read():
    assert "xl_shops" in X.tables("Find every row in table xl_shops (id) that has no sale in xl_sales_rows (shop_id).")[0]
    assert not any(t.lower() in ("row_number", "last_value") for t in X.tables(
        "Use ROW_NUMBER(x) and LAST_VALUE(y) on xl_marks (batch_id, mark).")[0])


@pytest.mark.parametrize("text, topic", [
    (Q.MEDIAN, "median_rownumber"),
    (Q.XTAB + " I need it as an Excel sheet.", None),
])
def test_close_topics_stay_apart(text, topic):
    got = X.match(text)
    assert (got or {}).get("topic") != "percentile_window"
    if topic:
        assert got["topic"] == topic
    else:
        assert got is None or got["topic"] != "crosstab_zero"


# ---------------------------------------------------------------- the person's own names, given in prose
OWN_LABEL = {"top_n_per_group": "postgresql", "exclusion_no_overlap": "postgresql", "write_skew_ssi": "postgresql",
             "partial_unique_nulls": "postgresql", "relational_division": "mysql", "system_versioning_asof": "mariadb",
             "json_generated_index": "mariadb", "cte_move_rows": "postgresql", "intersect_precedence": "mariadb",
             "not_in_null": "sqlserver", "period_without_overlaps": "mariadb", "delete_returning": "mariadb",
             "sequence_prev_value": "mariadb", "deadlock_order": "mysql", "sargable_index": "mysql"}

# what the SQL must hold (all of it) and must not hold, for each question in Q.OWN
OWN_WANT = {
    "top_n_per_group": (["RANK() OVER (PARTITION BY genre_id ORDER BY score DESC)", "FROM xl_games", "rk <= 2",
                         "FETCH FIRST 2 ROWS WITH TIES", "ON xl_games (genre_id, score DESC)"], ["ROW_NUMBER"]),
    "exclusion_no_overlap": (["ALTER TABLE xl_bench_slots", "CHECK (finishes_at > begins_at)",
                              "bench_no WITH =, tsrange(begins_at, finishes_at) WITH &&"], ["CREATE TABLE"]),
    "write_skew_ssi": (["SERIALIZABLE", "FROM xl_patrol WHERE on_patrol", "SET on_patrol = false", "FOR UPDATE"],
                       ["ACTIVE"]),
    "partial_unique_nulls": (["ON xl_cards (member_id) WHERE is_primary", "UNIQUE INDEX xl_members_phone_key ON xl_members (phone)"],
                             ["deleted_at"]),
    "relational_division": (["FROM xl_chef_dishes AS c", "SELECT 1 FROM xl_menu_needed AS r", "x.dish_no = r.dish_no",
                             "COUNT(DISTINCT c.dish_no) = (SELECT COUNT(DISTINCT dish_no) FROM xl_menu_needed)"], []),
    "system_versioning_asof": (["ALTER TABLE xl_rates ADD SYSTEM VERSIONING",
                                "FOR SYSTEM_TIME AS OF TIMESTAMP '2025-06-05 15:00:00'", "FOR SYSTEM_TIME ALL"],
                               ["CREATE TABLE"]),
    "json_generated_index": (["ALTER TABLE xl_logs", "JSON_VALUE(body, '$.city')", "ADD INDEX idx_xl_logs_city (city)"], []),
    "cte_move_rows": (["DELETE FROM xl_shipments", "shipped_at < '2023-01-01'", "INSERT INTO xl_shipments_old",
                       "SELECT COUNT(*) AS archived FROM saved"], ["status", "customer_id"]),
    "intersect_precedence": (["SELECT phone FROM xl_l1", "SELECT phone FROM xl_l2", "SELECT phone FROM xl_l3"], []),
    "not_in_null": (["SELECT emp_no FROM xl_staff WHERE emp_no NOT IN (SELECT emp_no FROM xl_leavers)",
                     "FROM xl_staff AS x", "FROM xl_leavers AS y WHERE y.emp_no = x.emp_no", "WHERE emp_no IS NOT NULL"],
                    []),
    "period_without_overlaps": (["ALTER TABLE xl_tariffs", "ADD PERIOD FOR app_period (valid_from, valid_to)",
                                 "(meter_id, app_period WITHOUT OVERLAPS)", "UPDATE xl_tariffs FOR PORTION OF app_period"],
                                ["CREATE TABLE"]),
    "delete_returning": (["DELETE FROM xl_tokens", "expires_at < NOW()", "RETURNING *"], []),
    "sequence_prev_value": (["CREATE SEQUENCE xl_invoice_seq", "INSERT INTO xl_invoices (invoice_id)",
                             "NEXT VALUE FOR xl_invoice_seq", "INSERT INTO xl_invoice_lines (invoice_id)",
                             "PREVIOUS VALUE FOR xl_invoice_seq"], ["SEQUENCE and ", "order_seq"]),
    "deadlock_order": (["FROM xl_purses WHERE purse_no IN (3, 8) ORDER BY purse_no FOR UPDATE",
                        "SET amt = amt + 5 WHERE purse_no = 3"], [" id "]),
    "sargable_index": (["SELECT * FROM xl_bills WHERE paid_on >= '2024-01-01' AND paid_on < '2025-01-01' AND shop_id = 9;"],
                       ["YEAR(", "INCLUDE", "still"]),
}


def own(topic):
    from tests.practice.expert.test_expert_lab import built

    return built(Q.OWN[topic], topic, OWN_LABEL[topic])


@pytest.mark.parametrize("topic", sorted(OWN_WANT))
def test_own_names_in_prose_are_used_exactly(topic):
    assert X.match(Q.OWN[topic])["topic"] == topic
    a = own(topic)
    has, hasnt = OWN_WANT[topic]
    for s in has:
        assert s in a["sql"], (s, a["sql"])
    for s in hasnt:
        assert s not in a["sql"], (s, a["sql"])


def test_deadlock_from_prose_speaks_of_the_persons_key_and_claims_no_example():
    pts = own("deadlock_order")["points"]
    for lang in ("en", "hinglish", "hindi"):
        text = " ".join(pts[lang])
        assert "purse_no" in text and "In your example" not in text, text
        assert "lowest id" not in text and "chhoti id" not in text


def test_sargable_names_the_existing_index_and_adds_no_covering_one():
    a = own("sargable_index")
    en = " ".join(a["points"]["en"])
    assert "The index on xl_bills (shop_id, paid_on)" in en
    assert "CREATE INDEX" not in a["sql"]


def test_prose_aliases_and_not_in_resolve_to_the_real_tables():
    tabs, _ = X.tables("SELECT a.id FROM xl_writers AS a WHERE a.id NOT IN (SELECT b.writer_id FROM xl_novels AS b) "
                       "returns nothing on MySQL. Why?")
    assert "writer_id" in tabs.get("xl_novels", []), tabs
    assert "a" not in tabs and "b" not in tabs, tabs
    a = own("not_in_null")
    assert "FROM xl_staff AS x\nWHERE NOT EXISTS (SELECT 1 FROM xl_leavers AS y" in a["sql"], a["sql"]


@pytest.mark.parametrize("cols,want", [(["note", "ref_no", "amount"], "ref_no"), (["code", "invoice_key", "x"], "invoice_key"),
                                       (["name", "id"], "id"), (["member_id", "id"], "member_id")])
def test_key_col_prefers_ids_then_reference_suffixes(cols, want):
    assert X.key_col(cols) == want
