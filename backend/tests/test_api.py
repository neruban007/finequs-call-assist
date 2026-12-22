import os
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from moto import mock_aws

from backend.api import create_app
from backend.domain import rank
from backend.seed import seed
from backend.storage import Dynamo, SQLite

NOW = datetime(2026, 12, 22, 7, tzinfo=UTC)
ORIGIN = "http://127.0.0.1:8000"
LOGIN = "/api/auth/login"
PATH = "/api/leads/L008"
BODY = dict(id="request1", expected_version=0, outcome="answered", rough_notes="  rough notes  ")


@pytest.fixture(autouse=True)
def config(monkeypatch, tmp_path):
    monkeypatch.setenv("APP_PIN", str(secrets.randbelow(1000000)))
    monkeypatch.setenv("SESSION_SECRET", secrets.token_hex(32))
    monkeypatch.setenv("APP_ORIGIN", ORIGIN)
    monkeypatch.setenv("STORAGE", "sqlite")
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "test.db"))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)


def client(store=None):
    return TestClient(create_app(store), base_url=ORIGIN, headers={"Origin": ORIGIN})


def login(browser):
    response = browser.post(LOGIN, json={"pin": os.environ["APP_PIN"]})
    assert response.status_code == 200
    return response


@pytest.fixture(params=["sqlite", "dynamo"])
def store(request, monkeypatch):
    if request.param == "sqlite":
        yield SQLite(os.environ["SQLITE_PATH"])
        return
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    with mock_aws():
        db = Dynamo("leads", "call_logs")
        for name, keys in [("leads", ["lead_id"]), ("call_logs", ["lead_id", "call_id"])]:
            db.client.create_table(
                TableName=name, BillingMode="PAY_PER_REQUEST",
                KeySchema=[dict(AttributeName=k, KeyType=t) for k, t in zip(keys, ["HASH", "RANGE"])],
                AttributeDefinitions=[dict(AttributeName=k, AttributeType="S") for k in keys])
        yield db


def test_seed_and_rank(store):
    seed(store, NOW)
    leads = store.leads()
    assert len(leads) >= 30
    seed(store, NOW + timedelta(days=3))
    assert store.leads() == leads
    assert len(store.history("L001")) == 1
    queue = rank(leads, NOW)
    assert queue == rank(list(reversed(leads)), NOW)
    assert [row.id for row in queue[:6]] == ["L023", "L012", "L001", "L024", "L013", "L002"]
    assert all(row.ranking_reason and not row.excluded for row in queue)
    assert not {"L003", "L004", "L010", "L011"} & {row.id for row in queue}
    lead = queue[0].model_copy(update=dict(follow_up_at=None, last_contact_at=None, interest_level="high"))
    same = lead.model_copy(update={"id": "A"})
    recent = lead.model_copy(update=dict(id="B", last_contact_at=NOW))
    assert [row.id for row in rank([lead, same, recent], NOW)] == ["A", lead.id, "B"]
    assert rank([recent], NOW + timedelta(hours=4))[0].ranking_reason == "High interest"
    assert not rank([lead.model_copy(update={"opted_out": True}),
                     lead.model_copy(update={"status": "not_interested"})], NOW)


def test_manual_persistence_retry_and_rollback(store):
    seed(store, NOW)
    browser = client(store)
    login(browser)
    payload = dict(BODY, summary="Reviewed", interest_level="high", next_action="Discuss terms")
    result = browser.post(PATH + "/calls", json=payload)
    assert result.status_code == 201
    assert result.json()["lead"]["version"] == 1
    assert result.json()["call"]["rough_notes"] == BODY["rough_notes"]
    entry = store.history("L008")[0]
    assert not store.write("L008", 2, "invalid", entry)
    assert store.read("L008")[0] == 1
    restarted = client(None if isinstance(store, SQLite) else Dynamo("leads", "call_logs"))
    login(restarted)
    retry = restarted.post(PATH + "/calls", json=payload)
    assert retry.status_code == 200 and retry.json() == result.json()
    for change in [dict(id="stale"), dict(summary="different")]:
        assert restarted.post(PATH + "/calls", json=payload | change).status_code == 409
    assert restarted.get(PATH + "/history").json()["calls"] == [result.json()["call"]]
    assert restarted.get(PATH).json()["interest_level"] == "high"
    assert restarted.get("/api/kpis").json()["calls_logged_today"] >= 1


def test_auth_and_origin():
    browser = client()
    for path in ["/api/auth/session", "/api/leads", "/api/queue", PATH, PATH + "/history",
                 PATH + "/calls", "/api/kpis"]:
        assert browser.get(path).status_code == 401
    assert browser.post(PATH + "/calls", json=BODY).status_code == 401
    assert browser.post(LOGIN, headers={"Origin": "https://example.org"}).status_code == 403
    response = login(browser)
    assert "HttpOnly" in response.headers["set-cookie"] and "SameSite=lax" in response.headers["set-cookie"]
    cookie = browser.cookies["session"]
    assert browser.get("/api/auth/session").status_code == 200
    assert browser.post(PATH + "/calls", json=BODY, headers={"Origin": "null"}).status_code == 403
    assert browser.post("/api/auth/logout").status_code == 200
    for token in (cookie, "forged"):
        browser.cookies.set("session", token)
        assert browser.get(PATH).status_code == 401


def test_https_and_expiry(monkeypatch):
    monkeypatch.setenv("APP_ORIGIN", "https://example.org")
    browser = TestClient(create_app(), base_url="https://example.org",
                         headers={"Origin": "https://example.org"})
    assert "Secure" in login(browser).headers["set-cookie"]
    assert browser.get(PATH).status_code == 200
    monkeypatch.setattr("backend.auth.LIFETIME", -1)
    assert browser.get(PATH).status_code == 401


def test_persistent_limit(store):
    browser = client(store)
    for _ in range(5):
        assert browser.post(LOGIN, json={"pin": "wrong"}).status_code == 401
    assert client(store).post(LOGIN, json={"pin": os.environ["APP_PIN"]}).status_code == 429


@pytest.mark.parametrize("change", [
    {"outcome": "invalid"}, {"outcome": "callback"}, {"follow_up_at": "2027-01-01T12:00"},
    {"follow_up_at": "2001-01-01T00:00:00Z"}, {"rough_notes": "x"*4001},
    {"outcome": "not_interested", "follow_up_at": "2099-01-01T12:00:00Z"},
])
def test_validation(change):
    browser = client()
    login(browser)
    response = browser.post(PATH + "/calls", json=BODY | change)
    assert response.status_code == 422 and BODY["rough_notes"] not in response.text
    assert browser.get(PATH + "/history").json()["calls"] == []


def test_outcomes_and_exclusion():
    browser = client()
    login(browser)
    for version, outcome in enumerate(["no_answer", "callback", "not_interested"]):
        data = dict(BODY, id=str(version), expected_version=version, outcome=outcome)
        if outcome == "callback":
            data["follow_up_at"] = "2099-01-01T12:00:00+05:30"
        response = browser.post(PATH + "/calls", json=data)
        assert response.status_code == 201
        if outcome == "callback":
            assert response.json()["lead"]["follow_up_at"] == "2099-01-01T06:30:00Z"
    assert response.json()["lead"]["opted_out"]
    assert browser.post(PATH + "/calls", json=data).status_code == 200
    assert browser.post(PATH + "/calls", json=dict(BODY, expected_version=3)).status_code == 403
    assert [c["id"] for c in browser.get(PATH + "/history").json()["calls"]] == ["2", "1", "0"]
    assert all(row["id"] != "L008" for row in browser.get("/api/queue?view=all").json()["leads"])


def test_concurrent_writes():
    browser = client()
    login(browser)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda i: browser.post(PATH + "/calls", json=dict(BODY, id=i)), ["a", "b"]))
    assert sorted(r.status_code for r in results) == [201, 409]
    assert len(browser.get(PATH + "/history").json()["calls"]) == 1
