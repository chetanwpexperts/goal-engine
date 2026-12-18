"""SQL Server lessons. Every SQL Server note that claims something was checked on SQL Server 2022 (Developer edition, a test
copy): its probes in sqlserver_probes.py and the two-session lock checks in sqlserver_lab.py. A concept marked proven for
sqlserver has at least one probe; the rest (general ideas with nothing SQL Server-specific to test) say 'notes only'.
The lab tests run only where TEST_MSSQL_PORT is set; the content checks always run."""

import json
import os

import pytest

from app.products.dbaba.dbknow import concepts as K
from tests.practice.concepts.sqlserver_probes import PROBES

LAB = pytest.mark.skipif(not os.environ.get("TEST_MSSQL_PORT"), reason="needs SQL Server (set TEST_MSSQL_PORT)")


def _lock_tags():
    from tests.practice.concepts.sqlserver_lab import lock_tags
    return lock_tags()


def test_every_concept_has_its_own_sqlserver_note():
    data = json.loads(K.PACK.read_text(encoding="utf-8"))
    for c in data["concepts"]:
        note = c["engines"].get("sqlserver", "")
        assert note and "Notes only" not in note and "not lab-tested" not in note, c["id"]


def test_proven_sqlserver_means_a_probe_checks_it():
    tested = {t for p in PROBES for t in p["concepts"]} | _lock_tags()
    ids = {c["id"] for c in K.concepts()}
    assert tested <= ids, sorted(tested - ids)
    for c in K.concepts():
        assert ("sqlserver" in c.get("proven", [])) == (c["id"] in tested), c["id"]


@pytest.mark.parametrize("text,must,label", [
    ("what is a savepoint in sql server", ["SAVE TRANSACTION"], False),
    ("how to do upsert in sql server", ["MERGE"], False),
    ("recursive cte in sql server", ["MAXRECURSION"], False),
    ("what is acid in sql server", ["transaction log"], False),
])
def test_a_sqlserver_question_gets_the_sqlserver_note(text, must, label):
    m = K.match(text)
    assert m and m.get("engine") == "sqlserver", text
    reply, _ = K.answer(m, text)
    for word in must:
        assert word in reply, (text, word, reply[-600:])
    assert ("notes only" in reply.lower()) == label, reply[-400:]


@LAB
def test_every_lesson_example_runs_on_sql_server():
    from tests.practice.concepts.lab import check_sqlserver
    data = json.loads(K.PACK.read_text(encoding="utf-8"))
    assert check_sqlserver(data) == []


@LAB
def test_every_sqlserver_probe_and_lock_check_passes():
    from tests.practice.concepts import sqlserver_lab as SL
    eng = SL.engine()
    bad = SL.run(eng, PROBES) + SL.run_locks(eng)
    assert bad == [], "\n".join(bad[:20])
