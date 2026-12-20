"""Launch check for the live server:  .venv/bin/python scripts/launch_check.py

Reads .env the way the app does and prints only yes/no facts and safe values. Secrets (keys, passwords) are never
printed, only whether they are set. Exits 1 if a launch requirement is not met.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ai.router import AIRouter  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.products.dbaba.sqlcorrect import learned_rule_records, learned_rules  # noqa: E402


def env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def main() -> int:
    s = get_settings()
    problems = []

    def check(label: str, ok: bool, shown: str, required: bool = True) -> None:
        print(f"[{'ok ' if ok else ('!! ' if required else '-- ')}] {label}: {shown}")
        if required and not ok:
            problems.append(label)

    check("ENGINE_MODE", s.engine_mode == "ml", s.engine_mode)
    check("Outside AI providers built", not AIRouter.from_settings(s).providers,
          str(len(AIRouter.from_settings(s).providers)))
    check("Old AI keys still in .env (unused in ml mode)", not (s.gemini_api_key or s.groq_api_key),
          "yes" if (s.gemini_api_key or s.groq_api_key) else "no", required=False)
    check("PLANNER_AI", env("PLANNER_AI", "off").lower() != "on", env("PLANNER_AI", "off"))
    check("SITE_MODE", env("SITE_MODE", "closed").lower() == "open", env("SITE_MODE", "closed"))
    check("DB_CONNECT (live database connections)", env("DB_CONNECT", "on").lower() == "off", env("DB_CONNECT", "on"))
    check("EXPOSE_INTERNALS off", env("EXPOSE_INTERNALS") != "1", env("EXPOSE_INTERNALS") or "unset")
    check("COOKIE_SECURE", s.cookie_secure, str(s.cookie_secure).lower())
    check("APP_SECRET set (32+ chars)", len(env("APP_SECRET")) >= 32, "yes" if len(env("APP_SECRET")) >= 32 else "no")
    check("ADMIN_KEY set (16+ chars)", len(env("ADMIN_KEY")) >= 16, "yes" if len(env("ADMIN_KEY")) >= 16 else "no")
    try:
        records = learned_rule_records()
        check("Learned SQL knowledge file readable", isinstance(records, list) and bool(records), str(len(records)))
        check("Reviewed learned SQL rules active", True, str(len(learned_rules())))
    except (OSError, ValueError, TypeError):
        check("Learned SQL knowledge file readable", False, "no")
    print("LAUNCH-CHECK-OK" if not problems else f"LAUNCH-CHECK-FAILED: {', '.join(problems)}")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
