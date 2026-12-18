"""E2 (SQL Server), night 4: transaction scripts on SQL Server.

Each problem is a script a person might run on SQL Server, on the lab tables lab_tx (id, v) holding (1, 10) and lab_log (id,
note), empty (tests/practice/txnlab.py). The lab runs it on SQL Server 2022 the way sqlcmd does (one statement at a time) or,
where marked, as one batch the way an app or SSMS sends it; DBaba, told the database is SQL Server (rule A), must name what
goes wrong, and its corrected script must do what was meant there. Needs TEST_MSSQL_PORT for the lab parts.
"""
import os

import pytest

from app.products.dbaba import sqlcorrect, sqltxn
from app.products.dbaba.dbknow import engines as E
from tests.practice import txnlab as L

DUP = "INSERT INTO lab_tx VALUES (1, 99)"          # fails: id 1 is already there (a duplicate key)


def _batch(script: str) -> str:
    return "EXEC(N'" + script.replace("'", "''").replace(";\n", "; ") + "')"


# (id, script, words in the finding's title, one batch?, what the wrong script leaves, what the corrected one must leave)
P = [
    ("transfer_half_saved", f"BEGIN TRANSACTION;\nUPDATE lab_tx SET v = 20 WHERE id = 1;\n{DUP};\nINSERT INTO lab_log VALUES (1, 'paid');\nCOMMIT;",
     "doesn't undo it", True, {"v": 20, "log": 1}, {"v": 10, "log": 0}),
    ("two_writes_no_abort", f"BEGIN TRANSACTION;\nINSERT INTO lab_log VALUES (1, 'a');\n{DUP};\nCOMMIT;",
     "doesn't undo it", True, {"v": 10, "log": 1}, {"v": 10, "log": 0}),
    ("commit_no_begin", "UPDATE lab_tx SET v = 11 WHERE id = 1;\nCOMMIT;", "COMMIT with no transaction", False,
     {"v": 11, "errors": ["The COMMIT TRANSACTION request has no corresponding BEGIN TRANSACTION."]}, {"v": 11, "errors": []}),
    ("rollback_no_begin", "UPDATE lab_tx SET v = 11 WHERE id = 1;\nROLLBACK;", "ROLLBACK with no transaction", False,
     {"v": 11}, {"v": 10, "errors": []}),
    ("save_outside", "SAVE TRANSACTION a;\nUPDATE lab_tx SET v = 15 WHERE id = 1;\nROLLBACK TRANSACTION a;\nCOMMIT;",
     "SAVEPOINT with no transaction", False, {"v": 15}, {"v": 10, "errors": []}),
    ("savepoint_typo", "BEGIN TRANSACTION;\nUPDATE lab_tx SET v = 14 WHERE id = 1;\nSAVE TRANSACTION before_log;\n"
     "INSERT INTO lab_log VALUES (1, 'x');\nROLLBACK TRANSACTION befor_log;\nCOMMIT;", "No savepoint named", False,
     {"v": 14, "log": 1}, {"v": 14, "log": 0, "errors": []}),
    ("snapshot_late", "BEGIN TRANSACTION;\nUPDATE lab_tx SET v = 23 WHERE id = 1;\nSET TRANSACTION ISOLATION LEVEL SNAPSHOT;\n"
     "INSERT INTO lab_log VALUES (1, 'x');\nCOMMIT;", "SNAPSHOT after", False, {"v": 10}, {"v": 23, "log": 1, "errors": []}),
    ("create_db_inside", "BEGIN TRANSACTION;\nUPDATE lab_tx SET v = 24 WHERE id = 1;\nCREATE DATABASE lab_db_y;\nCOMMIT;",
     "CREATE DATABASE can't run inside", False,
     {"v": 24, "errors": ["CREATE DATABASE statement not allowed within multi-statement transaction."]}, {"v": 24, "errors": []}),
    ("never_ended", "BEGIN TRANSACTION;\nUPDATE lab_tx SET v = 19 WHERE id = 1;", "never ended", False,
     {"v": 10, "open": True}, {"v": 19, "open": False}),
    ("start_transaction", "START TRANSACTION;\nUPDATE lab_tx SET v = 25 WHERE id = 1;\nROLLBACK;", "BEGIN TRANSACTION", False,
     {"v": 25}, {"v": 10, "errors": []}),
    ("savepoint_words", "BEGIN TRANSACTION;\nUPDATE lab_tx SET v = 26 WHERE id = 1;\nSAVEPOINT s1;\nINSERT INTO lab_log VALUES (1, 'x');\n"
     "ROLLBACK TO s1;\nCOMMIT;", "SAVE TRANSACTION", False, {"v": 26, "log": 1}, {"v": 26, "log": 0, "errors": []}),
    ("no_txn_two_tables", "UPDATE lab_tx SET v = 22 WHERE id = 1;\nINSERT INTO lab_log VALUES (1, 'a');", "with no transaction", False,
     {"v": 22, "log": 1}, {"v": 22, "log": 1, "errors": []}),
]
# what SQL Server people write that is already right: no error or wrong finding about the transaction
GOOD = [
    "SET XACT_ABORT ON;\nBEGIN TRANSACTION;\nUPDATE lab_tx SET v = 31 WHERE id = 1;\nINSERT INTO lab_log VALUES (1, 'ok');\nCOMMIT TRANSACTION;",
    "SET XACT_ABORT ON;\nBEGIN TRY\nBEGIN TRANSACTION;\nUPDATE lab_tx SET v = 32 WHERE id = 1;\nINSERT INTO lab_log VALUES (1, 'ok');\n"
    "COMMIT;\nEND TRY\nBEGIN CATCH\nIF @@TRANCOUNT > 0 ROLLBACK;\nTHROW;\nEND CATCH",
    "BEGIN TRAN t1;\nUPDATE lab_tx SET v = 33 WHERE id = 1;\nCOMMIT TRAN t1;",
    "BEGIN TRANSACTION;\nUPDATE lab_tx SET v = 34 WHERE id = 1;\nSAVE TRANSACTION s1;\nUPDATE lab_tx SET v = 35 WHERE id = 1;\n"
    "ROLLBACK TRANSACTION s1;\nCOMMIT;",
    "SET TRANSACTION ISOLATION LEVEL SERIALIZABLE;\nBEGIN TRANSACTION;\nUPDATE lab_tx SET v = 36 WHERE id = 1;\nCOMMIT;",
    "BEGIN TRANSACTION;\nUPDATE lab_tx SET v = 37 WHERE id = 1;\nCREATE TABLE lab_tx2 (a INT);\nCOMMIT;",
]


@pytest.fixture(scope="module")
def ms():
    if not os.environ.get("TEST_MSSQL_PORT"):
        pytest.skip("needs SQL Server (TEST_MSSQL_PORT)")
    return lambda script, batch=False: L.run("sqlserver", _batch(script) if batch else script)


def _check(script):
    return sqlcorrect.check(script, engine="sqlserver")


def test_the_bank_covers_every_sql_server_rule():
    rules = {k for k, v in E.dialect("sqlserver")["txn_rules"].items() if isinstance(v, dict) and v["kind"] != "none"}
    assert rules == {"nested_begin", "end_without_begin", "outside_only", "savepoint_missing", "savepoint_outside", "left_open",
                     "set_txn_late", "error_continues", "no_txn_writes"}
    assert len(P) >= 12 and len({p[0] for p in P}) == len(P)


@pytest.mark.parametrize("pid,script,says,batch,wrong,right", P, ids=[p[0] for p in P])
def test_dbaba_names_it_and_the_fix_does_what_was_meant(ms, pid, script, says, batch, wrong, right):
    if "lab_db_y" in script:
        ms("DROP DATABASE IF EXISTS lab_db_y")                                  # the corrected script makes it for real
    got = ms(script, batch)
    assert {k: got[k] for k in wrong} == wrong, (pid, got)                     # the lab: what SQL Server does with it as written
    res = _check(script)
    assert any(says in f["title_en"] for f in res["findings"]), (pid, [f["title_en"] for f in res["findings"]])
    fixed = res["corrected"]
    assert fixed, pid
    got = ms(fixed, batch)
    if "lab_db_y" in script:
        ms("DROP DATABASE IF EXISTS lab_db_y")
    assert {k: got[k] for k in right} == right, (pid, fixed, got)             # the corrected script on SQL Server


def test_a_second_begin_is_only_counted(ms):
    script = "BEGIN TRANSACTION;\nUPDATE lab_tx SET v = 11 WHERE id = 1;\nBEGIN TRANSACTION;\nINSERT INTO lab_log VALUES (1, 'a');\nCOMMIT;\nCOMMIT;"
    assert ms(script)["log"] == 1 and ms(script)["open"] is False
    res = _check(script)
    f = [f for f in res["findings"] if "second BEGIN" in f["title_en"]][0]
    assert f["kind"] == "check" and "@@TRANCOUNT" in f["fix_en"] and "SAVE TRANSACTION" in f["fix_en"]


def test_error_continues_is_said_once_and_only_without_xact_abort():
    two = "BEGIN TRANSACTION;\nUPDATE a SET v = 1 WHERE id = 1;\nUPDATE b SET v = 2 WHERE id = 1;\nUPDATE c SET v = 3 WHERE id = 1;\nCOMMIT;"
    said = [f for f in _check(two)["findings"] if "doesn't undo it" in f["title_en"]]
    assert len(said) == 1 and said[0]["kind"] == "wrong" and "XACT_ABORT" in said[0]["fix_en"]
    assert _check(two)["corrected"].startswith("SET XACT_ABORT ON;\nBEGIN TRANSACTION;")
    one = "BEGIN TRANSACTION;\nUPDATE a SET v = 1 WHERE id = 1;\nCOMMIT;"
    assert not any("doesn't undo it" in f["title_en"] for f in _check(one)["findings"])


@pytest.mark.parametrize("script", GOOD)
def test_good_t_sql_scripts_get_no_complaint(ms, script):
    assert not ms(script, "BEGIN TRY" in script)["errors"], script
    res = _check(script)
    said = [(f["kind"], f["title_en"]) for f in res["findings"] if f["kind"] in ("error", "wrong")]
    assert not said, (script, said)


def test_try_catch_is_left_to_the_catch_block():
    st = sqltxn.statements(GOOD[1])
    assert any(x["text"].upper().startswith("END TRY") for x in st)
    assert not [f for f in _check(GOOD[1])["findings"] if f["topic"] == "transaction"]


def test_the_sql_server_words_are_read():
    kinds = [x["kind"] for x in sqltxn.statements("BEGIN TRAN t1;\nSAVE TRANSACTION s1;\nROLLBACK TRANSACTION s1;\nCOMMIT TRAN t1;\n"
                                                  "SET XACT_ABORT ON;\nSET IMPLICIT_TRANSACTIONS ON")]
    assert kinds == ["begin", "savepoint", "rollback_to", "commit", "xact_abort", "autocommit"]


def test_rolling_back_the_outer_transaction_by_name_is_a_whole_rollback():
    res = _check("BEGIN TRANSACTION t1;\nUPDATE a SET v = 1 WHERE id = 1;\nROLLBACK TRANSACTION t1;")
    assert not [f for f in res["findings"] if f["topic"] == "transaction"], res["findings"]


def test_mysql_and_postgresql_scripts_are_read_as_before():
    two = "START TRANSACTION;\nUPDATE a SET v = 1 WHERE id = 1;\nUPDATE b SET v = 2 WHERE id = 1;\nCOMMIT;"
    for eng in ("mysql", "mariadb", "postgresql", "sqlite"):
        res = sqlcorrect.check(two.replace("START TRANSACTION", "BEGIN") if eng != "mysql" else two, engine=eng)
        assert not any("XACT_ABORT" in (f["fix_en"] + f["title_en"]) for f in res["findings"]), (eng, res["findings"])


def test_the_transaction_rules_are_marked_lab_proven():
    rules = E.dialect("sqlserver")["txn_rules"]
    assert rules["proven"] == ["sqlserver"]
    assert "transactions" in E.dialect("sqlserver")["proven_parts"]["en"]
