"""DBaba's nightly self-check on the live server:  .venv/bin/python scripts/dbaba_self_check.py

Runs the checker as deployed (with its learned rules) on its own small cases and prints SELF-CHECK-OK, or each broken
promise. Exits 1 when any promise is broken, so a cron job or a person sees it. Nothing is sent anywhere and no user
data is read. See app/products/dbaba/selfcheck.py.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.products.dbaba import selfcheck  # noqa: E402


def main() -> int:
    out = selfcheck.run()
    if "--json" in sys.argv[1:]:
        print(json.dumps(out, indent=2))
    for r in out["failed"]:
        for b in r["broken"]:
            print(f"[!!] {r['name']} ({r['engine']}): {b}")
    print(("SELF-CHECK-OK" if out["ok"] else "SELF-CHECK-FAILED") + f" {out['passed']}/{out['total']}")
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
