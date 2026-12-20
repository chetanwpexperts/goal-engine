"""Delete all data for the current browser and account."""
from fastapi import HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from sqlalchemy.orm import Session
from app.services import accounts, privacy_rules as privacy
from app.security.visitor import COOKIE
from app.security.audit import record
from app.services.visitor_history import PREV_COOKIE, _earlier_ids


def delete_all(request: Request, response: Response, db: Session, visitor: str):
    counts = {}
    owned = accounts.account_visitors(db)
    for vid in dict.fromkeys([visitor] + [i for i in _earlier_ids(request) if i not in owned]):
        for k, v in privacy.delete_visitor(db, vid).items():
            counts[k] = counts.get(k, 0) + (v or 0)
    user = accounts.current_user(request)
    if user is not None:
        counts["account"] = accounts.delete_account(db, user.id, accounts.client_ip(request))
        response.delete_cookie(accounts.SESSION_COOKIE)
    record(db, f"account:{user.id}" if user else "visitor", "data_delete", "personal_data", accounts.client_ip(request))
    db.commit()
    response.delete_cookie(COOKIE)
    response.delete_cookie(PREV_COOKIE)
    return {"ok": True, "deleted": counts}
