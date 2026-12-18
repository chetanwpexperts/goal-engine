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
