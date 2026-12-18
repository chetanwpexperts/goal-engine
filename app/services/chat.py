"""Chat and goal use cases."""
import logging
import hmac
import re
from fastapi import HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from sqlalchemy.orm import Session
from app.services import accounts, privacy_rules as privacy
from app.core.config import get_settings
from app.services.goals import InvalidMessage, all_goals, handle_message
from app.ai.router import AIUnavailable
from app.services.limits import LimitReached, usage_today
from app.products.shared.core import agent_dict, goal_agents
from app.data import goals as goal_data
from app.domain.schemas.chat import MessageIn, StatusIn
from app.services.agents import _goal_hi
from app.services.goals import own_goal
from app.services.output import public
from app.services.visitor_history import PREV_COOKIE, _earlier_ids


def _messages(db: Session, visitor: str, goal_id: int | None = None, limit: int = 100, since: int = 0) -> list[dict]:
    return goal_data.messages(db, visitor, goal_id, limit, since)


# "New chat" keeps every earlier chat (they stay in Your goals). It only remembers, per browser, the last message
# before the new chat started, so the screen starts empty and the next message starts a new goal.
SINCE_COOKIE = "ge_since"


def _since_sig(visitor: str, num: int) -> str:
    return privacy.fingerprint(f"since:{visitor}:{num}")[2:]


def chat_since(request: Request, visitor: str) -> int:
    """Where this browser's current chat starts (0 = the whole history). Tied to the visitor, so it never hides anyone else's."""
    num, _, sig = request.cookies.get(SINCE_COOKIE, "").partition(".")
    if not num.isdigit() or not hmac.compare_digest(sig, _since_sig(visitor, int(num))):
        return 0
    return int(num)


def is_fresh_chat(db: Session, request: Request, visitor: str) -> bool:
    """A new chat with nothing said yet: the next message starts its own goal instead of joining the last one."""
    since = chat_since(request, visitor)
    return bool(since) and not goal_data.has_goal_messages_after(db, visitor, since)


def state(db: Session, visitor: str, request: Request | None = None) -> dict:
    goals = all_goals(db, visitor)
    settings = get_settings()
    used = usage_today(db, visitor)
    since = chat_since(request, visitor) if request is not None else 0
    messages = _messages(db, visitor, limit=40, since=since)
    shown = goals if messages or not since else []          # a new chat shows no earlier goal on screen
    return public({
        "goals": [g.summary() for g in goals],
        "current": shown[0].as_dict() if shown else None,
        "agents": [agent_dict(a, db, _goal_hi(shown[0]), runs=40) for a in goal_agents(db, shown[0].id)] if shown else [],
        "messages": messages,
        # the chat shows the latest messages across topics: earlier topics' worked examples, so their answers split too
        "cards": [c for g in reversed(shown[1:5]) for c in g.as_dict()["cards"]],
        "remaining_today": max(0, settings.visitor_daily_cap - used["visitor"]),
    })


def post_message(body: MessageIn, request: Request, db: Session, visitor: str):
    try:
        fresh = body.goal_id is None and is_fresh_chat(db, request, visitor)
        result = handle_message(db, visitor, body.text, request.app.state.router, get_settings(),
                                brain=request.app.state.brain, goal_id=body.goal_id, client_ip=accounts.client_ip(request),
                                fresh=fresh)
    except InvalidMessage as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    except LimitReached as exc:
        return JSONResponse({"error": str(exc)}, status_code=429)
    except AIUnavailable:
        logging.getLogger(__name__).exception("AI unavailable")
        return JSONResponse({"error": "I couldn't think about that right now. Please try again in a minute."},
                            status_code=503)
    used = usage_today(db, visitor)
    result["remaining_today"] = max(0, get_settings().visitor_daily_cap - used["visitor"])
    return public(result)


def new_chat(request: Request, db: Session, visitor: str) -> JSONResponse:
    """Start fresh: the screen empties and the next message starts a new goal. Earlier chats stay in Your goals."""
    response = JSONResponse({"ok": True})
    # still list this browser's ids, so "Delete all my data" covers chats from before this change too
    ids = ",".join(([request.state.visitor_id] + _earlier_ids(request))[:30])
    response.set_cookie(PREV_COOKIE, f"{ids}.{privacy.fingerprint('prev:' + ids)[2:]}", max_age=60 * 60 * 24 * 180,
                        httponly=True, samesite="lax", secure=get_settings().cookie_secure)
    num = goal_data.last_message_id(db, visitor)
    response.set_cookie(SINCE_COOKIE, f"{num}.{_since_sig(visitor, num)}", max_age=60 * 60 * 24 * 180,
                        httponly=True, samesite="lax", secure=get_settings().cookie_secure)
    return response


def get_goal(goal_id: int, db: Session, visitor: str) -> dict:
    goal = own_goal(db, goal_id, visitor)
    return public({"goal": goal.as_dict(), "messages": _messages(db, visitor, goal_id=goal.id),
                   "agents": [agent_dict(a, db, _goal_hi(goal), runs=40) for a in goal_agents(db, goal.id)]})


def set_status(goal_id: int, body: StatusIn, db: Session,
               visitor: str) -> dict:
    goal = own_goal(db, goal_id, visitor)
    goal.status = body.status
    db.commit()
    return public({"goal": goal.as_dict(), "goals": [g.summary() for g in all_goals(db, visitor)]})
