"""Field-report workflow. Each submit creates a new report row: ACCEPTED when no flag is open,
otherwise PENDING_APPROVAL. REJECTED is reserved for Phase II.

Hard rule: a report is never accepted while any observation in it has an open flag.
Supervisor notification is SIMULATED in Phase I (no real message is sent).
"""
from src import db
from src.schemas import Status


def submit_report(session_id: str) -> dict:
    """Compile this session's observations into a field report.

    Returns {"status": Status.SUCCESS, "report_status": "ACCEPTED", "open_flags": [], ...}
         or {"status": Status.PENDING_APPROVAL, "report_status": "PENDING_APPROVAL", "open_flags": [...], ...}
         or {"status": Status.FAILED, "reason": "...", "open_flags": []}
    """
    observations = db.session_observations(session_id)
    if not observations:
        return {"status": Status.FAILED, "reason": "this session has no observations to report", "open_flags": []}

    open_flags = [{"observation_id": o["id"], "station": o["station"], **f}
                  for o in observations if o["status"] == "FLAGGED" for f in o["flags"]]
    report_status = "PENDING_APPROVAL" if open_flags else "ACCEPTED"
    saved = db.save_report(session_id, report_status, [o["id"] for o in observations])
    if saved["status"] != Status.SUCCESS:
        return {"status": Status.FAILED, "reason": saved["reason"], "open_flags": open_flags}

    result = {"report_id": saved["report_id"], "report_status": report_status,
              "observations": len(observations), "open_flags": open_flags}
    if open_flags:
        return {"status": Status.PENDING_APPROVAL, **result, "notification": Status.SIMULATED}
    return {"status": Status.SUCCESS, **result}
