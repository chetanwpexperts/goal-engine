import pytest

from tools.knowledge import harvest


@pytest.mark.parametrize("engine,code", [
    ("mysql", 1054), ("mariadb", 1146), ("postgres", "42P01"),
    ("postgres", "42703"), ("postgres", "42804"), ("postgres", "21000"),
    ("postgres", "53100"), ("mysql", 1045),
])
def test_schema_data_and_environment_failure_is_not_proof(monkeypatch, engine, code):
    rule = {"bad_sql": "SELECT address FROM customers", "fixed_sql": "SELECT city FROM customers", "detect": "address"}
    monkeypatch.setattr(harvest, "run", lambda c, sql: ("error", code, "lab error") if sql == rule["bad_sql"] else ("ok", None, None))
    assert harvest.verify(rule, {engine: object()}, []) is None


def test_even_structural_candidate_requires_independent_review(monkeypatch):
    rule = {"bad_sql": "SELECT *", "fixed_sql": "SELECT id FROM customers", "detect": r"SELECT \*"}
    monkeypatch.setattr(harvest, "run", lambda c, sql: ("error", 1064, "syntax") if sql == rule["bad_sql"] else ("ok", None, None))
    candidate = harvest.verify(rule, {"mysql": object()}, ["SELECT id FROM customers"])
    assert candidate["disabled"] is True
    assert not candidate.get("reviewed")
    assert candidate["engines"]["mysql"]["code"] == 1064


@pytest.mark.parametrize("setting,expected", [("off", 0), ("on", 1), ("", 1)])
def test_launch_requires_connections_off(monkeypatch, setting, expected):
    from types import SimpleNamespace
    from scripts import launch_check

    monkeypatch.setattr(launch_check, "get_settings", lambda: SimpleNamespace(
        engine_mode="ml", cookie_secure=True, gemini_api_key="", groq_api_key=""))
    monkeypatch.setenv("PLANNER_AI", "off")
    monkeypatch.setenv("SITE_MODE", "open")
    monkeypatch.setenv("APP_SECRET", "x" * 32)
    monkeypatch.setenv("ADMIN_KEY", "y" * 16)
    monkeypatch.delenv("EXPOSE_INTERNALS", raising=False)
    monkeypatch.setenv("DB_CONNECT", setting)
    assert launch_check.main() == expected
