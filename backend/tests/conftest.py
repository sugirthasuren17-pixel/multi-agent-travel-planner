import pytest

from app.api.auth import CurrentUser, get_current_user
from app.db import database
from app.main import app

TEST_USER = CurrentUser(id="test-user", email="tester@example.com")


@pytest.fixture(autouse=True)
def fresh_database(tmp_path):
    """Every test gets its own empty database file, so tests never see each other's trips."""
    database.configure(f"sqlite:///{tmp_path / 'test.db'}")
    yield


@pytest.fixture(autouse=True)
def signed_in_as_test_user():
    """Most tests are about trips, not sign-in, so requests run as TEST_USER. test_auth.py checks real sign-in."""
    app.dependency_overrides[get_current_user] = lambda: TEST_USER
    yield
    app.dependency_overrides.clear()
