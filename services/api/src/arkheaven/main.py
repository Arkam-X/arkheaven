import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from arkheaven.bots.routes import router as bots_router
from arkheaven.channels.public_routes import router as public_router
from arkheaven.core.db import engine
from arkheaven.core.errors import add_error_handlers
from arkheaven.credentials.routes import router as credentials_router
from arkheaven.identity.routes import router as identity_router
from arkheaven.knowledge.routes import router as knowledge_router
from arkheaven.models.routes import router as models_router
from arkheaven.runtime.routes import router as runtime_router

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    await engine.dispose()


app = FastAPI(title="Arkheaven", lifespan=lifespan)
add_error_handlers(app)
app.include_router(identity_router)
app.include_router(credentials_router)
app.include_router(models_router)
app.include_router(bots_router)
app.include_router(knowledge_router)
app.include_router(runtime_router)
app.include_router(public_router)


@app.middleware("http")
async def add_request_id(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    request.state.request_id = uuid4().hex
    response = await call_next(request)
    response.headers["X-Request-ID"] = request.state.request_id
    return response


@app.get("/healthz")
async def healthz() -> JSONResponse:
    try:
        async with engine.connect() as conn:
            bypasses_rls = await conn.scalar(
                text("select rolsuper or rolbypassrls from pg_roles where rolname = current_user")
            )
    except SQLAlchemyError as exc:
        log.warning("database check failed: %s", type(exc).__name__)
        return JSONResponse({"status": "error", "database": "down"}, status_code=503)
    if bypasses_rls:
        log.error("DATABASE_URL uses a role that ignores tenant isolation")
        return JSONResponse({"status": "error", "database": "unsafe role"}, status_code=503)
    return JSONResponse({"status": "ok", "database": "up"})
