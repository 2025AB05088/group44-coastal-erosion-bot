"""Owner: M4. Validation rules and report-workflow tests."""
from src.report import submit_report
from src.schemas import Status
from src.validation import validate


def test_validate_returns_list():
    assert isinstance(validate({}, {}, []), list)


def test_report_never_accepted_with_open_flags():
    result = submit_report("test-session")
    assert result["status"] in set(Status)
    if result.get("open_flags"):
        assert result.get("report_status") != "ACCEPTED"


# TODO(M4): one test per rule (tide window, plausibility jump, unit mix-up, duplicate, future time),
#           flag precision/recall on the deliberately bad seeded records.
