"""FastAPI application entry point for PharmaTrace AI Microservice."""

from __future__ import annotations

from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI

from app.api.v1.endpoints import router as v1_router
from app.core.config import settings
from app.models.loader import registry

logging.basicConfig(level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO))
logger = logging.getLogger(settings.SERVICE_NAME)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        registry.load()
        logger.info("Loaded model artifacts from %s (ready=%s)", registry.artifact_dir, registry.is_ready)
    except Exception as exc:
        logger.warning("Failed to load model artifacts on startup: %s", exc)
    yield


app = FastAPI(
    title="PharmaTrace AI — Anomaly Detection Microservice",
    version=settings.SERVICE_VERSION,
    description=(
        "Internal AI/ML microservice providing graph-enhanced supply-chain anomaly "
        "scoring and explainability for PharmaTrace AI investigators."
    ),
    lifespan=lifespan,
)

app.include_router(v1_router)
