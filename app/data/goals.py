"""Goal and message persistence."""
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
    return [{"role": m.role, "text": m.text, "relation": m.relation, "goal_id": m.goal_id,
             "at": m.created_at.isoformat() if m.created_at else None}
            for m in reversed(rows)]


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
