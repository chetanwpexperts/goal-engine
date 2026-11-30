"""Persistence for daily usage counters."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.models import UsageCounter


def counts_by_day(db: Session, name: str, days: list[str]) -> dict[str, int]:
    return dict(db.execute(select(UsageCounter.day, UsageCounter.count).where(
        UsageCounter.scope == f"use:{name}", UsageCounter.day.in_(days))).all())
