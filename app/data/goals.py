"""Goal and message persistence."""
import re

from sqlalchemy import select
from sqlalchemy.orm import Session
from app.domain.models import Goal, Message

RECENT_MESSAGES = 6


def active_goals(db: Session, visitor_id: str, limit: int | None = None) -> list[Goal]:
    query = (select(Goal).where(Goal.visitor_id == visitor_id, Goal.status == "active")
             .order_by(Goal.updated_at.desc(), Goal.id.desc()))
    if limit:
        query = query.limit(limit)
    return list(db.scalars(query))


def all_goals(db: Session, visitor_id: str) -> list[Goal]:
    return list(db.scalars(select(Goal).where(Goal.visitor_id == visitor_id)
                           .order_by(Goal.updated_at.desc(), Goal.id.desc())))


def recent_messages(db: Session, visitor_id: str) -> list[dict[str, str]]:
    rows = list(db.scalars(select(Message).where(Message.visitor_id == visitor_id)
                           .order_by(Message.id.desc()).limit(RECENT_MESSAGES)))
    return [{"role": m.role, "text": m.text[:500]} for m in reversed(rows)]


def focus_goal(db: Session, visitor_id: str, goal_id: int | None) -> Goal | None:
    """The goal the person is looking at, else their most recent active goal."""
    if goal_id:
        goal = db.get(Goal, goal_id)
        if goal and goal.visitor_id == visitor_id and goal.status == "active":
            return goal
    goals = active_goals(db, visitor_id, 1)
    return goals[0] if goals else None


def get_goal(db, goal_id):
    return db.get(Goal, goal_id)


def add(db, row):
    db.add(row)


def flush(db):
    db.flush()


def commit(db):
    db.commit()


def replace_last_reply(db, visitor_id, reply):
    last = db.scalars(select(Message).where(Message.visitor_id == visitor_id, Message.role == "assistant")
                      .order_by(Message.id.desc()).limit(1)).first()
    if last is not None:
        last.text = reply
        db.commit()


def messages(db: Session, visitor: str, goal_id: int | None = None, limit: int = 100, since: int = 0) -> list[dict]:
    query = select(Message).where(Message.visitor_id == visitor)
    if goal_id is not None:
        query = query.where(Message.goal_id == goal_id)
    if since:
        query = query.where(Message.id > since)
    rows = list(db.scalars(query.order_by(Message.id.desc()).limit(limit)))
    result = []
    classification = None
    for m in reversed(rows):
        if m.role == "user":
            classification = {"label": m.intent.replace("_", " "), "confidence": m.confidence} if m.intent and m.confidence is not None and 0 <= m.confidence <= 1 else None
        entry = {"role": m.role, "text": m.text, "relation": m.relation, "goal_id": m.goal_id,
                 "at": m.created_at.isoformat() if m.created_at else None}
        if m.role == "assistant" and classification:
            entry["classification"] = classification
        result.append(entry)
    return result


def is_hindi_goal(db: Session, goal_id: int) -> bool:
    """Whether the goal uses Hindi or Hinglish."""
    goal = db.get(Goal, goal_id)
    return bool(goal and goal.detected_language in ("Hinglish", "Hindi"))


def last_message_id(db: Session, visitor: str) -> int:
    """The newest message id of this visitor (0 if none): where a new chat starts."""
    return db.scalar(select(Message.id).where(Message.visitor_id == visitor).order_by(Message.id.desc()).limit(1)) or 0


def has_goal_messages_after(db: Session, visitor: str, since: int) -> bool:
    """Whether anything said after `since` already belongs to a goal (a new chat that has its topic)."""
    return db.scalar(select(Message.id).where(Message.visitor_id == visitor, Message.id > since,
                                              Message.goal_id.is_not(None)).limit(1)) is not None


_WORK = re.compile(r"\b(select|insert|update|delete|with|create|alter|drop|merge|error|exception|sum|vlookup|xlookup|pivot)\b|[=(]",
                   re.I)


def goal_hints(db: Session, visitor: str, goal_ids) -> dict[int, str]:
    """One short line per goal that tells same-titled goals apart: what the person pasted or asked (the latest message
    that carries a query, a formula or an error, else the latest one), on one line."""
    ids = sorted({i for i in goal_ids if i})
    if not ids:
        return {}
    rows = db.execute(select(Message.goal_id, Message.text).where(
        Message.visitor_id == visitor, Message.role == "user", Message.goal_id.in_(ids)).order_by(Message.id)).all()
    best: dict[int, tuple[bool, str]] = {}
    for gid, text in rows:
        work = bool(_WORK.search(text or ""))
        if work or not best.get(gid, (False, ""))[0]:
            best[gid] = (work, text or "")
    out = {}
    for gid, (_w, text) in best.items():
        line = " ".join(text.split())
        out[gid] = line if len(line) <= 90 else line[:89].rstrip() + "\u2026"
    return out


def first_user_message(db: Session, visitor: str) -> str:
    text = db.scalar(select(Message.text).where(Message.visitor_id == visitor, Message.role == "user")
                     .order_by(Message.id).limit(1))
    return (text or "")[:2000]
