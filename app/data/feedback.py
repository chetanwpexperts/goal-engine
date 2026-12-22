"""Feedback rows: every read and write of the table."""

from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.domain.models import AuthAttempt, Feedback, utcnow


def recent_attempts(db: Session, key: str, since: datetime) -> int:
    return db.scalar(select(func.count()).select_from(AuthAttempt).where(AuthAttempt.key == key, AuthAttempt.at > since))


def save(db: Session, row: Feedback, key: str) -> Feedback:
    db.add(AuthAttempt(key=key, at=utcnow()))
    db.add(row)
    db.commit()
    return row


def latest(db: Session, limit: int = 500) -> list[Feedback]:
    return list(db.scalars(select(Feedback).order_by(Feedback.created_at.desc()).limit(limit)))


def counts(db: Session) -> dict:
    return dict(db.execute(select(Feedback.rating, func.count()).group_by(Feedback.rating)).all())


def remove(db: Session, fid: int) -> bool:
    row = db.get(Feedback, fid)
    if row is None:
        return False
    db.delete(row)
    db.commit()
    return True


def delete_before(db: Session, cutoff: datetime) -> int:
    n = db.execute(delete(Feedback).where(Feedback.created_at < cutoff)).rowcount
    db.commit()
    return n
