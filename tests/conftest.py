"""Shared fixtures: a fresh seeded database per test. Owner: M3."""
import pytest

from data.seed import build


@pytest.fixture(autouse=True)
def fixed_timezone(monkeypatch):
    monkeypatch.setenv("TIMEZONE", "Asia/Kolkata")


@pytest.fixture
def seeded_db(tmp_path, monkeypatch):
    """A fresh synthetic database for each test, so tests never touch data/coastal.db."""
    path = tmp_path / "test.db"
    monkeypatch.setenv("DB_PATH", str(path))
    build(str(path))
    return path
