import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select
from app.auth import hash_password
from app.config import get_settings
from app import database
from app.database import Base
from app.ml.model import model_service
from app.models import User
from app.routers import admin, auth, predict, submissions
from app.storage import get_storage

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("chestlens")


def _seed_admin_if_configured() -> None:
    settings = get_settings()
    if not settings.seed_admin_email or not settings.seed_admin_password:
        return
    with database.SessionLocal() as db:
        email = settings.seed_admin_email.strip().lower()
        existing = db.scalar(select(User).where(User.email == email))
        if not existing:
            db.add(
                User(
                    email=email,
                    full_name="Lab Administrator",
                    hashed_password=hash_password(settings.seed_admin_password),
                    role="admin",
                )
            )
            db.commit()
            logger.info("Seeded initial administrator account from environment configuration.")


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=database.engine)
    try:
        get_storage().ensure_bucket()
    except Exception as exc:
        logger.warning("Storage bucket initialization deferred: %s", type(exc).__name__)
    model_service.load_from_settings()
    _seed_admin_if_configured()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        description="Educational chest X-ray research workspace. Not for medical diagnosis.",
        version="1.0.0",
        lifespan=lifespan,
    )

    origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.exception_handler(Exception)
    async def safe_exception_handler(_: Request, exc: Exception):
        logger.error("Unhandled error: %s", type(exc).__name__)
        return JSONResponse(status_code=500, content={"detail": "An unexpected server error occurred."})

    @app.get("/api/health", tags=["health"])
    def health():
        return {"status": "ok", "model_configured": model_service.configured}

    app.include_router(auth.router)
    app.include_router(submissions.router)
    app.include_router(predict.router)
    app.include_router(admin.router)
    return app


app = create_app()
