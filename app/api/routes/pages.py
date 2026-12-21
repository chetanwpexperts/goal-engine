"""Public website pages and preview entry."""

import hmac
from datetime import datetime
from html import escape
import re

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from sqlalchemy.orm import Session
from app.core.db import get_db
from app.services import accounts
from app.data.goals import all_goals, first_user_message

from app.core.config import get_settings
from app.core.paths import STATIC
from app.security.headers import ENQUIRY_CSP
from app.security.crawlers import robots_groups
from app.security.site import PREVIEW_COOKIE, _preview_token, _site_open

from app.security.permissions import require

router = APIRouter()


@router.get("/favicon.ico", include_in_schema=False, dependencies=[Depends(require("public"))])
def favicon() -> Response:
    return FileResponse(STATIC / "favicon.svg", media_type="image/svg+xml")


@router.get("/robots.txt", dependencies=[Depends(require("public"))])
def robots() -> Response:
    if not _site_open():
        return Response("User-agent: *\nDisallow: /\n", media_type="text/plain")
    rules = "User-agent: *\nAllow: /\n"
    rules += robots_groups()
    return Response(rules, media_type="text/plain")


@router.get("/preview", dependencies=[Depends(require("public"))])
def preview(key: str = "") -> Response:
    """Private entry while the site is closed: /preview?key=<PREVIEW_KEY>. /preview?off=1 leaves preview."""
    from fastapi.responses import RedirectResponse

    response = RedirectResponse("/", status_code=303)
    token = _preview_token()
    if token and key and hmac.compare_digest(hmac.new(key.encode(), b"goal-engine-preview", "sha256").hexdigest(), token):
        response.set_cookie(PREVIEW_COOKIE, token, max_age=60 * 60 * 24 * 30, httponly=True, samesite="lax",
                            secure=get_settings().cookie_secure)
    else:
        response.delete_cookie(PREVIEW_COOKIE)
    return response


@router.get("/privacy", dependencies=[Depends(require("public"))])
def privacy_page() -> FileResponse:
    return FileResponse(STATIC / "privacy.html")


@router.get("/product", dependencies=[Depends(require("public"))])
def product_page() -> FileResponse:
    return FileResponse(STATIC / "product.html")


@router.get("/how-it-works", dependencies=[Depends(require("public"))])
def how_page() -> FileResponse:
    return FileResponse(STATIC / "how-it-works.html")


@router.get("/self-hosted", dependencies=[Depends(require("public"))])
def self_hosted_page() -> FileResponse:
    return FileResponse(STATIC / "self-hosted.html")


@router.get("/enquiry", include_in_schema=False, dependencies=[Depends(require("public"))])
def enquiry_page() -> FileResponse:
    """Talk to us: the enquiry form (app/services/enquiry.py)."""
    return FileResponse(STATIC / "enquiry.html", headers={"Content-Security-Policy": ENQUIRY_CSP, "X-Frame-Options": "DENY"})


def greeting(name: str | None, hour: int) -> str:
    daypart = "morning" if hour < 12 else "afternoon" if hour < 17 else "evening"
    first = (name or "").split()
    return f"Good {daypart}, {first[0][:1].upper() + first[0][1:]}." if first else f"Good {daypart}."


def safe_next(value: str) -> str:
    # The account flow only opens this workspace; reject protocol-relative,
    # external, encoded, and unexpected internal destinations.
    return value if value in ("/", "/?resume=1") else "/"


def _home(request: Request, db: Session, auth_view: str = "") -> HTMLResponse:
    user = accounts.current_user(request)
    page = (STATIC / "index.html").read_text(encoding="utf-8")
    if user:
        first = (user.full_name or "").split()
        name = first[0][:1].upper() + first[0][1:] if first else ""
        hero = (
            '<div class="hero workspace-hero" id="hero"><span class="workspace-signal" aria-hidden="true"></span>'
            f'<h1 class="workspace-greeting" id="workspace-greeting" data-first-name="{escape(name, quote=True)}">'
            f'{escape(greeting(user.full_name, datetime.now().hour))}</h1>'
            '<p class="workspace-question">Ask a question, explore an idea, or get work done with your Qerycel agents.</p></div>'
        )
        page = re.sub(r"<!-- hero:start -->.*?<!-- hero:end -->", lambda _: hero, page, flags=re.S)
        goals = all_goals(db, user.visitor_id)[:3]
        cards = []
        for goal in goals:
            label = (goal.original_request or goal.title).strip() or goal.title
            cards.append(f'<a class="recent-chat" data-chat-id="{goal.id}" href="/?chat={goal.id}">'
                         f'<span class="recent-icon" aria-hidden="true"></span><span class="recent-label">{escape(label)}</span></a>')
        if cards:
            heading = "Continue where you left off"
        else:
            heading = "Try a problem"
            for prompt in ("Why is my SQL query slow?", "Find duplicate rows in my spreadsheet", "Explain a LEFT JOIN with an example"):
                cards.append(f'<button type="button" class="recent-chat" data-example-prompt="{escape(prompt, quote=True)}"><span class="recent-icon" aria-hidden="true"></span><span class="recent-label">{escape(prompt)}</span></button>')
        recent = (f'<section class="workspace-recent" aria-labelledby="recent-heading"><h2 id="recent-heading">{heading}</h2>'
                  f'<div class="recent-grid">{"".join(cards)}</div></section>'
                  '<p class="workspace-trust">Prama model · Tested knowledge · No outside AI</p>')
        page = re.sub(r"<!-- note:start -->.*?<!-- note:end -->", lambda _: recent, page, flags=re.S)
        page = re.sub(r"<!-- marketing:start -->.*?<!-- marketing:end -->", "", page, flags=re.S)
        page = page.replace('data-account="guest"', 'data-account="member"')
        page = page.replace('data-resume-goal=""', f'data-resume-goal="{request.query_params.get("chat", "") if request.query_params.get("chat", "").isdigit() else ""}"')
        page = page.replace('<nav class="site-links" aria-label="Site"><a href="/product">Product</a><a href="/how-it-works">How it learns</a><a href="/self-hosted">Self-hosted</a></nav>', '<nav class="site-links" aria-label="Workspace"><a href="/" aria-current="page">My Workspace</a></nav>')
    if auth_view:
        page = page.replace('data-auth-view=""', f'data-auth-view="{auth_view}"')
        page = page.replace('data-next="/"', f'data-next="{safe_next(request.query_params.get("next", "/"))}"')
        # The auth route already knows this visitor is a guest. Seed the existing
        # signup prefill and resume hint without making the form wait for /api/state.
        problem = first_user_message(db, request.state.visitor_id)
        page = page.replace('data-guest-problem=""', f'data-guest-problem="{escape(problem, quote=True)}"', 1)
    return HTMLResponse(page, headers={"Cache-Control": "no-store", "Vary": "Cookie"})


@router.get("/", dependencies=[Depends(require("public"))])
def index(request: Request, db: Session = Depends(get_db)) -> HTMLResponse:
    return _home(request, db)


@router.get("/signup", dependencies=[Depends(require("public"))])
def signup_page(request: Request, db: Session = Depends(get_db)):
    if accounts.current_user(request):
        return RedirectResponse("/", status_code=303)
    return _home(request, db, "signup")


@router.get("/login", dependencies=[Depends(require("public"))])
def login_page(request: Request, db: Session = Depends(get_db)):
    if accounts.current_user(request):
        return RedirectResponse("/", status_code=303)
    return _home(request, db, "login")


@router.get("/terms", dependencies=[Depends(require("public"))])
def terms_page() -> FileResponse:
    return FileResponse(STATIC / "terms.html")
