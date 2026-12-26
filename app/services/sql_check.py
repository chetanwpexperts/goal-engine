"""One SQL check for editor extensions: no login, no chat, nothing about the query is stored.

The query is only read, never run. Its own daily allowance: chats and the guest message limit are not touched."""
import threading

from sqlalchemy.orm import Session

from app.data import guest as guest_data
from app.products.dbaba.sql import analyze_sql
from app.products.shared.core import _sql_summary
from app.security.secrets import fingerprint
from app.services.limits import LimitReached, _counter, _today

PER_ADDRESS_A_DAY = 50
ALL_A_DAY = 5000                         # protects the shared server
_running = threading.BoundedSemaphore(2)  # a long query takes over a second of CPU


class Busy(RuntimeError):
    pass


def check(db: Session, sql: str, database: str, address: str) -> dict:
    day = _today()
    mine = _counter(db, day, "sqlcheck:" + fingerprint(address or "unknown"))
    everyone = _counter(db, day, "sqlcheck:all")
    if not _running.acquire(timeout=10):
        raise Busy("DBaba is busy. Try again in a moment.")
    try:
        # the same atomic "add one unless full" the guest allowance uses; works for any counter row
        if not guest_data.reserve(db, mine.id, PER_ADDRESS_A_DAY):
            raise LimitReached(f"You've used today's {PER_ADDRESS_A_DAY} free checks. They reset tomorrow.")
        if not guest_data.reserve(db, everyone.id, ALL_A_DAY):
            raise LimitReached("Free checks are full for today. Please try again tomorrow.")
        reply = _sql_summary(analyze_sql(sql, engine=database), False)
        db.refresh(mine)
        return {"reply": reply, "remaining_today": max(0, PER_ADDRESS_A_DAY - mine.count)}
    finally:
        _running.release()
