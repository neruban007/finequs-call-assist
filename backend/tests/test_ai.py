import json
import secrets
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from google.genai import errors

from backend import ai
from backend.api import create_app
from backend.domain import CallInput, record
from backend.storage import SQLite

URL = "/api/ai/analyze"
PATH = "/api/leads/L008"
NOTES = "Customer requested more information but has not decided."
DATA = {"outcome": "answered", "rough_notes": NOTES}
VALID = dict(summary="Requested more information", interest_level="warm",
             next_action="Provide information", follow_up_at=None)


@pytest.fixture
def browser(monkeypatch, tmp_path):
    pin = secrets.token_hex(8)
    origin = "http://127.0.0.1:8000"
    monkeypatch.setenv("APP_PIN", pin)
    monkeypatch.setenv("APP_ORIGIN", origin)
    monkeypatch.setenv("SESSION_SECRET", secrets.token_hex(32))
    monkeypatch.setenv("AI_MODE", "real")
    monkeypatch.setenv("GEMINI_API_KEY", secrets.token_hex(20))
    monkeypatch.setenv("GEMINI_MODEL", ai.DEFAULT_MODEL)
    db = SQLite(str(tmp_path / "test.db"))
    with TestClient(create_app(db), base_url=origin, headers={"Origin": origin}) as client:
        assert client.post(URL, json=DATA).status_code == 401
        assert client.post("/api/auth/login", json={"pin": pin}).status_code == 200
        yield client, db


@pytest.fixture(autouse=True)
def sdk():
    with patch("google.genai.models.Models.generate_content",
               return_value=SimpleNamespace(text=json.dumps(VALID))) as mocked:
        yield mocked


def test_structured_review(browser, sdk):
    client, db = browser
    before = db.leads()
    response = client.post(URL, json=DATA)
    assert response.json() == dict(VALID, mode="real")
    assert sdk.call_args.kwargs["config"].response_json_schema["type"] == "object"
    assert db.leads() == before and not db.history("L008")
    corrected = dict(DATA, id="review", expected_version=0, interest_level="high",
                     summary="Asked for details", next_action="Send details")
    assert client.post(PATH + "/calls", json=corrected).status_code == 201
    saved = client.get(PATH + "/history").json()["calls"][0]
    for field in ("rough_notes", "summary", "next_action", "interest_level"):
        assert saved[field] == corrected[field]


@pytest.mark.parametrize("failure,status", [
    (TimeoutError(), 503), (ConnectionError(), 503), (errors.APIError(429, {}), 429),
    (errors.APIError(404, {}), 503), ("bad json", 503),
    (json.dumps(dict(VALID, interest_level="certain")), 503),
    (json.dumps(dict(VALID, follow_up_at="2028-01-01T12:00")), 503),
])
def test_failure_preserves_manual_logging(browser, sdk, failure, status):
    client, _ = browser
    if isinstance(failure, str):
        sdk.return_value.text = failure
    else:
        sdk.side_effect = failure
    result = client.post(URL, json=DATA)
    assert result.status_code == status and NOTES not in result.text
    assert client.post(PATH + "/calls", json=dict(DATA, id="manual", expected_version=0)).status_code == 201
    assert client.get(PATH + "/history").json()["calls"][0]["rough_notes"] == NOTES


def test_missing_key(browser, monkeypatch, sdk):
    monkeypatch.delenv("GEMINI_API_KEY")
    assert browser[0].post(URL, json=DATA).status_code == 503
    sdk.assert_not_called()


@pytest.mark.parametrize("outcome,notes,level", [
    ("answered", "?", "unknown"),
    ("no_answer", "Call went unanswered.", "unknown"),
    ("answered", "Customer asked me to call later.", "unknown"),
    ("answered", "Call tomorrow.", "unknown"),
    ("answered", "Customer said do not call.", "cold"),
    ("not_interested", "Call tomorrow at 10 AM", "cold"),
    ("answered", NOTES, "warm"),
])
def test_mock(browser, monkeypatch, sdk, outcome, notes, level):
    monkeypatch.setenv("AI_MODE", "mock")
    result = browser[0].post(URL, json=dict(outcome=outcome, rough_notes=notes)).json()
    assert result["mode"] == "mock" and result["interest_level"] == level
    assert result["follow_up_at"] is None
    if level == "cold":
        assert result["next_action"] == "Do not contact"
    sdk.assert_not_called()


def test_time_and_redaction(browser, sdk):
    client, _ = browser
    sdk.return_value.text = json.dumps(dict(VALID, follow_up_at="2030-01-01T10:00:00+05:30"))
    result = client.post(URL, json=dict(DATA, rough_notes="Aarav Kale: call later +91 00000 00000"))
    assert result.json()["follow_up_at"] is None
    sent = sdk.call_args.kwargs["contents"]
    assert "Aarav" not in sent and "00000" not in sent
    now = datetime(2026, 12, 22, 23, 59, tzinfo=ai.IST)
    assert ai.supported_time("call tomorrow at 10 am", now) == datetime(2026, 12, 23, 4, 30, tzinfo=UTC)


def test_supported_timestamp_and_decline_override(browser, sdk):
    client, _ = browser
    sdk.return_value.text = json.dumps(dict(VALID, follow_up_at="2099-01-01T10:00:00+05:30"))
    result = client.post(URL, json=dict(DATA, rough_notes="Call on 2099-01-01 at 10 AM"))
    assert result.json()["follow_up_at"] == "2099-01-01T04:30:00Z"
    decline = client.post(URL, json=dict(DATA, rough_notes="Customer requested no more calls"))
    assert decline.json()["next_action"] == "Do not contact"
    assert decline.json()["interest_level"] == "cold"
    assert decline.json()["follow_up_at"] is None
    assert client.post(URL, json=dict(DATA, lead_id="L008")).status_code == 422


def test_ist_counts_only_persisted_calls(browser, monkeypatch):
    client, db = browser
    midnight = datetime(2030, 1, 1, tzinfo=ai.IST).astimezone(UTC)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return (midnight + timedelta(minutes=1)).astimezone(tz)

    monkeypatch.setattr("backend.api.datetime", Clock)
    lead = next(row for row in db.leads() if row.id == "L008")
    for seconds, expected in [(-1, 0), (0, 1)]:
        data = CallInput(**DATA, id=str(seconds), expected_version=lead.version)
        entry = record(lead, data, midnight + timedelta(seconds=seconds))
        lead = entry.lead
        assert db.write(lead.id, lead.version, lead.model_dump_json(), entry)
        assert client.get("/api/kpis").json()["calls_logged_today"] == expected
