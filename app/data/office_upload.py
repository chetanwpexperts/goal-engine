"""Persistence checks for office uploads."""
from sqlalchemy.orm import Session

from app.domain.models import Agent


def is_upload_agent(db: Session, agent_id: int, visitor: str) -> bool:
    """Check that the requested agent belongs to this visitor and handles office files."""
    agent = db.get(Agent, agent_id)
    return bool(agent and agent.visitor_id == visitor and agent.recipe == "office")
