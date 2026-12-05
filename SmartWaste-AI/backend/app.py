"""API SmartWaste AI — lancer avec : uvicorn backend.app:app --reload"""
import logging
from contextlib import asynccontextmanager

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pymongo.errors import PyMongoError

from . import config
from .nosql.connection import get_concern_info, get_db, init_db
from .routes import admin, alerts, annotations, auth, events, export, integration, stats
from .services import log_service, seed_service

logger = logging.getLogger("smartwaste.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    log_service.setup_logging()
    db = init_db()
    if config.SEED_DEMO_ON_START and db.frame_events.count_documents({}) == 0:
        logger.info("Chargement des donnees de demonstration : %s", seed_service.seed(db))
    yield


app = FastAPI(
    title="SmartWaste AI — API NoSQL & Integration",
    version="2.0.0",
    description=(
        "Backend FastAPI : MongoDB (smartwaste_db), "
        "gestion des alertes CDC, export CSV et contrat d'interface SQL."
    ),
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

for r in (
    auth.router,
    events.router,
    annotations.router,
    alerts.router,
    stats.router,
    export.router,
    integration.router,
    admin.router,
):
    app.include_router(r)


@app.get("/health", tags=["Sante"])
def health():
    try:
        get_db().command("ping")
        return {
            "status": "ok",
            "nosql": get_concern_info(),
            "sql": {"enabled": config.SQL_ENABLED, "status": "sql_disabled"},
        }
    except Exception as exc:
        return JSONResponse(status_code=503, content={"status": "degraded", "database": "down", "error": str(exc)})


@app.exception_handler(PyMongoError)
async def mongo_error_handler(request: Request, exc: PyMongoError):
    logger.exception("Erreur MongoDB sur %s", request.url.path)
    log_service.log(get_db(), "ERROR", "Erreur MongoDB", step="api", errors=[str(exc)[:300]], path=request.url.path)
    return JSONResponse(status_code=503, content={"detail": "Base de donnees indisponible ou requete rejetee"})


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception):
    logger.exception("Erreur non geree sur %s", request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Erreur interne du serveur"})


_WEB_DIR = Path(__file__).resolve().parents[1] / "web"
if _WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(_WEB_DIR)), name="web_static")

    @app.get("/", include_in_schema=False)
    def web_home():
        return FileResponse(str(_WEB_DIR / "index.html"))
