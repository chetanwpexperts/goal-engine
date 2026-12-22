"""The persistent goal state lives here, separate from the chat transcript."""

import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


# List fields are stored as JSON in TEXT columns, so MySQL and SQLite behave the same.
def dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def loads(value: str | None, default: Any) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except ValueError:
        return default


class Goal(Base):
    __tablename__ = "goals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    visitor_id: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(20), default="active")  # active / done / dropped
    title: Mapped[str] = mapped_column(String(200))
    original_request: Mapped[str] = mapped_column(Text)
    detected_language: Mapped[str] = mapped_column(String(40), default="")
    interpreted_problem: Mapped[str] = mapped_column(Text, default="")
    desired_goal: Mapped[str] = mapped_column(Text, default="")
    known_facts: Mapped[str] = mapped_column(Text, default="[]")
    missing_info: Mapped[str] = mapped_column(Text, default="[]")
    constraints: Mapped[str] = mapped_column(Text, default="[]")
    sub_goals: Mapped[str] = mapped_column(Text, default="[]")
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    next_action_type: Mapped[str] = mapped_column(String(20), default="ask")
    next_action: Mapped[str] = mapped_column(Text, default="")
    updates: Mapped[int] = mapped_column(Integer, default=0)
    # ML engine state
    intent: Mapped[str | None] = mapped_column(String(40), nullable=True, default="")
    slots: Mapped[str | None] = mapped_column(Text, nullable=True)            # JSON dict
    pending: Mapped[str | None] = mapped_column(String(40), nullable=True)    # question waiting for an answer
    questions_asked: Mapped[int | None] = mapped_column(Integer, nullable=True, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "status": self.status,
            "title": self.title,
            "original_request": self.original_request,
            "detected_language": self.detected_language,
            "interpreted_problem": self.interpreted_problem,
            "desired_goal": self.desired_goal,
            "known_facts": loads(self.known_facts, []),
            "missing_info": loads(self.missing_info, []),
            "constraints": loads(self.constraints, []),
            "sub_goals": loads(self.sub_goals, []),
            "confidence": round(self.confidence or 0, 2),
            "next_action": {"type": self.next_action_type, "description": self.next_action},
            "updates": self.updates,
            "intent": self.intent or "",
            "card": (loads(self.slots, {}) or {}).get("_card") if self.slots else None,   # an answer's examples, for the side panel
            "cards": (loads(self.slots, {}) or {}).get("_cards") or [] if self.slots else [],   # ... and the earlier answers' ones
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }

    def summary(self) -> dict[str, Any]:
        return {"id": self.id, "title": self.title, "status": self.status,
                "updated_at": self.updated_at.isoformat() if self.updated_at else None}


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    visitor_id: Mapped[str] = mapped_column(String(64), index=True)
    goal_id: Mapped[int | None] = mapped_column(ForeignKey("goals.id"), nullable=True, index=True)
    role: Mapped[str] = mapped_column(String(12))  # user / assistant
    text: Mapped[str] = mapped_column(Text)
    relation: Mapped[str] = mapped_column(String(24), default="")  # how it touched the goal state
    provider: Mapped[str] = mapped_column(String(20), default="")
    intent: Mapped[str | None] = mapped_column(String(40), nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class UsageCounter(Base):
    __tablename__ = "usage_counters"
    __table_args__ = (UniqueConstraint("day", "scope", name="uq_usage_day_scope"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    day: Mapped[str] = mapped_column(String(10))
    scope: Mapped[str] = mapped_column(String(80))  # "all" or "visitor:<id>"
    count: Mapped[int] = mapped_column(Integer, default=0)


class Agent(Base):
    """An agent assembled for a goal from a recipe: what it does, its inputs, its schedule."""

    __tablename__ = "agents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    visitor_id: Mapped[str] = mapped_column(String(64), index=True)
    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id"), index=True)
    recipe: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20), default="proposed")  # proposed / needs_input / running / active / done / failed / paused
    inputs: Mapped[str | None] = mapped_column(Text, nullable=True)       # JSON
    interval_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class AgentRun(Base):
    __tablename__ = "agent_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="running")    # running / done / failed
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    result: Mapped[str | None] = mapped_column(Text, nullable=True)       # JSON
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class OwnerContact(Base):
    """The business owner's verified email. Nothing is sent to customers until it's verified."""

    __tablename__ = "owner_contacts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    visitor_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(320))
    business_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    code_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    code_sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    codes_today: Mapped[int] = mapped_column(Integer, default=0)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class SentEmail(Base):
    """Every email an agent sends to someone, for caps, the owner's log, and stopping requests."""

    __tablename__ = "sent_emails"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    visitor_id: Mapped[str] = mapped_column(String(64), index=True)
    agent_id: Mapped[int] = mapped_column(Integer, index=True)
    to_email: Mapped[str] = mapped_column(String(320), index=True)
    subject: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20))   # sent / failed
    error: Mapped[str | None] = mapped_column(String(300), nullable=True)
    sent_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class Connector(Base):
    """A small program on the user's own server that talks to their database. Its token is shown once."""

    __tablename__ = "connectors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    visitor_id: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(80))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    token_hint: Mapped[str] = mapped_column(String(12))
    status: Mapped[str] = mapped_column(String(20), default="waiting")   # waiting / online / disconnected
    db_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    db_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    version: Mapped[str | None] = mapped_column(String(20), nullable=True)
    can_write: Mapped[bool | None] = mapped_column(Boolean, nullable=True, default=False)
    host_label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    kind: Mapped[str | None] = mapped_column(String(10), nullable=True, default="agent")   # agent (runs on their server) / direct
    allow_changes: Mapped[bool | None] = mapped_column(Boolean, nullable=True, default=False)   # owner opted in to approved changes
    secret: Mapped[str | None] = mapped_column(Text, nullable=True)   # direct only: encrypted connection details
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ConnectorJob(Base):
    """One approved piece of work for a connector: look at tables, run a read-only query, export, health."""

    __tablename__ = "connector_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    connector_id: Mapped[int] = mapped_column(ForeignKey("connectors.id"), index=True)
    agent_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(20))        # schema / query / export / explain / health / live / change / undo
    summary: Mapped[str | None] = mapped_column(String(300), nullable=True)   # for the activity log, never contains data values
    payload: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="queued", index=True)   # queued / claimed / done / failed / expired
    result: Mapped[str | None] = mapped_column(Text(4_000_000), nullable=True)   # MEDIUMTEXT on MySQL
    error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    file_path: Mapped[str | None] = mapped_column(String(300), nullable=True)
    undo_blob: Mapped[str | None] = mapped_column(Text(16_000_000), nullable=True)   # direct connections only: encrypted copy for Undo
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ExpertRequest(Base):
    """Someone asked for a human expert. Kept only to contact them; deleted on request or after 180 days."""

    __tablename__ = "expert_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    visitor_id: Mapped[str] = mapped_column(String(64), index=True)
    goal_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    topic: Mapped[str] = mapped_column(String(200))             # what Qerycel understood (goal title)
    intent: Mapped[str | None] = mapped_column(String(40), nullable=True)
    need: Mapped[str] = mapped_column(Text)                     # in the user's words
    name: Mapped[str] = mapped_column(String(80))
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    contact: Mapped[str] = mapped_column(String(12), default="whatsapp")   # whatsapp / call / email
    lang: Mapped[str] = mapped_column(String(4), default="hi")
    status: Mapped[str] = mapped_column(String(12), default="new", index=True)   # new / talking / done / spam
    note: Mapped[str | None] = mapped_column(Text, nullable=True)            # the admin's own note
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class LearnRequest(Base):
    """A problem an agent couldn't understand well, sent by the user with one click ("None of these").
    Only the scrubbed sentence is kept (no emails, links, numbers, keys, no visitor id). The nightly learning reads
    these first. Deleted after 180 days."""

    __tablename__ = "learn_requests"

    verified: Mapped[bool | None] = mapped_column(Boolean, default=False, nullable=True)  # legacy signals are unverified
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    brain: Mapped[str] = mapped_column(String(20), index=True)          # database / php / office / general
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True)  # brain + normalized text
    text: Mapped[str] = mapped_column(String(300))
    guess: Mapped[str | None] = mapped_column(String(80), nullable=True)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    count: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(12), default="new", index=True)   # new / learned / ignored
    first_seen: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_seen: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class LearnMiss(Base):
    """An answer the user said was wrong ("still not right", "galat hai"): what they said, the agent's own masked copy of
    what it was working on (every value hidden by the agent's pack), and the answer it gave. Same miss again = count + 1,
    never a new row. No visitor id. The nightly learning reads these; deleted after 180 days."""

    __tablename__ = "learn_misses"

    verified: Mapped[bool | None] = mapped_column(Boolean, default=False, nullable=True)  # legacy signals are unverified
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    brain: Mapped[str] = mapped_column(String(20), index=True)
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True)  # brain + normalized detail
    said: Mapped[str] = mapped_column(String(300))
    detail: Mapped[str] = mapped_column(Text)                           # at most 4000 characters, values hidden
    answer: Mapped[str] = mapped_column(String(300), default="")
    count: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(12), default="new", index=True)   # new / learned / ignored
    first_seen: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_seen: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class LearnVote(Base):
    """'I meant this one': a user picked the right meaning for a sentence. voter = keyed fingerprint, never the id.
    Deleted after 90 days; three different people agreeing teaches the brain (LearnedPhrase)."""

    __tablename__ = "learn_votes"
    __table_args__ = (UniqueConstraint("phrase_fp", "voter"),)

    verified: Mapped[bool | None] = mapped_column(Boolean, default=False, nullable=True)  # legacy signals are unverified
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    brain: Mapped[str] = mapped_column(String(20))
    phrase_fp: Mapped[str] = mapped_column(String(64), index=True)
    text: Mapped[str] = mapped_column(String(300))
    label: Mapped[str] = mapped_column(String(80))
    voter: Mapped[str] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class LearnedPhrase(Base):
    """A new way of saying a known problem, learned from users. The brains train on these (auto/approved)."""

    __tablename__ = "learned_phrases"
    __table_args__ = (UniqueConstraint("brain", "phrase_fp"),)

    verified: Mapped[bool | None] = mapped_column(Boolean, default=False, nullable=True)  # legacy signals are unverified
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    brain: Mapped[str] = mapped_column(String(20), index=True)
    phrase_fp: Mapped[str] = mapped_column(String(64))
    text: Mapped[str] = mapped_column(String(300))
    label: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(12), default="auto", index=True)   # auto / approved / rejected
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class OfficeFile(Base):
    """A file someone gave the Microsoft agent. The file, its report and any fixed copy are deleted after 1 hour."""

    __tablename__ = "office_files"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    token: Mapped[str] = mapped_column(String(40), unique=True)          # what the browser uses; ids aren't guessable
    visitor_id: Mapped[str] = mapped_column(String(64), index=True)
    agent_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    size: Mapped[int] = mapped_column(Integer, default=0)
    received: Mapped[int] = mapped_column(Integer, default=0)
    path: Mapped[str | None] = mapped_column(String(300), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="uploading")   # uploading / queued / working / ready / error / removed
    task: Mapped[str | None] = mapped_column(String(16), nullable=True)   # scan / fix / compare
    args: Mapped[str | None] = mapped_column(Text, nullable=True)         # JSON: what the task needs, so it can resume after a restart
    versions: Mapped[str | None] = mapped_column(Text, nullable=True)     # JSON: every step [{path, ops, changes}], first = the upload
    report: Mapped[str | None] = mapped_column(Text(16_000_000), nullable=True)    # JSON: addresses and counts, no values
    result_path: Mapped[str | None] = mapped_column(String(300), nullable=True)
    result_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    result: Mapped[str | None] = mapped_column(Text, nullable=True)       # JSON summary of the fix / compare
    error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class PatternStep(Base):
    """How often one kind of question follows another (anonymous: labels only, never text, files or who asked).
    prev2/prev1 = the two question patterns before; '*' = not used (shorter history)."""

    __tablename__ = "pattern_steps"
    __table_args__ = (UniqueConstraint("brain", "prev2", "prev1", "nxt"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    brain: Mapped[str] = mapped_column(String(20), index=True)
    prev2: Mapped[str] = mapped_column(String(40))
    prev1: Mapped[str] = mapped_column(String(40))
    nxt: Mapped[str] = mapped_column(String(40))
    weight: Mapped[float] = mapped_column(Float, default=0.0)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class MindSession(Base):
    """What the agent has worked out about the person in one conversation: their goal, level, urgency, control,
    the patterns asked so far. No file contents."""

    __tablename__ = "mind_sessions"

    goal_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    visitor_id: Mapped[str] = mapped_column(String(64), index=True)
    data: Mapped[str] = mapped_column(Text, default="{}")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class VisitorStyle(Base):
    """How a returning person likes to work (language, level, formulas or not, ask first or just do it). No contents."""

    __tablename__ = "visitor_styles"

    visitor_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    data: Mapped[str] = mapped_column(Text, default="{}")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class PersonalStep(Base):
    """One person's own question habits (who = a one-way fingerprint of their browser id; labels only, never text).
    Deleted with 'Delete all my data' and after 180 days without use."""

    __tablename__ = "personal_steps"
    __table_args__ = (UniqueConstraint("who", "brain", "prev1", "nxt"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    who: Mapped[str] = mapped_column(String(64), index=True)
    brain: Mapped[str] = mapped_column(String(20))
    prev1: Mapped[str] = mapped_column(String(40))
    nxt: Mapped[str] = mapped_column(String(40))
    weight: Mapped[float] = mapped_column(Float, default=0.0)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class User(Base):
    """A free account. Chats belong to the account's own visitor id, so the rest of the app needs no change."""
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str] = mapped_column(String(20))
    email: Mapped[str] = mapped_column(String(190), unique=True, index=True)      # stored lower-case
    location: Mapped[str] = mapped_column(String(120))
    username: Mapped[str] = mapped_column(String(30), unique=True, index=True)    # stored lower-case
    password_hash: Mapped[str] = mapped_column(String(255))
    why: Mapped[str] = mapped_column(Text, default="")                              # "why are you here": their work / business
    visitor_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class UserSession(Base):
    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)  # sha256 of the cookie; the cookie itself is never stored
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    stepup_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)   # last email code for the database area
    db_seen_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)  # last use of the database area (15 min idle lock)
    ip: Mapped[str] = mapped_column(String(64), default="")


class EmailCode(Base):
    __tablename__ = "email_codes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    purpose: Mapped[str] = mapped_column(String(20))          # verify / reset / database
    code_hash: Mapped[str] = mapped_column(String(100))     # "<salt>$<hmac>" = 81 characters
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    used: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime)


class AuthAttempt(Base):
    """One row per attempt (login, signup, code); limits count recent rows, so every app process sees the same numbers."""
    __tablename__ = "auth_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(120), index=True)   # e.g. "login-ip:1.2.3.4", "login-user:5"
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class DbConnectLog(Base):
    """Every attempt to connect a database from the locked area: when, where from, to which server. No passwords."""
    __tablename__ = "db_connect_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    host: Mapped[str] = mapped_column(String(200))
    database: Mapped[str] = mapped_column(String(120), default="")
    ip: Mapped[str] = mapped_column(String(64), default="")
    ok: Mapped[bool] = mapped_column(Boolean, default=False)
    note: Mapped[str] = mapped_column(String(200), default="")


class Enquiry(Base):
    """Someone interested in Qerycel filled the enquiry form. Kept to reply to them; deleted on request or after
    a year (app/services/enquiry.py)."""
    __tablename__ = "enquiries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    email: Mapped[str] = mapped_column(String(190), index=True)
    phone: Mapped[str] = mapped_column(String(30), default="")
    company: Mapped[str] = mapped_column(String(120), default="")
    role: Mapped[str] = mapped_column(String(30), default="")          # developer / dba / business / student / other
    interest: Mapped[str] = mapped_column(String(200), default="[]")   # JSON list: dbaba / sheetu / website / automation / other
    team: Mapped[str] = mapped_column(String(20), default="")          # just me / 2-10 / 11-50 / 51+
    message: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(60), default="")        # the page it came from
    visitor_id: Mapped[str] = mapped_column(String(64), default="", index=True)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(12), default="new", index=True)   # new / talking / customer / closed / spam
    note: Mapped[str | None] = mapped_column(Text, nullable=True)                 # the admin's own note
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class Feedback(Base):
    """What a visitor said in the small feedback form: did it help, and in their own words why. Deleted after a year, or at
    once with "Delete all my data" (app/services/feedback.py)."""
    __tablename__ = "feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    rating: Mapped[str] = mapped_column(String(8), default="")          # yes / partly / no / '' (only words)
    message: Mapped[str] = mapped_column(Text, default="")
    email: Mapped[str] = mapped_column(String(190), default="")         # only if they want a reply
    page: Mapped[str] = mapped_column(String(60), default="")
    visitor_id: Mapped[str] = mapped_column(String(64), default="", index=True)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    who: Mapped[str] = mapped_column(String(80))
    action: Mapped[str] = mapped_column(String(40), index=True)
    target: Mapped[str] = mapped_column(String(80))
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    ip_hash: Mapped[str] = mapped_column(String(64))
