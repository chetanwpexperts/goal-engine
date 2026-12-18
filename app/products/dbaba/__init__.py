"""DBaba product."""
from app.products.shared import bridge
from app.products.dbaba.dbknow import concepts

bridge.provide("dbaba.concept_match", concepts.match)


def _sql_request(text: str) -> bool:
    from app.products.dbaba import sqlwrite

    return sqlwrite.is_request(text)


bridge.provide("dbaba.sql_request", _sql_request)
