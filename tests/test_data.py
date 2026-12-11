"""Database, seed and tide-tool tests."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone

from data.seed import build, ensure_ready
from src import db
from src.schemas import Status
from src.tide import get_tide


def test_schema_creates_all_tables():
    conn = db.connect(":memory:")
    db.init_db(conn)
    tables = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"stations", "tide_readings", "observations", "field_reports", "audit_log"} <= tables


def test_seed_is_complete(seeded_db):
    conn = db.connect()
    assert conn.execute("SELECT COUNT(*) FROM stations").fetchone()[0] == 6
    assert conn.execute("SELECT COUNT(*) FROM tide_readings WHERE station_id = 'CE-05'").fetchone()[0] == 0
    labels = {r[0] for r in conn.execute("SELECT DISTINCT seed_label FROM observations")}
    assert labels == {"GOOD", "RANGE", "TIDE_WINDOW", "DUPLICATE", "JUMP"}


def test_startup_refresh_preserves_existing_data(tmp_path, monkeypatch):
    path = tmp_path / "coastal.db"
    monkeypatch.setenv("DB_PATH", str(path))
    initial = datetime(2026, 11, 1, tzinfo=timezone.utc)
    assert ensure_ready(initial)
    obs = {"station": "CE-01", "time": initial.isoformat(), "type": "shoreline", "value_m": 40.1}
    initial_tide = get_tide("CE-01", obs["time"])
    saved = db.save_observation(obs, initial_tide, [], "review")
    report = db.save_report("review", "ACCEPTED", [saved["id"]])
    assert saved["status"] == report["status"] == Status.SUCCESS

    later = initial + timedelta(days=4)
    assert ensure_ready(later)
    assert not ensure_ready(later)
    build(str(path), later)  # Running the setup command again is safe.
    assert get_tide("CE-01", later.isoformat())["status"] == Status.SUCCESS
    assert get_tide("CE-01", obs["time"]) == initial_tide
    assert db.get_observation(saved["id"])["value_m"] == 40.1
    conn = db.connect()
    try:
        assert conn.execute("SELECT status FROM field_reports WHERE id = ?", (report["report_id"],)).fetchone()[0] == "ACCEPTED"
        assert conn.execute("SELECT COUNT(*) FROM observations WHERE session_id = 'seed'").fetchone()[0] == 20
        actions = [row[0] for row in conn.execute("SELECT action FROM audit_log ORDER BY id")]
        assert actions == ["seed", "save_observation", "submit_report", "refresh_tides"]
    finally:
        conn.close()


def test_tide_interpolates_between_readings(seeded_db):
    conn = db.connect()
    r0, r1 = conn.execute("SELECT observed_at, tide_m FROM tide_readings WHERE station_id = 'CE-01' "
                          "ORDER BY observed_at LIMIT 2 OFFSET 100").fetchall()
    midpoint = datetime.fromisoformat(r0["observed_at"]) + timedelta(minutes=7, seconds=30)
    result = get_tide("CE-01", midpoint.isoformat())
    assert result["status"] == Status.SUCCESS
    assert abs(result["tide_m"] - (r0["tide_m"] + r1["tide_m"]) / 2) < 0.01
    assert result["trend"] == ("rising" if r1["tide_m"] > r0["tide_m"] else "falling")


def test_tide_accepts_local_time(seeded_db):
    utc = datetime.now(timezone.utc).replace(second=0, microsecond=0) - timedelta(hours=3)
    ist = utc.astimezone(timezone(timedelta(hours=5, minutes=30)))
    assert get_tide("CE-02", utc.isoformat())["tide_m"] == get_tide("CE-02", ist.isoformat())["tide_m"]


def test_tide_uses_an_exact_reading_at_the_end_of_coverage(seeded_db):
    with closing(db.connect()) as conn:
        last = conn.execute("SELECT observed_at, tide_m FROM tide_readings WHERE station_id = 'CE-01' "
                            "ORDER BY observed_at DESC LIMIT 1").fetchone()
    lookup = get_tide("CE-01", last["observed_at"])
    assert lookup["status"] == Status.SUCCESS
    assert lookup["tide_m"] == round(last["tide_m"], 2)


def test_tide_fails_for_unknown_station(seeded_db):
    result = get_tide("CE-99", datetime.now(timezone.utc).isoformat())
    assert result["status"] == Status.FAILED and "unknown station" in result["reason"]


def test_tide_fails_when_gauge_offline(seeded_db):
    result = get_tide("CE-05", datetime.now(timezone.utc).isoformat())
    assert result["status"] == Status.FAILED and "offline" in result["reason"]


def test_tide_fails_outside_data_window(seeded_db):
    result = get_tide("CE-01", (datetime.now(timezone.utc) - timedelta(days=90)).isoformat())
    assert result["status"] == Status.FAILED


def test_save_and_read_back_with_audit(seeded_db):
    obs = {"station": "CE-01", "time": "2026-11-28T10:40:00+05:30", "type": "shoreline", "value_m": 40.2}
    saved = db.save_observation(obs, {"tide_m": 0.4}, [], "s1")
    assert saved["status"] == Status.SUCCESS
    row = db.get_observation(saved["id"])
    assert row["time"] == "2026-11-28T05:10:00+00:00" and row["status"] == "CLEAN"
    audit = db.connect().execute("SELECT status FROM audit_log WHERE action = 'save_observation'").fetchone()
    assert audit["status"] == "SUCCESS"


def test_save_unknown_station_fails_gracefully(seeded_db):
    obs = {"station": "CE-99", "time": "2026-11-28T10:40:00+05:30", "type": "shoreline", "value_m": 40.2}
    saved = db.save_observation(obs, {}, [], "s1")
    assert saved["status"] == Status.FAILED and "database error" in saved["reason"]


def test_concurrent_exact_observation_saves_return_one_id(seeded_db):
    obs = {"station": "CE-01", "time": "2026-11-28T10:40:00+05:30", "type": "shoreline", "value_m": 40.2}
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = [pool.submit(db.save_observation, obs, {}, [], "repeat") for _ in range(2)]
        results = [task.result() for task in pending]
    assert all(result["status"] == Status.SUCCESS for result in results)
    assert results[0]["id"] == results[1]["id"]
    assert sum(result.get("already_saved", False) for result in results) == 1
    assert len(db.session_observations("repeat")) == 1
    assert db.save_observation(obs, {}, [], "other-session")["id"] != results[0]["id"]


def test_resolve_needs_open_flags(seeded_db):
    obs = {"station": "CE-01", "time": "2026-11-28T10:40:00+05:30", "type": "shoreline", "value_m": 40.2}
    clean = db.save_observation(obs, {}, [], "s1")
    assert db.resolve_observation(clean["id"], "why")["status"] == Status.FAILED


def test_note_cannot_resolve_an_impossible_value(seeded_db):
    obs = {"station": "CE-06", "time": "2026-11-28T10:00:00+05:30", "type": "cliff_top", "value_m": 1180.0}
    saved = db.save_observation(obs, {}, [{"rule": "RANGE", "severity": "flag", "message": "x"}], "s1")
    result = db.resolve_observation(saved["id"], "ok")
    assert result["status"] == Status.FAILED and "RANGE" in result["reason"]
    assert db.get_observation(saved["id"])["status"] == "FLAGGED"
