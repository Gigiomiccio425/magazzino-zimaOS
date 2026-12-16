"""Entry point FastAPI: factory, lifespan, middleware, routing."""
import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse

import httpx
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

from .config import load_settings
from .core.csrf import CSRFError, verify_csrf
from .core.headers import SecurityHeadersMiddleware
from .database import make_engine
from .deps import flash, is_fetch
from .migrations.runner import run_migrations
from .routers import attachments, claude_admin, mcp, audit_log, audits, incidents, auth, backups, categories, components, components_bulk, dashboard, locations, machines, maintenance, printing, purchasing, qr, reports, operators, projects, pwa, search, services, settings, sign, tests_log, trash, webhooks
from .services import codes
from .services.signing import SignatureRequired
from .worker import Worker

log = logging.getLogger("magazzino")

ROUTERS = [auth, claude_admin, dashboard, attachments, components_bulk, components, categories, qr, printing, purchasing, reports, locations, machines, audit_log, sign, operators, trash, settings, backups, webhooks, tests_log, audits, projects, services, incidents, maintenance, search, pwa]


async def _csrf_error(request: Request, _exc: CSRFError):
    if is_fetch(request):
        return JSONResponse({"error": "csrf"}, status_code=403)
    return PlainTextResponse("Richiesta non valida (token CSRF). Ricarica la pagina e riprova.", status_code=403)


async def _signature_required(request: Request, exc: SignatureRequired):
    if is_fetch(request):
        return JSONResponse({"error": "signature_required", "critical": exc.critical}, status_code=428)
    flash(request, "Firma richiesta: abilita JavaScript e riprova.", "error")
    referer = urlparse(request.headers.get("referer", ""))
    local = referer.path.startswith("/") and not referer.path.startswith("//")
    back = referer.path if local and referer.netloc in ("", request.url.netloc) else "/"
    if referer.query:
        back += "?" + referer.query
    return RedirectResponse(url=back, status_code=303)


def create_app(data_dir: str | Path | None = None, *, start_worker: bool = True) -> FastAPI:
    settings = load_settings(data_dir)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        report = run_migrations(settings.db_path, settings.backups_dir)
        if report.from_version != report.to_version:
            log.info("Schema DB: v%s -> v%s (backup: %s)", report.from_version, report.to_version, report.backup_path)
        app.state.engine = make_engine(settings.db_path)
        with Session(app.state.engine) as db:  # codici ai componenti creati prima della 2.3
            filled = codes.backfill(db)
            db.commit()
            if filled:
                log.info("Codici assegnati a %s componenti esistenti", filled)
        app.state.http = httpx.AsyncClient(timeout=10)
        stop = asyncio.Event()
        task = asyncio.create_task(Worker(app).run(stop)) if start_worker else None
        try:
            yield
        finally:
            stop.set()
            if task:
                await task
            await app.state.http.aclose()
            app.state.engine.dispose()

    app = FastAPI(
        title="Magazzino Hardware",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
        exception_handlers={CSRFError: _csrf_error, SignatureRequired: _signature_required},
    )
    app.state.settings = settings
    app.state.start_worker = start_worker
    app.mount("/static", StaticFiles(directory="static"), name="static")
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.secret_key,
        max_age=60 * 60 * 24 * 30,
        same_site="lax",
    )
    app.add_middleware(SecurityHeadersMiddleware)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    for module in ROUTERS:
        app.include_router(module.router, dependencies=[Depends(verify_csrf)])
    app.include_router(mcp.router)  # connettore Claude: token Bearer / OAuth, niente CSRF di sessione
    return app
