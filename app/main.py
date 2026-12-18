"""FastAPI application factory and router registration for APIGuard."""
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import logging
import time

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import inspect, text
from sqlalchemy.exc import OperationalError

import app.models  # noqa: F401 - register ORM models before create_all
from app.config import settings
from app.database import Base, engine
from app.routers import analytics, anomalies, api_keys, auth, ingest, logs, model, notifications, stats, test_cases
from app.services.model_registry import any_model_loaded, load_model

logger = logging.getLogger(__name__)


def run_schema_migrations() -> None:
    """Safely migrate existing tables to include multi-user user_id FKs without data loss."""
    if engine.dialect.name != "mysql":
        return

    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    with engine.begin() as conn:
        if "api_logs" in existing_tables:
            cols = {c["name"]: c for c in inspector.get_columns("api_logs")}
            if "user_id" not in cols:
                conn.execute(text("ALTER TABLE api_logs ADD COLUMN user_id BIGINT NULL AFTER id"))
            elif "CHAR" in str(cols["user_id"]["type"]).upper():
                conn.execute(
                    text("UPDATE api_logs SET user_id = NULL WHERE user_id IS NOT NULL AND user_id NOT REGEXP '^[0-9]+$'")
                )
                conn.execute(text("ALTER TABLE api_logs MODIFY COLUMN user_id BIGINT NULL"))
            idxs = {i["name"] for i in inspector.get_indexes("api_logs")}
            if "idx_api_logs_user_id" not in idxs:
                conn.execute(text("CREATE INDEX idx_api_logs_user_id ON api_logs (user_id)"))
            if "idx_api_logs_user_ts" not in idxs:
                conn.execute(text("CREATE INDEX idx_api_logs_user_ts ON api_logs (user_id, request_timestamp)"))
            if "idx_api_logs_user_endpoint" not in idxs:
                conn.execute(text("CREATE INDEX idx_api_logs_user_endpoint ON api_logs (user_id, endpoint, method)"))

        for tbl, idx_name in [
            ("endpoints", "idx_endpoints_user_id"),
            ("anomaly_scores", "idx_anomaly_scores_user_id"),
            ("generated_test_cases", "idx_test_cases_user_id"),
        ]:
            if tbl in existing_tables:
                cols = {c["name"] for c in inspector.get_columns(tbl)}
                if "user_id" not in cols:
                    conn.execute(text(f"ALTER TABLE {tbl} ADD COLUMN user_id BIGINT NULL AFTER id"))
                idxs = {i["name"] for i in inspector.get_indexes(tbl)}
                if idx_name not in idxs:
                    conn.execute(text(f"CREATE INDEX {idx_name} ON {tbl} (user_id)"))

        if "endpoints" in existing_tables:
            idxs = {i["name"] for i in inspector.get_indexes("endpoints")}
            if "uq_endpoint_method" in idxs:
                conn.execute(text("DROP INDEX uq_endpoint_method ON endpoints"))
            if "uq_user_endpoint_method" not in idxs:
                conn.execute(
                    text("CREATE UNIQUE INDEX uq_user_endpoint_method ON endpoints (user_id, path, method)")
                )


def init_db_with_retry(max_attempts: int = 10, delay_seconds: float = 2.0) -> None:
    """Safely initialize missing database tables and apply non-destructive migrations."""
    for attempt in range(1, max_attempts + 1):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            Base.metadata.create_all(bind=engine)
            run_schema_migrations()
            return
        except OperationalError as exc:
            logger.warning(
                "Database not ready on startup (attempt %d/%d): %s",
                attempt,
                max_attempts,
                exc,
            )
            if attempt < max_attempts:
                time.sleep(delay_seconds)
    logger.error("Database remained unavailable after %d attempts; starting in degraded mode.", max_attempts)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize database tables and load model artifacts on startup."""
    init_db_with_retry()
    load_model()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

_allowed_origins = [
    origin.strip()
    for origin in settings.CORS_ALLOWED_ORIGINS.split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_and_csrf_middleware(request: Request, call_next):
    """Enforce CSRF origin checks on cookie-authenticated mutations and add security headers."""
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        has_cookie = settings.COOKIE_NAME in request.cookies
        has_bearer_or_key = (
            "authorization" in request.headers or "x-api-key" in request.headers
        )
        origin = request.headers.get("origin")
        if has_cookie and not has_bearer_or_key and origin and origin not in _allowed_origins:
            return JSONResponse(
                status_code=403,
                content={"detail": "CSRF origin check failed."},
            )

    response: Response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Permissions-Policy",
        "camera=(), microphone=(), geolocation=()",
    )
    if request.url.path.startswith("/api/v1/auth") or request.url.path.startswith("/api/v1/api-keys"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response

@app.get("/health", tags=["root"])
async def health():
    """Health check endpoint."""
    db_status = "ok"
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"

    return {
        "status": "ok" if db_status == "ok" else "degraded",
        "model_loaded": any_model_loaded(),
        "db": db_status,
    }


# Register routers
app.include_router(auth.router, prefix="/api/v1")
app.include_router(api_keys.router, prefix="/api/v1")
app.include_router(ingest.router, prefix="/api/v1")
app.include_router(notifications.router, prefix="/api/v1")
app.include_router(analytics.router, prefix="/api/v1")
app.include_router(logs.router, prefix="/api/v1")
app.include_router(anomalies.router, prefix="/api/v1")
app.include_router(test_cases.router, prefix="/api/v1")
app.include_router(model.router, prefix="/api/v1")
app.include_router(stats.router, prefix="/api/v1")
