"""Website check persistence."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.models import AgentRun


def latest_run_done(db: Session, agent_id: int) -> bool:
    """Whether the most recent run for this agent finished successfully."""
    run = db.scalars(select(AgentRun).where(AgentRun.agent_id == agent_id).order_by(AgentRun.id.desc()).limit(1)).first()
    return bool(run is not None and run.status == "done")
