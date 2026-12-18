"""Persistence for database connectors and their jobs (read by DBaba's audit)."""
from sqlalchemy.orm import Session

from app.domain.models import Connector, ConnectorJob


def connector(db: Session, connector_id: int) -> Connector | None:
    return db.get(Connector, connector_id)


def job(db: Session, job_id: int) -> ConnectorJob | None:
    return db.get(ConnectorJob, job_id)
