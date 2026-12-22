"""Accounts and privacy: sign-up, sign-in, tokens, and that users cannot reach each other's trips."""
import time
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.api.auth import get_current_user
from app.main import app
from app.schemas.trip import TripRequest
from app.services import auth as auth_service
from app.services import jobs, plan_store

from test_workflow import make_request, run  # noqa: F401  (run installs the fake agents)


@pytest.fixture
def client():
    app.dependency_overrides.pop(get_current_user, None)  # these tests use the real sign-in check
    return TestClient(app)


def sign_up(client, email="alice@example.com", password="correct-horse"):
    response = client.post("/auth/register", json={"email": email, "password": password})
    assert response.status_code == 201, response.text
    body = response.json()
    return {"Authorization": f"Bearer {body['token']}"}, body["user"]["id"]


def test_passwords_are_hashed_not_stored_as_typed():
    stored = auth_service.hash_password("correct horse")
    assert "correct horse" not in stored
    assert auth_service.verify_password("correct horse", stored)
    assert not auth_service.verify_password("wrong guess", stored)
    assert not auth_service.verify_password("anything", "not-a-hash")


def test_tokens_expire_and_cannot_be_altered():
    token = auth_service.create_token("user-1", ttl_hours=1)
    assert auth_service.read_token(token) == "user-1"
    assert auth_service.read_token(token, now=time.time() + 7200) is None  # expired after an hour
    body, signature = token.split(".")
    assert auth_service.read_token(f"{body}.{'A' * len(signature)}") is None  # forged signature
    assert auth_service.read_token("garbage") is None


def test_sign_up_then_sign_in(client):
    headers, user_id = sign_up(client)
    assert client.get("/auth/me", headers=headers).json() == {"id": user_id, "email": "alice@example.com"}

    assert client.post("/auth/login", json={"email": "ALICE@example.com", "password": "correct-horse"}).status_code == 200
    wrong = client.post("/auth/login", json={"email": "alice@example.com", "password": "nope-nope-nope"})
    unknown = client.post("/auth/login", json={"email": "nobody@example.com", "password": "nope-nope-nope"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()  # the same message, so the email cannot be guessed this way


def test_sign_up_rules(client):
    sign_up(client)
    assert client.post("/auth/register", json={"email": "alice@example.com", "password": "another-pass"}).status_code == 409
    assert client.post("/auth/register", json={"email": "not-an-email", "password": "long-enough"}).status_code == 422
    assert client.post("/auth/register", json={"email": "bob@example.com", "password": "short"}).status_code == 422


def test_every_trip_route_needs_a_sign_in(client, run):
    state, _ = run(make_request())
    plan_id = plan_store.save(state, owner_id="someone")
    requests = [
        ("get", "/trips"), ("get", f"/trips/{plan_id}"), ("get", f"/trips/{plan_id}/pdf"),
        ("get", f"/trips/{plan_id}/map"), ("get", f"/trips/{plan_id}/compare"), ("get", f"/trips/{plan_id}/chat"),
        ("delete", f"/trips/{plan_id}"), ("patch", f"/trips/{plan_id}"), ("post", f"/trips/{plan_id}/duplicate"),
        ("get", "/trips/jobs/anything"),
    ]
    for method, path in requests:
        kwargs = {"json": {"title": "x"}} if method == "patch" else {}
        assert getattr(client, method)(path, **kwargs).status_code == 401, f"{method} {path} must need a sign-in"
    assert client.get("/trips", headers={"Authorization": "Bearer forged.token"}).status_code == 401


def test_users_cannot_see_or_change_each_others_trips(client, run):
    alice_headers, alice_id = sign_up(client, "alice@example.com")
    bob_headers, _ = sign_up(client, "bob@example.com")
    state, _ = run(make_request())
    plan_id = plan_store.save(state, owner_id=alice_id)

    assert client.get(f"/trips/{plan_id}", headers=alice_headers).status_code == 200
    assert client.get(f"/trips/{plan_id}", headers=bob_headers).status_code == 404
    assert client.get(f"/trips/{plan_id}/pdf", headers=bob_headers).status_code == 404
    assert client.get(f"/trips/{plan_id}/map", headers=bob_headers).status_code == 404
    assert client.post(f"/trips/{plan_id}/chat", json={"message": "hi"}, headers=bob_headers).status_code == 404
    assert client.patch(f"/trips/{plan_id}", json={"title": "stolen"}, headers=bob_headers).status_code == 404
    assert client.post(f"/trips/{plan_id}/duplicate", headers=bob_headers).status_code == 404
    assert client.delete(f"/trips/{plan_id}", headers=bob_headers).status_code == 404

    assert client.get("/trips", headers=bob_headers).json()["trips"] == []
    assert [t["plan_id"] for t in client.get("/trips", headers=alice_headers).json()["trips"]] == [plan_id]
    assert plan_store.get(plan_id, owner_id=alice_id)["budget"].total_estimated > 0  # untouched by Bob's attempts


def test_planning_jobs_are_private(client, monkeypatch):
    def quick(initial):
        yield {**initial, "final_status": "approved"}

    monkeypatch.setattr(jobs, "_stream", quick)
    alice_headers, _ = sign_up(client, "alice@example.com")
    bob_headers, _ = sign_up(client, "bob@example.com")
    start = date.today() + timedelta(days=7)
    body = {"origin": "Chennai, India", "start_date": str(start), "end_date": str(start + timedelta(days=2)), "budget": 30000}
    job_id = client.post("/trips/jobs", json=body, headers=alice_headers).json()["job_id"]
    assert client.get(f"/trips/jobs/{job_id}", headers=alice_headers).status_code == 200
    assert client.get(f"/trips/jobs/{job_id}", headers=bob_headers).status_code == 404


def test_production_refuses_a_weak_secret():
    from app.config import Settings
    from app.main import check_production_settings

    weak = Settings(app_env="production", secret_key="short")
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        check_production_settings(weak)
    strong = Settings(app_env="production", secret_key="x" * 40)
    check_production_settings(strong)  # no error
    check_production_settings(Settings(app_env="development", secret_key=""))  # fine locally
