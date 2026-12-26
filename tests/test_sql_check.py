"""The editor extension's SQL check: open to all, limited per day, and nothing about the query kept."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import get_engine
from app.domain.models import Goal, Message, UsageCounter
from app.services import sql_check


def _rows(model):
    with Session(get_engine()) as db:
        return db.scalar(select(func.count()).select_from(model))


def test_checks_without_login_and_keeps_nothing(client):
    before = (_rows(Goal), _rows(Message))
    out = client.post("/api/check-sql", json={"sql": "select * form employee", "database": "mysql"})
    assert out.status_code == 200
    assert "FROM" in out.json()["reply"]
    assert out.json()["remaining_today"] == sql_check.PER_ADDRESS_A_DAY - 1
    assert (_rows(Goal), _rows(Message)) == before
    with Session(get_engine()) as db:
        assert not any("employee" in r.scope for r in db.scalars(select(UsageCounter)))


def test_daily_limit(client, monkeypatch):
    monkeypatch.setattr(sql_check, "PER_ADDRESS_A_DAY", 2)
    codes = [client.post("/api/check-sql", json={"sql": "select id from t where id=1"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_bad_input_is_refused(client):
    assert client.post("/api/check-sql", json={"sql": ""}).status_code == 422
    assert client.post("/api/check-sql", json={"sql": "x" * 10001}).status_code == 422
    assert client.post("/api/check-sql", json={"sql": "select 1", "database": "oracle"}).status_code == 422
