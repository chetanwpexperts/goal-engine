"""The small feedback form on the site: "Did Qerycel help?" plus a few words, and an email only if the person wants a reply.

Saved first, so nothing is lost while email isn't set up; with SMTP settings the owner is emailed too. Read in the admin
panel. Spam: a hidden field bots fill and a few entries per address per hour.
"""

import logging
import os
import re
from datetime import timedelta

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.data import feedback as store
from app.domain.models import Feedback, utcnow
from app.domain.schemas.feedback import FeedbackIn
from app.security.permissions import require

log = logging.getLogger(__name__)
router = APIRouter(dependencies=[Depends(require("public"))])

RATINGS = {"yes": "Yes", "partly": "Partly", "no": "No"}
PER_HOUR_PER_ADDRESS = 5
KEEP = timedelta(days=365)
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[A-Za-z]{2,}$")


class FeedbackError(ValueError):
    pass


def _clean(text: str, n: int) -> str:
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", (text or "").strip())[:n]


def create(db: Session, body: FeedbackIn, visitor_id: str, user_id: int | None, ip: str) -> Feedback | None:
    """The saved feedback, or None for a bot (answered as if it worked)."""
    if body.website:
        return None
    rating = body.rating if body.rating in RATINGS else ""
    message, email = _clean(body.message, 2000), _clean(body.email, 190).lower()
    if not rating and len(message) < 3:
        raise FeedbackError("Pick an answer or write a few words.")
    if email and not EMAIL_RE.match(email):
        raise FeedbackError("That email address doesn't look right. Correct it, or leave it empty.")
    key = f"feedback-ip:{ip}"[:120]
    if store.recent_attempts(db, key, utcnow() - timedelta(hours=1)) >= PER_HOUR_PER_ADDRESS:
        raise FeedbackError("Thank you, we already have your feedback from the last hour.")
    return store.save(db, Feedback(rating=rating, message=message, email=email, page=_clean(body.page, 60),
                                   visitor_id=visitor_id or "", user_id=user_id), key)


def as_dict(f: Feedback) -> dict:
    return {"id": f.id, "rating": RATINGS.get(f.rating, ""), "message": f.message, "email": f.email, "page": f.page,
            "user_id": f.user_id, "created_at": f.created_at.isoformat()}


def notify(f: Feedback, mailer, base_url: str) -> bool:
    to = os.getenv("FEEDBACK_EMAIL") or os.getenv("ENQUIRY_EMAIL") or os.getenv("SMTP_USER", "")
    if not to:
        return False
    lines = [f"Did Qerycel help: {RATINGS.get(f.rating, '-')}", f"Page: {f.page or '-'}", f"Email: {f.email or '-'}", "",
             f.message or "-", "", f"All feedback: {base_url}/admin#feedback"]
    try:
        mailer.send(to, "Qerycel feedback", "\n".join(lines), reply_to=f.email or None, from_name="Qerycel")
        return True
    except Exception:  # noqa: BLE001 - the feedback is saved either way
        log.warning("Feedback saved; the email couldn't be sent (check the SMTP settings)")
        return False


def maintain(db: Session) -> int:
    return store.delete_before(db, utcnow() - KEEP)


@router.post("/api/feedback")
def send_feedback(body: FeedbackIn, request: Request, db: Session = Depends(get_db)):
    from app.services import accounts
    from app.services.urls import _public_base

    me = accounts.current_user(request)
    try:
        row = create(db, body, request.state.visitor_id, me.id if me else None, accounts.client_ip(request))
    except FeedbackError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    if row is not None:
        notify(row, accounts.mailer(), _public_base(request))
    return {"ok": True}
