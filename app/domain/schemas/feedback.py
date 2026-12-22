"""Validation schemas for feedback."""

from pydantic import BaseModel


class FeedbackIn(BaseModel):
    rating: str = ""
    message: str = ""
    email: str = ""
    page: str = ""
    website: str = ""          # honeypot: people never see it, bots fill it
