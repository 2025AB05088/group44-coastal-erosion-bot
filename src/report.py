"""Field-report workflow: DRAFT -> PENDING_APPROVAL -> ACCEPTED / REJECTED.

Owner: M4
Hard rule: a report is NEVER accepted while any observation in it has an open flag.
"""
from src.schemas import Status


def submit_report(session_id: str) -> dict:
    """Compile this session's observations into a field report.

    Returns {"status": Status.SUCCESS, "report_status": "ACCEPTED", "open_flags": []}
         or {"status": Status.PENDING_APPROVAL, "report_status": "PENDING_APPROVAL", "open_flags": [...]}
         or {"status": Status.FAILED, "reason": "..."}

    TODO(M4)
    """
    return {"status": Status.FAILED, "open_flags": [], "reason": "submit_report not implemented yet"}
