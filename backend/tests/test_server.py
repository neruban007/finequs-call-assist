"""Exercise real localhost HTTP and process restarts with a temporary SQLite file."""
import os
import secrets
import socket
import subprocess
import sys
import time
from contextlib import contextmanager

import httpx


@contextmanager
def server(env, port):
    process = subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.main:app",
                                "--host", "127.0.0.1", "--port", str(port),
                                "--no-proxy-headers"], env=env)
    try:
        origin = env["APP_ORIGIN"]
        with httpx.Client(base_url=origin, headers={"Origin": origin}, trust_env=False) as client:
            for _ in range(100):
                assert process.poll() is None
                try:
                    assert client.get("/api/queue").status_code == 401
                    break
                except httpx.ConnectError:
                    time.sleep(0.1)
            else:
                raise AssertionError("Server did not start")
            assert client.post("/api/auth/login", json={"pin": env["APP_PIN"]}).status_code == 200
            assert client.get("/api/auth/session").status_code == 200
            yield client
            assert client.post("/api/auth/logout").status_code == 200
    finally:
        process.terminate()
        process.wait(timeout=10)


def test_local_restart(tmp_path):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = dict(os.environ, APP_PIN=str(secrets.randbelow(1000000)), SESSION_SECRET=secrets.token_hex(),
               STORAGE="sqlite", SQLITE_PATH=str(tmp_path / "restart.db"),
               APP_ORIGIN=f"http://127.0.0.1:{port}")
    with server(env, port) as client:
        assert len(client.get("/api/leads?view=all").json()["leads"]) == 32
        lead = client.get("/api/queue").json()["leads"][0]
        path = "/api/leads/" + lead["id"]
        payload = dict(id="restart", outcome="answered", expected_version=lead["version"],
                       rough_notes="Manual logging")
        saved = client.post(path + "/calls", json=payload)
        assert saved.status_code == 201
    with server(env, port) as client:
        assert client.get(path).json()["version"] == lead["version"] + 1
        assert client.get(path + "/history").json()["calls"][0] == saved.json()["call"]
