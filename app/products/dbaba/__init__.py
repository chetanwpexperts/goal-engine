"""DBaba product."""
from app.products.shared import bridge
from app.products.dbaba.dbknow import concepts

bridge.provide("dbaba.concept_match", concepts.match)


def _sql_request(text: str) -> bool:
    from app.products.dbaba import sqlwrite

    return sqlwrite.is_request(text)


bridge.provide("dbaba.sql_request", _sql_request)


def _expert_question(text: str) -> bool:
    from app.products.dbaba import sqlexpert

    return sqlexpert.match(text) is not None


bridge.provide("dbaba.expert_question", _expert_question)


def _report_from_db(db, goal, text: str) -> bool:
    from app.products.dbaba import database

    return database.db_report_wanted(db, goal, text)


bridge.provide("dbaba.report_from_db", _report_from_db)
