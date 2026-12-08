"""FastAPI entry point. Serves the JSON API under /api and the static demo frontend at /."""
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import catalogue, dashboard, forecasts, imports_reports, inventory, settings, transactions
from app.core import config
from app.db.database import init_db

log = logging.getLogger("uvicorn.error")
app = FastAPI(title=config.APP_NAME, version=config.APP_VERSION,
              description="Single-user local prototype (no authentication). All data is synthetic demo data.")
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])

for r in (catalogue, transactions, inventory, dashboard, forecasts, imports_reports, settings):
    app.include_router(r.router, prefix="/api")


@app.on_event("startup")
def _startup():
    init_db()


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "internal server error"})   # never leak stack traces


@app.get("/api/health")
def health():
    return {"status": "ok", "app": config.APP_NAME, "version": config.APP_VERSION, "mode": "single-user demo"}


if config.FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=config.FRONTEND_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(config.FRONTEND_DIR / "index.html")
