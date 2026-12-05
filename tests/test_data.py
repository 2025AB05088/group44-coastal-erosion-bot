"""Owner: M3. Database and tide-tool tests."""
from src import db
from src.schemas import Status
from src.tide import get_tide


def test_schema_creates_all_tables():
    conn = db.connect(":memory:")
    db.init_db(conn)
    tables = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"stations", "tide_readings", "observations", "field_reports", "audit_log"} <= tables


def test_tide_returns_a_status():
    assert get_tide("CE-99", "2026-11-28T10:40:00+05:30")["status"] in set(Status)


# TODO(M3): interpolation between two readings, rising/falling trend,
#           FAILED for an unknown station or missing readings (negative test).
