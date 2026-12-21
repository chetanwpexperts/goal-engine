"""DBaba's self-check (app/products/dbaba/selfcheck.py, run nightly by scripts/dbaba_self_check.py) keeps its three
promises on today's checker, and it really notices a broken one."""

import subprocess
import sys
from pathlib import Path

from app.products.dbaba import selfcheck


def test_every_promise_is_kept_today():
    out = selfcheck.run()
    assert out["ok"], out["failed"]
    assert out["total"] == len(selfcheck.CASES) >= 20


def test_a_fix_on_postgresql_is_final_not_half_done():
    # YEAR() first becomes EXTRACT(YEAR FROM ...) for PostgreSQL; the date range must then replace it in the same answer
    case = next(c for c in selfcheck.CASES if c.name == "comma_join_year_pg")
    assert selfcheck.check_case(case) == []


def test_it_notices_a_checker_that_breaks_its_promises(monkeypatch):
    from app.products.dbaba import sqlcorrect

    def careless(sql, *a, **k):                   # calls a correct query wrong, and "fixes" by changing nothing
        return {"findings": [{"kind": "wrong", "topic": "null", "title_en": "made up"}], "corrected": None}

    monkeypatch.setattr(sqlcorrect, "check", careless)
    out = selfcheck.run()
    assert not out["ok"]
    names = {r["name"] for r in out["failed"]}
    assert "plain_lookup" in names and "equals_null" in names


def test_the_script_says_ok_and_exits_0():
    root = Path(__file__).resolve().parents[1]
    r = subprocess.run([sys.executable, str(root / "scripts" / "dbaba_self_check.py")], capture_output=True, text=True,
                       timeout=300, cwd=root)
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.strip().splitlines()[-1].startswith("SELF-CHECK-OK")
