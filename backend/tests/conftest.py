import pytest

from app.db import database


@pytest.fixture(autouse=True)
def fresh_database(tmp_path):
    """Every test gets its own empty database file, so tests never see each other's trips."""
    database.configure(f"sqlite:///{tmp_path / 'test.db'}")
    yield
