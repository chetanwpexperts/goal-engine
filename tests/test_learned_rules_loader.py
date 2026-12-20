"""Regression: learned_rules() must read the real app/knowledge/sql_rules/learned.json.

It once looked in app/products/knowledge/..., found nothing, and silently returned no rules, while the other tests
passed because they replace the loaded rules. No mocking here: the actual loader reads the actual file.
"""

import json
import re
from pathlib import Path

from app.products.dbaba import sqlcorrect

FILE = Path(__file__).parents[1] / "app" / "knowledge" / "sql_rules" / "learned.json"


def _fresh():
    sqlcorrect._LEARNED = None          # drop the read-once cache so the loader really reads the file now
    return sqlcorrect.learned_rules()


def _expected_ids():
    out = set()
    for r in json.loads(FILE.read_text()):
        if r.get("detect") and r.get("engines") and not sqlcorrect._lab_trouble(r["engines"]):
            try:
                re.compile(r["detect"], re.I | re.S)
            except re.error:
                continue
            out.add(r["id"])
    return out


def test_the_loader_reads_the_real_knowledge_file():
    assert FILE.is_file()
    rules = _fresh()
    assert rules, "learned_rules() returned nothing: it is not reading app/knowledge/sql_rules/learned.json"
    assert {r["id"] for r in rules} == _expected_ids()


def test_a_real_learned_rule_fires_in_the_check():
    rules = _fresh()
    fired = 0
    for r in rules:
        found = sqlcorrect.check(r["bad_sql"])
        if any(f["topic"] == "learned" for f in found["findings"]):
            fired += 1
    assert fired, "no learned rule from the real file reached the SQL check"
