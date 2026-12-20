"""Guest allowance and ownership persistence."""

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.core.db import get_engine
from app.domain.models import (
    Agent, Connector, ExpertRequest, Goal, Message, MindSession, OfficeFile,
    OwnerContact, SentEmail, UsageCounter, User, VisitorStyle,
)

GUEST_DAY = "guest"


def account_owned_visitor(visitor: str) -> bool:
    with Session(get_engine()) as db:
        return db.scalar(select(User.id).where(User.visitor_id == visitor)) is not None


def used(db: Session, visitor: str) -> int:
    row = db.scalar(select(UsageCounter).where(
        UsageCounter.day == GUEST_DAY, UsageCounter.scope == f"guest:{visitor}"))
    if row is not None:
        return row.count
    return db.scalar(select(func.count()).select_from(Message).where(
        Message.visitor_id == visitor, Message.role == "user")) or 0


def reserve(db: Session, counter_id: int, maximum: int) -> bool:
    result = db.execute(update(UsageCounter).where(
        UsageCounter.id == counter_id, UsageCounter.count < maximum
    ).values(count=UsageCounter.count + 1))
    db.commit()
    return bool(result.rowcount)


def release(db: Session, visitor: str) -> None:
    db.rollback()
    db.execute(update(UsageCounter).where(
        UsageCounter.day == GUEST_DAY, UsageCounter.scope == f"guest:{visitor}",
        UsageCounter.count > 0
    ).values(count=UsageCounter.count - 1))
    db.commit()


def adopt(db: Session, guest: str, destination: str) -> bool:
    if not guest or guest == destination or db.scalar(select(User.id).where(User.visitor_id == guest)):
        return False
    for model in (Goal, Message, Agent, OfficeFile, MindSession, Connector, ExpertRequest, SentEmail):
        db.execute(update(model).where(model.visitor_id == guest).values(visitor_id=destination))
    # Singleton preferences: keep the account's existing choices where present.
    for model in (OwnerContact, VisitorStyle):
        if db.scalar(select(model).where(model.visitor_id == destination)) is None:
            db.execute(update(model).where(model.visitor_id == guest).values(visitor_id=destination))
        else:
            db.execute(delete(model).where(model.visitor_id == guest))
    db.execute(delete(UsageCounter).where(
        UsageCounter.day == GUEST_DAY, UsageCounter.scope == f"guest:{guest}"))
    db.commit()
    return True
