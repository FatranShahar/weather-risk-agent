"""Wiring: mock/real switch, CORS, error handlers, routes (/api/chat, /api/health, /api/alerts, /api/admin/refresh),
and the in-process refresh scheduler (APScheduler)."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

import anthropic
from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import config, db
from app.chat.claude_client import ClaudeClient
from app.chat.client import ChatClient, UpstreamError
from app.chat.mock_client import MockClient
from app.chat.service import ChatService, InvalidChatRequest
from app.models import ChatRequest, ChatResponse, HealthResponse, Mode
from app.refresh import list_alerts, run_refresh

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("app")


def default_client() -> tuple[ChatClient, Mode]:
    """The only place that branches on mode."""
    if config.HAS_ANTHROPIC_KEY:
        client = ClaudeClient(anthropic.Anthropic(), config.DB_PATH, config.CLAUDE_MODEL, config.CLAUDE_MAX_TOKENS,
                              config.CLAUDE_MAX_TOOL_ROUNDS)
        return client, "real"
    return MockClient(config.DB_PATH), "mock"


MODE_LOG = {"real": f"REAL (Anthropic API, model={config.CLAUDE_MODEL})",
            "mock": "MOCK (no ANTHROPIC_API_KEY; deterministic rule-based client)"}


def refresh_job(db_path: Path) -> None:
    """Scheduled refresh; any failure is logged (run_refresh also records it in refresh_runs)."""
    conn = db.connect(db_path)
    try:
        result = run_refresh(conn)
        log.info("scheduled refresh: %s", {k: v for k, v in result.items() if k != "band_changes"})
    except Exception:
        log.exception("scheduled refresh failed")
    finally:
        conn.close()


def create_app(client: ChatClient | None = None, mode: Mode = "mock", db_path: Path = config.DB_PATH,
               scheduler: bool = False) -> FastAPI:
    if client is None:
        client, mode = default_client()
    service = ChatService(client)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        log.info("chat mode: %s; db=%s", MODE_LOG[mode], config.DB_PATH)
        sched = None
        if scheduler:  # first run at startup, then every REFRESH_INTERVAL_MINUTES
            sched = BackgroundScheduler()
            sched.add_job(refresh_job, "interval", args=[db_path], minutes=config.REFRESH_INTERVAL_MINUTES,
                          next_run_time=datetime.now(), id="refresh", max_instances=1, coalesce=True)
            sched.start()
            log.info("refresh scheduler: every %s min; webhook %s", config.REFRESH_INTERVAL_MINUTES,
                     "set" if config.ALERT_WEBHOOK_URL else "not set")
        yield
        if sched:
            sched.shutdown(wait=False)

    app = FastAPI(title="Weather Risk Intelligence Agent", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"], allow_methods=["*"], allow_headers=["*"])

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, e: RequestValidationError) -> JSONResponse:
        first = e.errors()[0]
        where = ".".join(str(p) for p in first["loc"] if p != "body")
        return JSONResponse(status_code=400, content={"detail": f"Invalid request: {where}: {first['msg']}"})

    @app.exception_handler(InvalidChatRequest)
    async def _invalid(_: Request, e: InvalidChatRequest) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(e)})

    @app.exception_handler(UpstreamError)
    async def _upstream(_: Request, e: UpstreamError) -> JSONResponse:
        log.error("upstream error: %s", e)
        return JSONResponse(status_code=502, content={"detail": str(e)})

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, e: Exception) -> JSONResponse:
        log.exception("unhandled error")
        return JSONResponse(status_code=500, content={"detail": "Internal server error."})

    @app.get("/api/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        """Which client is answering (shown in the UI header) and what data is loaded."""
        conn = db.connect(db_path)
        try:
            return HealthResponse(mode=mode, model=config.CLAUDE_MODEL if mode == "real" else None,
                                  nri_version=db.nri_release(conn), hubs=len(db.fetch_hubs(conn)))
        finally:
            conn.close()

    @app.post("/api/admin/refresh")
    def admin_refresh() -> JSONResponse:
        """Run one refresh now (NWS ingest, score snapshot, band-change alerts). Local demo: no auth."""
        conn = db.connect(db_path)
        try:
            result = run_refresh(conn)
        finally:
            conn.close()
        if result["status"] != "ok":
            return JSONResponse(status_code=502, content={"detail": result["detail"]})
        return JSONResponse(content=result)

    @app.get("/api/alerts")
    def alerts(limit: int = 50) -> dict[str, object]:
        """Band-change alerts, newest first."""
        conn = db.connect(db_path)
        try:
            return {"alerts": list_alerts(conn, limit)}
        finally:
            conn.close()

    @app.post("/api/chat", response_model=ChatResponse)
    def chat(request: ChatRequest) -> ChatResponse:
        return service.chat(request)

    return app


app = create_app(scheduler=True)
