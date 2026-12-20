"""Server-authenticated request identity, never a value supplied in a learning payload."""
from contextvars import ContextVar

verified_visitor: ContextVar[str | None] = ContextVar("verified_learning_visitor", default=None)
