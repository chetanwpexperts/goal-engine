"""Persistence for database connectors and their jobs (read by DBaba's audit and its reports)."""
from sqlalchemy.orm import Session

from app.domain.models import Connector, ConnectorJob


def connector(db: Session, connector_id: int) -> Connector | None:
    return db.get(Connector, connector_id)


def job(db: Session, job_id: int) -> ConnectorJob | None:
    return db.get(ConnectorJob, job_id)


def latest_schema(db: Session, connector_id: int) -> dict | None:
    """The tables the connector last read (its newest finished schema job), or None."""
    from sqlalchemy import select

    from app.domain.models import loads

    j = db.scalar(select(ConnectorJob).where(ConnectorJob.connector_id == connector_id, ConnectorJob.kind == "schema",
                                             ConnectorJob.status == "done").order_by(ConnectorJob.id.desc()).limit(1))
    return loads(j.result, None) if j else None
