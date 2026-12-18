"""Sheetu product (Excel and Word). Its word reading is shared with DBaba: app/products/shared/meaning.py."""
from app.products.shared import bridge


def _file_open(db, goal) -> bool:
    """A spreadsheet is open in this conversation (its follow-ups are about that file)."""
    from app.products.sheetu import office_agent

    agent = office_agent.goal_agent(db, goal) if goal is not None else None
    return bool(agent is not None and office_agent.open_file(db, agent) is not None)


bridge.provide("sheetu.file_open", _file_open)
