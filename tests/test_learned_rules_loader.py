"""Regression: read the real knowledge file, quarantine unreviewed rules, and still load reviewed rules."""
import json
import re
from pathlib import Path

from app.products.dbaba import sqlcorrect

FILE = Path(__file__).parents[1] / "app" / "knowledge" / "sql_rules" / "learned.json"


def test_the_loader_reads_the_real_knowledge_file(monkeypatch):
    assert FILE.is_file()
    data = json.loads(FILE.read_text())
    assert data
    assert sqlcorrect.learned_rule_records() == data
    monkeypatch.setattr(sqlcorrect, "_LEARNED", None)
    expected = {r["id"] for r in data if r.get("reviewed") is True and not r.get("disabled")
                and r.get("detect") and r.get("engines") and not sqlcorrect._lab_trouble(r["engines"])}
    assert {r["id"] for r in sqlcorrect.learned_rules()} == expected


def test_reviewed_rule_fires_but_disabled_and_unreviewed_rules_do_not(tmp_path, monkeypatch):
    rule = {"id": "reviewed", "reviewed": True, "detect": r"WHERE SUM\(",
            "bad_sql": "SELECT id FROM customers WHERE SUM(id) > 5",
            "fixed_sql": "SELECT id FROM customers GROUP BY id HAVING SUM(id) > 5",
            "engines": {"mysql": {"code": 1111, "message": "Invalid use of group function"}}}
    path = tmp_path / "learned.json"
    path.write_text(json.dumps([rule, {**rule, "id": "disabled", "disabled": True},
                                {**rule, "id": "unreviewed", "reviewed": False}]))
    monkeypatch.setattr(sqlcorrect, "_LEARNED_PATH", path)
    monkeypatch.setattr(sqlcorrect, "_LEARNED", None)
    rules = sqlcorrect.learned_rules()
    assert [r["id"] for r in rules] == ["reviewed"]
    # Avoid an existing checker finding suppressing the learned rule on the same line.
    query = "SELECT id FROM customers\n/* WHERE SUM(id) > 5 */"
    assert re.search(rule["detect"], query, re.I)
    assert any(f["topic"] == "learned" for f in sqlcorrect.check(query, engine="mysql")["findings"])
