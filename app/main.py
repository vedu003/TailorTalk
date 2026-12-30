"""Starts the app. Run with: python -m app"""

import logging
import sys
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.openapi.utils import get_openapi
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.core.auth import LoginLimiter
from app.core.config import Settings, SettingsError, load_settings
from app.database.db import SupabaseGateway
from app.helpers.errors import AppError, add_error_handlers, error_response, server_error
from app.helpers.garments import GarmentsError, garments
from app.routers import auth, customers, orders, photos, profile, voice
from app.routers import garments as garments_router
from app.voice.limit import VoiceLimiter

log = logging.getLogger("tailortalk")

APP_HEADER = "X-Requested-With"
APP_HEADER_VALUE = "TailorTalk"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
DOCS_PATHS = ("/docs", "/openapi.json")
STATIC = Path(__file__).parent.parent / "static"

CONTENT_SECURITY_POLICY = (
    "default-src 'self'; object-src 'none'; base-uri 'none'; "
    "form-action 'self'; frame-ancestors 'none'; "
    "img-src 'self' blob: {photos}"  # blob: a photo that is still on its way
)


def set_up_logging() -> None:
    if not log.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(handler)
        log.setLevel(logging.INFO)


def add_middleware(app: FastAPI, photos: str) -> None:
    """photos: the address that the photos come from."""
    policy = CONTENT_SECURITY_POLICY.format(photos=photos)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        request_id = uuid.uuid4().hex[:12]
        started = time.perf_counter()
        is_api = request.url.path.startswith("/api")

        if (is_api and request.method not in SAFE_METHODS
                and request.headers.get(APP_HEADER) != APP_HEADER_VALUE):
            # Another website cannot add this header, so it cannot act as a logged-in tailor.
            response = error_response(
                AppError(403, "missing_header", f"Send the header {APP_HEADER}: {APP_HEADER_VALUE}")
            )
        else:
            try:
                response = await call_next(request)
            except Exception as error:
                # Log where it broke, but not the error text: it could hold a customer's details.
                trace = error.__traceback__
                while trace and trace.tb_next:
                    trace = trace.tb_next
                place = f"{trace.tb_frame.f_code.co_filename}:{trace.tb_lineno}" if trace else "?"
                log.error("id=%s crashed type=%s at=%s", request_id, type(error).__name__, place)
                response = error_response(server_error())

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path not in DOCS_PATHS:  # the developer page needs outside scripts
            response.headers["Content-Security-Policy"] = policy
        # Records are never kept by the browser. Page files are, but it asks each time if they changed.
        response.headers["Cache-Control"] = "no-store" if is_api else "no-cache"

        # The route's pattern, not the real address: a search address holds a customer's name.
        route = getattr(request.scope.get("route"), "path", "-")
        log.info("id=%s %s %s %s %dms", request_id, request.method, route, response.status_code,
                 (time.perf_counter() - started) * 1000)
        return response


def describe_app_header(app: FastAPI) -> None:
    """Adds the required header to the developer page at /docs, already filled in."""
    def openapi():
        if not app.openapi_schema:
            schema = get_openapi(title=app.title, version=app.version, routes=app.routes)
            for path in schema["paths"].values():
                for method, operation in path.items():
                    if method.upper() not in SAFE_METHODS:
                        operation.setdefault("parameters", []).append({
                            "name": APP_HEADER, "in": "header", "required": True,
                            "example": APP_HEADER_VALUE,
                            "schema": {"type": "string", "default": APP_HEADER_VALUE},
                        })
            app.openapi_schema = schema
        return app.openapi_schema
    app.openapi = openapi


def create_app(
    settings: Settings | None = None, transport: httpx.BaseTransport | None = None
) -> FastAPI:
    """transport is only for tests: it answers in place of the real Supabase."""
    if settings is None:
        try:
            settings = load_settings()
        except SettingsError as error:
            sys.exit(str(error))
    try:
        garments()  # find a mistake in garments.json now, not while a tailor is working
    except GarmentsError as error:
        sys.exit(str(error))
    set_up_logging()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.voice.start()
        yield
        app.state.gateway.close()

    # The developer page is for this computer only, not for the real https site.
    local = not settings.cookie_secure
    app = FastAPI(
        title="TailorTalk", lifespan=lifespan, redoc_url=None,
        docs_url="/docs" if local else None, openapi_url="/openapi.json" if local else None,
    )
    app.state.settings = settings
    app.state.gateway = SupabaseGateway(settings, transport)
    app.state.login_limiter = LoginLimiter()
    app.state.voice = voice.make_pipeline(settings)
    app.state.voice_limiter = VoiceLimiter()

    add_error_handlers(app)
    address = httpx.URL(settings.supabase_url)
    add_middleware(app, photos=f"{address.scheme}://{address.netloc.decode()}")
    describe_app_header(app)
    app.include_router(auth.router)
    app.include_router(profile.router)
    app.include_router(garments_router.router)
    app.include_router(customers.router)
    app.include_router(orders.router)
    app.include_router(photos.router)
    app.include_router(voice.router)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/", include_in_schema=False)
    def page() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
