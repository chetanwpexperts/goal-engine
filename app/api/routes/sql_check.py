"""SQL check for editor extensions."""
from typing import Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.security.permissions import require
from app.services import accounts, sql_check as service
from app.services.limits import LimitReached

router = APIRouter()


class SqlCheckIn(BaseModel):
    sql: str = Field(min_length=1, max_length=10000)
    database: Literal["mysql", "mariadb", "postgresql"] = "mysql"


@router.post("/api/check-sql", dependencies=[Depends(require("public"))])
def check_sql(body: SqlCheckIn, request: Request, db: Session = Depends(get_db)):
    try:
        return service.check(db, body.sql, body.database, accounts.client_ip(request))
    except LimitReached as exc:
        return JSONResponse({"error": str(exc)}, status_code=429)
    except service.Busy as exc:
        return JSONResponse({"error": str(exc)}, status_code=503)
