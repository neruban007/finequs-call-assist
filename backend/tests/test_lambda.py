"""Function URL v2 event integration without AWS credentials or network access."""
import asyncio
import json
import secrets

from mangum import Mangum

from backend.api import create_app
from backend.storage import SQLite


def test_function_url_authentication(tmp_path, monkeypatch):
    pin = secrets.token_hex(8)
    monkeypatch.setenv("APP_PIN", pin)
    monkeypatch.setenv("SESSION_SECRET", secrets.token_hex(32))
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "finequs-call-assist")
    monkeypatch.delenv("APP_ORIGIN", raising=False)
    app = create_app(SQLite(str(tmp_path / "lambda.db")))
    domain = "example.lambda-url.ap-south-1.on.aws"
    event = {
        "version": "2.0",
        "requestContext": {
            "domainName": domain,
            "http": {"method": "POST", "path": "/api/auth/login", "sourceIp": "192.0.2.1"},
        },
        "headers": {"host": "wrong.example", "origin": "https://wrong.example",
                    "content-type": "application/json"},
        "body": json.dumps({"pin": pin}),
    }
    with asyncio.Runner() as runner:
        runner.get_loop()
        handler = Mangum(app, lifespan="off")
        assert handler(event, {})["statusCode"] == 403
        event["headers"]["origin"] = "https://" + domain
        result = handler(event, {})
        assert result["statusCode"] == 200
        cookie = result["cookies"][0]
        assert all(flag in cookie for flag in ("Secure", "HttpOnly", "SameSite=lax"))
        event["requestContext"]["http"].update(method="GET", path="/api/queue")
        event.pop("body")
        assert handler(event, {})["statusCode"] == 401
        event["cookies"] = [cookie.split(";", 1)[0]]
        assert handler(event, {})["statusCode"] == 200
