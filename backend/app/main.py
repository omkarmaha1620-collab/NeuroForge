from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from . import api, auth, db
from .config import ROOT, settings
from .integrations import github
from .services.runner import available
from .workflows.engine import initialize


@asynccontextmanager
async def lifespan(app):
    if not settings.external_worker:
        initialize()
    yield


app = FastAPI(
    title="NeuroForge",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
)
app.include_router(auth.router)
app.include_router(api.router)
app.include_router(github.router)


@app.middleware("http")
async def protect(request: Request, call_next):
    if (
        request.method not in ("GET", "HEAD", "OPTIONS")
        and request.headers.get("x-neuroforge") != "1"
    ):
        return JSONResponse({"detail": "Missing X-NeuroForge request header."}, 403)
    if int(request.headers.get("content-length") or "0") > 4_200_000:
        return JSONResponse({"detail": "Upload exceeds request limit."}, 413)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    if request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
def invalid(_, exc):
    return JSONResponse(
        {"detail": ", ".join(f"{e['loc'][-1]}: {e['msg']}" for e in exc.errors())}, 422
    )


@app.exception_handler(ValueError)
def bad_input(_, exc):
    return JSONResponse({"detail": str(exc)[:500]}, 422)


@app.exception_handler(httpx.HTTPError)
def upstream(_, exc):
    return JSONResponse({"detail": "Upstream service unavailable."}, 502)


@app.get("/api/health")
def health():
    with db.Session() as session:
        session.execute(text("select 1"))
    return {
        "status": "ok",
        "runner": ("external" if settings.external_worker else available()),
        "model_configured": settings.model_ready,
    }


dist = ROOT / "frontend/dist"
if dist.is_dir():
    app.mount("/assets", StaticFiles(directory=dist / "assets"))

    @app.get("/mark.svg", include_in_schema=False)
    def icon():
        return FileResponse(dist / "mark.svg")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(dist / "index.html")
