"""Advanced questions for the expert lab, written fresh (not the benchmark's wording): other tables, other columns, other
numbers, so the answers are built from the question and not remembered. Every table is xl_-prefixed so it can't clash with
the shop tables already in the lab databases."""

SESSIONS = ("Given xl_clicks(member_id, clicked_at), give every member's sessions a number starting at 1. A new session "
            "starts when more than 30 minutes pass between two clicks of the same member. Write one query returning "
            "member_id, clicked_at and the session number.")
DEADLOCK = ("Two transactions run at the same time and deadlock:\n"
            "-- Tx1: UPDATE xl_wallets SET amount = amount - 70 WHERE wallet_id = 1;\n"
            "-- Tx2: UPDATE xl_wallets SET amount = amount - 30 WHERE wallet_id = 2;\n"
            "-- Tx1: UPDATE xl_wallets SET amount = amount + 70 WHERE wallet_id = 2;\n"
            "-- Tx2: UPDATE xl_wallets SET amount = amount + 30 WHERE wallet_id = 1;\n"
            "Explain how the database detects this deadlock, which transaction is rolled back, and rewrite the pattern "
            "with SELECT ... FOR UPDATE so it can't happen.")
SARGABLE = ("Table xl_sales has a composite index idx_sale (status, sold_at, shop_id). Explain why the query below does a "
            "full scan instead of an index range seek, and rewrite it so the composite index is used:\n\n"
            "SELECT shop_id, SUM(total)\nFROM xl_sales\nWHERE YEAR(sold_at) = 2025\n  AND status IN ('PAID', 'SHIPPED')\n"
            "GROUP BY shop_id;")
JSON_ROWS = ('Table xl_baskets(basket_id, doc) stores JSON like {"lines": [{"code": "A1", "units": 2, "cost": 15.5}, '
             '{"code": "B2", "units": 1, "cost": 40.0}]}. Using JSON_TABLE(), calculate the total revenue per code across '
             'all baskets where units >= 2.')
HIERARCHY = ("Given xl_staff(staff_id, manager_id, pay), write a recursive CTE that computes every person's management "
             "chain depth and the total pay of everyone under them, and terminates safely if bad data creates a circular "
             "reference (A manages B and B manages A).")
QUEUE = ("Design an atomic query for 20 concurrent worker threads to fetch and mark up to 5 pending tasks from "
         "xl_tasks(id, status, prio, due_at), highest prio first, where due_at <= NOW(), with zero lock waits and no task "
         "processed twice.")


def rr(action: str) -> str:
    then = {"UPDATE": "UPDATE xl_stock SET qty = qty + 1 WHERE kind = 'X'; followed by",
            "DELETE": "DELETE FROM xl_stock WHERE kind = 'X'; followed by",
            "": ""}[action]
    return ("Under the REPEATABLE READ isolation level, Transaction A executes SELECT COUNT(*) FROM xl_stock WHERE kind = 'X'; "
            "(returns 4). Transaction B inserts 2 new rows with kind = 'X' and commits. Transaction A then runs "
            f"{then} SELECT COUNT(*) FROM xl_stock WHERE kind = 'X';. What count does Transaction A see, and why?")


ROLLING = ("COUNT(DISTINCT member_id) OVER (ORDER BY visit_day RANGE BETWEEN INTERVAL 4 DAY PRECEDING AND CURRENT ROW) is "
           "not supported. Write an efficient query against xl_visits(visit_day, member_id) to compute exact 5-day rolling "
           "distinct member counts per date.")
UPSERT = ("Given xl_counters(id BIGINT AUTO_INCREMENT PRIMARY KEY, page VARCHAR(64) UNIQUE, views INT), explain why "
          "INSERT INTO xl_counters (page, views) VALUES ('home', 1) ON DUPLICATE KEY UPDATE views = views + 1; causes big "
          "auto-increment ID gaps under heavy traffic, and give the modern MySQL 8.0.20+ alias syntax.")
UPSERT_INT = UPSERT.replace("id BIGINT AUTO_INCREMENT", "id INT AUTO_INCREMENT")
TOPN = ("Using xl_teams(team_id, team_name) and xl_players(player_id, team_id, score), use a LATERAL derived table to fetch "
        "the top 2 highest-scoring players per team, including teams that currently have no players.")

TOPICS = {"sessions_from_gaps": SESSIONS, "deadlock_order": DEADLOCK, "sargable_index": SARGABLE, "json_array_rows": JSON_ROWS,
          "hierarchy_cycles": HIERARCHY, "skip_locked_queue": QUEUE, "rr_snapshot_reads": rr("UPDATE"),
          "rolling_distinct": ROLLING, "upsert_autoinc_gaps": UPSERT, "top_n_per_group": TOPN}


# ---------------------------------------------------------------- batch 2: PostgreSQL (fresh wording, xl_ tables)
EXCL = ("Write the DDL for xl_desk_bookings(booking_id, desk_id, slot tstzrange) so that the database itself refuses two "
        "bookings of the same desk_id whose time ranges overlap. Include any extension that is needed.")
JSONPATH = ('Table xl_events(id, body jsonb) stores documents like {"user": {"tier": "gold"}, "steps": [{"kind": "refund", '
            '"state": "DONE"}]}. Using the @? jsonpath operator, find rows where any step has kind "refund" and state '
            '"DONE", and give the best GIN index for it.')
SKEW = ("Nurses are stored in xl_rota(nurse_id, rota_day, state) and at least one nurse must stay 'ON' per day. Two nurses "
        "at the same moment run SELECT COUNT(*) ... WHERE state = 'ON' (both see 2) and each sets their own row to 'LEAVE'. "
        "Explain why REPEATABLE READ in PostgreSQL lets both through and how SERIALIZABLE stops it.")
LATEST = ("Given xl_meter(meter_id, read_at, kwh, signal), write a PostgreSQL query with DISTINCT ON for the latest reading "
          "per meter_id, ties broken by highest signal, and the index needed for an Index-Only Scan.")
MOVE = ("Write one atomic PostgreSQL statement with a data-modifying CTE that deletes rows from xl_tickets older than 3 "
        "years with state = 'CLOSED', inserts exactly those rows into xl_tickets_archive, and returns how many were archived "
        "per agent_id.")
PATHS = ("Using PostgreSQL's SEARCH DEPTH FIRST and CYCLE clauses on a recursive CTE over xl_links(src, dst, fare), list "
         "every path from 'BOM' to 'SFO' with at most 3 hops, flagging and stopping cycles.")
GSETS = ("Given xl_orders(zone, product, source, value), write one query giving subtotals for (zone, product), (source) and "
         "the grand total, with total value beside app-only value using FILTER (WHERE ...).")
PARTIAL = ("In PostgreSQL 15+, xl_members(id, phone, removed_at): active members (removed_at IS NULL) must have unique phone "
           "numbers, removed members may repeat phones, and among active members at most one may have a NULL phone. Write "
           "the index DDL.")
STATS = ("A query on xl_cars filters WHERE model = 'Swift' AND maker = 'Suzuki' and the PostgreSQL planner underestimates "
         "the rows because it treats the two columns as independent. Write the DDL that fixes the estimate.")
UPSERT_IF = ("Write a PostgreSQL INSERT ... ON CONFLICT (code) DO UPDATE for xl_prices(code, price, changed_at) that only "
             "updates when EXCLUDED.price differs from the stored price (to avoid dead tuples), and returns was_inserted "
             "using xmax.")
PG_TOPICS = {"exclusion_no_overlap": EXCL, "jsonpath_gin": JSONPATH, "write_skew_ssi": SKEW, "distinct_on_latest": LATEST,
             "cte_move_rows": MOVE, "graph_paths_cycle": PATHS, "grouping_sets_filter": GSETS,
             "partial_unique_nulls": PARTIAL, "extended_statistics": STATS, "upsert_if_changed": UPSERT_IF}

# ---------------------------------------------------------------- batch 3: MariaDB features (and their neighbours)
VERSIONED = ("Create a MariaDB system-versioned table xl_plans(plan_id INT PRIMARY KEY, monthly_fee DECIMAL(8,2)) WITH SYSTEM "
             "VERSIONING and show every plan's fee as it stood at '2025-03-01 12:30:00'.")
CONNECT = ("On MariaDB, with xl_folders(folder_id, up_id, label), use START WITH up_id IS NULL CONNECT BY NOCYCLE PRIOR "
           "folder_id = up_id to print each folder's path like Home / Docs / Tax with SYS_CONNECT_BY_PATH, and mark the "
           "folders that have no subfolders with CONNECT_BY_ISLEAF.")
DELRET = ("In one MariaDB statement, remove the rows of xl_logins(login_id, member_id, ends_at) whose ends_at is before "
          "NOW() and hand back the member_id and login_id of every removed row.")
DELRET_PG = DELRET.replace("MariaDB", "PostgreSQL")
SEQ = ("Make a MariaDB sequence called xl_inv_seq that begins at 500 and goes up by 10, then add a row to xl_invoices with "
       "NEXT VALUE FOR and a matching row to xl_invoice_log with PREVIOUS VALUE FOR.")
JSONIDX = ('xl_gadgets(id INT PRIMARY KEY, spec JSON) holds {"maker": "Acme", "ports": 4}. Add a generated column for maker '
           "and an index on it so that WHERE JSON_VALUE(spec, '$.maker') = 'Acme' is served by the index; the app's query "
           "should not change.")
PCT = ("For xl_calls(route, wait_ms), use PERCENTILE_CONT(0.9) WITHIN GROUP (ORDER BY wait_ms) OVER (PARTITION BY route) "
       "to show each route's P90 wait next to its average wait in one query.")
SEMI = ("On MariaDB, how does the optimizer run SELECT p.id FROM xl_people p WHERE p.id IN (SELECT v.person_id FROM "
        "xl_visits v WHERE v.mins > 30)? When does it pick Materialization over FirstMatch for this semi-join?")
PERIOD = ("In MariaDB, define xl_leases(lease_id INT, tenant_id INT, start_on DATE, end_on DATE, PERIOD FOR "
          "lease_time(start_on, end_on), PRIMARY KEY(lease_id, lease_time WITHOUT OVERLAPS)) and show how FOR PORTION OF "
          "lease_time changes the tenant for part of a lease.")
SETOPS = ("With tables xl_a, xl_b and xl_c (each has a column code), what does SELECT code FROM xl_a UNION SELECT code FROM "
          "xl_b INTERSECT SELECT code FROM xl_c return, given the order SQL applies set operators in? Also list the codes in "
          "xl_a that are in xl_b but not in xl_c.")
MD_TOPICS = {"system_versioning_asof": VERSIONED, "connect_by_breadcrumb": CONNECT, "delete_returning": DELRET,
             "sequence_prev_value": SEQ, "json_generated_index": JSONIDX, "percentile_window": PCT,
             "semijoin_strategies": SEMI, "period_without_overlaps": PERIOD, "intersect_precedence": SETOPS}

# ---------------------------------------------------------------- batch 4: standard SQL (my own wording and tables)
NOTIN = ("xl_staff(emp_id) holds 1, 2 and 3 and xl_leavers(emp_ref) holds 2 and a NULL. Why does SELECT emp_id FROM "
         "xl_staff WHERE emp_id NOT IN (SELECT emp_ref FROM xl_leavers) come back empty, and how do I write it safely?")
LOGORDER = ("In what logical order does the database evaluate the clauses of a SELECT, and why can't a column alias from "
            "the SELECT list be used in WHERE? My table is xl_sales(region, amount).")
DIVIDE = ("Given xl_student_courses(student_id, course) and xl_core_courses(course), list every student_id who has taken "
          "every course listed in xl_core_courses, even when that list changes.")
MERGEIV = ("xl_stays(guest_id, check_in, check_out) has overlapping and back-to-back date ranges per guest. Merge them "
           "into continuous ranges with window functions.")
FRAMES = ("What is the difference between SUM(fee) OVER (ORDER BY paid_on) and the same with ROWS BETWEEN UNBOUNDED "
          "PRECEDING AND CURRENT ROW when two payments in xl_payments(pay_id, paid_on, fee) share the same paid_on?")
SCD2 = ("Load xl_stage_plans(plan_code, price_band) into xl_dim_plans(plan_key, plan_code, price_band, valid_from, "
        "valid_to, is_current) as a slowly changing dimension type 2 when a band changes. We use PostgreSQL 16.")
FIRSTLAST = ("For xl_visits(visitor_id, seen_at, source), show each visitor's first source and last source in one "
             "query. Why does LAST_VALUE give the wrong answer by default?")
ANTI = ("Which is faster for finding xl_shops(id) rows with no xl_sales_rows(shop_id) rows: NOT EXISTS or LEFT JOIN "
        "... IS NULL, and does it matter whether shop_id is nullable? We run SQL Server.")
XTAB = ("From xl_monthly(team, mon, sales) where mon is in ('Jan','Feb','Mar'), build a cross-tab with one row per team, "
        "columns Jan, Feb, Mar and grand_total, showing 0.00 when a month is missing.")
MEDIAN = ("Compute the median of mark per batch_id in xl_marks(batch_id, mark) with ROW_NUMBER() and COUNT(*) OVER(), "
          "averaging the middle two when the count is even.")

STD_TOPICS = {"not_in_null": NOTIN, "logical_order": LOGORDER, "relational_division": DIVIDE, "interval_merge": MERGEIV,
              "range_vs_rows": FRAMES, "scd2_merge": SCD2, "first_last_value": FIRSTLAST, "anti_join": ANTI,
              "crosstab_zero": XTAB, "median_rownumber": MEDIAN}


# Questions in my own words that name the person's tables and columns in prose (no DDL): every answer has to use
# exactly those names, and its SQL has to run on the named database (test_expert_names.py).
OWN = {
    'top_n_per_group': ('From xl_games(genre_id, game_title, score) I need the top 2 scored games in each genre_id; when two '
                      'games tie on score both should be listed. Which query handles that, and when is LATERAL better?'),
    'exclusion_no_overlap': ('Lab benches on PostgreSQL: xl_bench_slots(bench_no, begins_at, finishes_at). Two people booked the '
                           'same bench for overlapping times. How do I make the database itself reject any overlapping booking '
                           'of the same bench_no?'),
    'write_skew_ssi': ('On PostgreSQL at least one guard must stay on patrol. Two guards each run SELECT COUNT(*) FROM '
                     'xl_patrol WHERE on_patrol and both see 2, then each sets their own row off patrol and commits. Now '
                     'nobody is on patrol. What is this anomaly and how do I stop it?'),
    'partial_unique_nulls': ('On PostgreSQL a member may have many xl_cards but only one with is_primary = true, and the phone '
                           'column in xl_members must be unique but can be NULL for many rows. How do I enforce both rules with '
                           'indexes?'),
    'relational_division': ('I need every chef who can cook ALL the dishes listed in xl_menu_needed(dish_no). The table '
                          "xl_chef_dishes(chef_id, dish_no) may hold duplicates. How do I write this 'for all' query in MySQL?"),
    'system_versioning_asof': ('We need a full history of changes on the xl_rates table in MariaDB so auditors can ask what a '
                             "customer's rate was on 5 June 2025 at 3 PM. How do I set up system-versioned tables and query a past"
                             ' point in time?'),
    'json_generated_index': ("Our MariaDB table xl_logs has a JSON column body and we filter on JSON_VALUE(body, '$.city') all the"
                           " time. It's slow. How do I index that JSON field with a generated column so the WHERE uses the "
                           'index?'),
    'cte_move_rows': ('On PostgreSQL I need to move all shipments shipped before 2023 from xl_shipments to xl_shipments_old'
                    ' in one atomic statement, so nothing is lost or copied twice. Can a data-modifying CTE do the delete'
                    ' and insert together?'),
    'intersect_precedence': ('On MariaDB I combine three lists: SELECT phone FROM xl_l1 UNION SELECT phone FROM xl_l2 INTERSECT '
                           'SELECT phone FROM xl_l3. The result surprised me. Which runs first, INTERSECT or UNION?'),
    'not_in_null': ('On SQL Server SELECT emp_no FROM xl_staff WHERE emp_no NOT IN (SELECT emp_no FROM xl_leavers) '
                  'returns zero rows, yet many staff never left. xl_leavers.emp_no has some NULLs. Why and how do I fix'
                  ' it?'),
    'period_without_overlaps': ('In MariaDB we keep tariff periods: xl_tariffs(meter_id, valid_from, valid_to, tariff). Two periods '
                              'of one meter must never overlap, and I want to change the tariff for only part of a period. How do '
                              'application-time periods handle this?'),
    'delete_returning': ('On MariaDB I clear old tokens with DELETE FROM xl_tokens WHERE expires_at < NOW(), and I want the '
                       'removed rows back in the same statement so I can log them. Is there a RETURNING clause for this?'),
    'sequence_prev_value': ('In MariaDB I insert an invoice into xl_invoices and then several lines into xl_invoice_lines that '
                          'must carry the same invoice number, and the number should come from one shared counter, not '
                          'AUTO_INCREMENT. How do I use a SEQUENCE and reuse the value just generated?'),
    'deadlock_order': ('Two refund workers on MySQL keep killing each other: one runs UPDATE xl_purses SET amt = amt + 5 '
                     'WHERE purse_no = 3 then purse_no = 8, the other updates 8 first and then 3. We get ERROR 1213 '
                     'deadlock found. Why does this happen and what is the proper fix?'),
    'sargable_index': ('Our MySQL query filters WHERE YEAR(paid_on) = 2024 AND shop_id = 9 on xl_bills, which has an index '
                     'on xl_bills(shop_id, paid_on), but EXPLAIN still shows a full table scan. Why is the composite index'
                     ' not used and how do I fix it?'),
}
