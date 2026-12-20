"""Montra backend application entry point."""

from fastapi import FastAPI

from app import metrics, thresholds
from app.guidance import router as guidance
from app.investigations import router as investigations
from app.learning import router as lessons
from app.metric_series import router as metric_series

APP_NAME = "Montra"
APP_VERSION = "0.1.0"

app = FastAPI(title=APP_NAME, version=APP_VERSION)
app.include_router(metrics.router)
app.include_router(metric_series.router)
app.include_router(thresholds.router)
app.include_router(investigations.router)
app.include_router(guidance.router)
app.include_router(lessons.router)


@app.get("/")
def read_root() -> dict[str, str]:
    """Return basic information about the running application."""
    return {
        "application": APP_NAME,
        "status": "running",
        "version": APP_VERSION,
    }


@app.get("/health")
def read_health() -> dict[str, str]:
    """Report that the API process is up and able to serve requests."""
    return {"status": "ok"}
