import hashlib
import hmac
import json
import secrets
import time

from fastapi import HTTPException, Request, Response
from itsdangerous import BadSignature, URLSafeTimedSerializer
from pydantic import BaseModel, SecretStr, Field

from .storage import AUTH, Store

LIFETIME = 8 * 3600


class Login(BaseModel):
    pin: SecretStr = Field(min_length=1, max_length=128)


class Session(BaseModel):
    authenticated: bool


class Auth:
    def __init__(self, store: Store, pin: str, secret: str, secure: bool):
        if not pin.strip() or len(pin) > 128 or len(secret.strip()) < 32 or secret == pin:
            raise RuntimeError("Configure APP_PIN and a separate SESSION_SECRET of 32+ characters")
        self.store = store
        self.pin = hashlib.sha256(pin.encode()).digest()
        self.signer = URLSafeTimedSerializer(secret, salt="finequs-session")
        self.secure = secure

    def state(self):
        row = self.store.read(AUTH)
        if row:
            return row[0], json.loads(row[1])
        return -1, {"session": None, "failures": []}

    def login(self, data: Login, request: Request, response: Response) -> Session:
        address = request.client.host if request.client else "unknown"
        client = hashlib.sha256(address.encode()).hexdigest()
        for _ in range(8):
            version, state = self.state()
            now = time.time()
            failures = [item for item in state["failures"] if item[0] > now - 900]
            if len(failures) >= 30 or sum(key == client for _, key in failures) >= 5:
                raise HTTPException(429, "Too many attempts. Try again in 15 minutes.")
            valid = hmac.compare_digest(self.pin, hashlib.sha256(data.pin.get_secret_value().encode()).digest())
            if valid:
                state["session"] = secrets.token_hex(32)
                state["failures"] = [item for item in failures if item[1] != client]
            else:
                state["failures"] = failures + [[now, client]]
            if self.store.write(AUTH, version + 1, json.dumps(state)):
                break
        else:
            raise HTTPException(429, "Login busy. Retry shortly.")
        if not valid:
            raise HTTPException(401, "Invalid PIN")
        response.set_cookie("session", self.signer.dumps(state["session"]), max_age=LIFETIME,
                            httponly=True, secure=self.secure, samesite="lax")
        return Session(authenticated=True)

    def require(self, request: Request) -> Session:
        try:
            token = self.signer.loads(request.cookies.get("session", ""), max_age=LIFETIME)
        except BadSignature:
            raise HTTPException(401, "Login required") from None
        version, state = self.state()
        if token != state["session"]:
            raise HTTPException(401, "Session expired")
        request.state.auth = version, state
        return Session(authenticated=True)

    def logout(self, request: Request, response: Response) -> Session:
        version, state = request.state.auth
        state["session"] = None
        if not self.store.write(AUTH, version + 1, json.dumps(state)):
            raise HTTPException(409, "Session changed. Retry logout.")
        response.delete_cookie("session", secure=self.secure, httponly=True, samesite="lax")
        return Session(authenticated=False)
