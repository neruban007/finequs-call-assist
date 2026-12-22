import os
import sqlite3
from pathlib import Path
from datetime import UTC, datetime, timedelta, timezone
from typing import Literal
from urllib.parse import urlsplit

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .auth import Auth
from . import ai
from .domain import Call, CallInput, Lead, Ranked, Saved, rank, record
from .seed import seed
from .storage import AUTH, Dynamo, SQLite, Store

IST = timezone(timedelta(hours=5, minutes=30))


class Leads(BaseModel):
    leads: list[Ranked]


class History(BaseModel):
    calls: list[Call]


class KPIs(BaseModel):
    ai_mode: str
    total_leads: int
    overdue_callbacks: int
    callbacks_due_today: int
    calls_logged_today: int


def configured_store() -> Store:
    backend = os.getenv("STORAGE", "sqlite")
    if backend == "dynamodb":
        return Dynamo(os.environ["LEADS_TABLE"], os.environ["CALL_LOGS_TABLE"])
    if backend == "sqlite" and not os.getenv("AWS_LAMBDA_FUNCTION_NAME"):
        return SQLite(os.getenv("SQLITE_PATH", ".local/finequs.sqlite3"))
    raise RuntimeError("Invalid storage configuration")


def create_app(store: Store | None = None):
    on_lambda = bool(os.getenv("AWS_LAMBDA_FUNCTION_NAME"))
    origin = os.getenv("APP_ORIGIN", "") if on_lambda else os.environ["APP_ORIGIN"]
    url = urlsplit(origin)
    secure = on_lambda or url.scheme == "https"
    local = url.scheme == "http" and url.hostname in ("localhost", "127.0.0.1", "::1")
    if not on_lambda and (not url.hostname or url.username or origin != f"{url.scheme}://{url.netloc}"
                          or not (secure or local)):
        raise RuntimeError("Set APP_ORIGIN to the HTTPS origin or explicit local HTTP origin")
    store = store or configured_store()
    auth = Auth(store, os.environ["APP_PIN"], os.environ["SESSION_SECRET"], secure)
    if isinstance(store, SQLite):
        seed(store, datetime.now(UTC))
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)

    @app.middleware("http")
    async def check_origin(request: Request, call_next):
        # The Function URL is assigned after creation. Trust Lambda's event, never the Host header.
        expected = origin
        if on_lambda:
            domain = request.scope.get("aws.event", {}).get("requestContext", {}).get("domainName")
            expected = f"https://{domain}" if domain else ""
        if request.method not in ("GET", "HEAD") and (not expected or request.headers.get("origin") != expected):
            return JSONResponse({"detail": "Invalid or missing Origin"}, status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        fields = [".".join(map(str, error["loc"])) for error in exc.errors()]
        return JSONResponse({"detail": "Invalid request", "fields": fields}, status_code=422)

    async def unavailable(request, exc):
        return JSONResponse({"detail": "Storage unavailable"}, status_code=503)

    for error in (sqlite3.Error, ClientError, BotoCoreError):
        app.add_exception_handler(error, unavailable)

    app.post("/api/auth/login")(auth.login)
    router = APIRouter(prefix="/api", dependencies=[Depends(auth.require)])
    router.post("/auth/logout")(auth.logout)
    router.get("/auth/session")(auth.require)
    router.post("/ai/analyze")(ai.analyze)

    def find(lead_id: str):
        row = store.read(lead_id) if lead_id != AUTH else None
        if not row:
            raise HTTPException(404, "Lead not found")
        return Lead.model_validate_json(row[1])

    @router.get("/leads")
    @router.get("/queue")
    def listing(request: Request, q: str = "", status: str | None = None,
                view: Literal["actionable", "scheduled", "excluded", "all"] = "actionable") -> Leads:
        if request.url.path.endswith("/queue"):
            view = "actionable"
        rows = rank(store.leads(), datetime.now(UTC), include_all=True)
        result = []
        for row in rows:
            if status and row.status != status:
                continue
            if q.casefold() not in f"{row.name} {row.source}".casefold():
                continue
            category = "excluded" if row.excluded else "actionable" if row.actionable else "scheduled"
            if view in ("all", category):
                result.append(row)
        return Leads(leads=result)

    @router.get("/leads/{lead_id}")
    def detail(lead_id: str) -> Ranked:
        return rank([find(lead_id)], datetime.now(UTC), include_all=True)[0]

    @router.get("/leads/{lead_id}/history")
    @router.get("/leads/{lead_id}/calls")
    def history(lead_id: str) -> History:
        find(lead_id)
        calls = [entry.call for entry in store.history(lead_id)]
        return History(calls=sorted(calls, key=lambda call: (call.created_at, call.id), reverse=True))

    @router.post("/leads/{lead_id}/calls", status_code=201)
    def save(lead_id: str, data: CallInput, response: Response) -> Saved:
        lead = find(lead_id)

        def replay():
            for entry in store.history(lead_id):
                if entry.call.id == data.id:
                    if entry.request != data:
                        raise HTTPException(409, "Call ID already used")
                    response.status_code = 200
                    return Saved(call=entry.call, lead=entry.lead)

        previous = replay()
        if previous:
            return previous
        if lead.excluded:
            raise HTTPException(403, "Lead has opted out or declined")
        if lead.version != data.expected_version:
            raise HTTPException(409, "Reload the updated lead")
        now = datetime.now(UTC)
        if data.follow_up_at and data.follow_up_at <= now:
            raise HTTPException(422, "Follow-up must be in the future")
        entry = record(lead, data, now)
        if store.write(lead_id, entry.lead.version, entry.lead.model_dump_json(), entry):
            return Saved(call=entry.call, lead=entry.lead)
        previous = replay()
        if previous:
            return previous
        raise HTTPException(409, "Concurrent update. Reload the lead.")

    @router.get("/kpis")
    def kpis() -> KPIs:
        now = datetime.now(UTC)
        today = now.astimezone(IST).date()
        leads = store.leads()
        due = [lead.follow_up_at for lead in leads if lead.follow_up_at and not lead.excluded]
        return KPIs(ai_mode=ai.mode(), total_leads=len(leads), overdue_callbacks=sum(t < now for t in due),
                    callbacks_due_today=sum(t >= now and t.astimezone(IST).date() == today for t in due),
                    calls_logged_today=sum(entry.call.created_at.astimezone(IST).date() == today
                                           for lead in leads for entry in store.history(lead.id)))

    app.include_router(router)
    dist = Path(__file__).resolve().parent.parent / "frontend" / "dist"
    if (dist / "index.html").is_file():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}")
        def dashboard(path: str):
            if path == "api" or path.startswith("api/"):
                raise HTTPException(404, "Unknown API route")
            return FileResponse(dist / "index.html")

    return app
