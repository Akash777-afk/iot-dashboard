from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from .config import settings
from .database import SessionLocal
from .models import Device
from .routers import analytics, auth, devices

app = FastAPI(
    title="IoT Dashboard API",
    version="0.1.0",
    description="Device records, status and history for the IoT Analytics dashboard.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)
# The startup dataset export is ~10 MB of CSV; gzip brings it to a fraction of that.
app.add_middleware(GZipMiddleware, minimum_size=1024)

app.include_router(auth.router)
app.include_router(devices.router)
app.include_router(analytics.router)


@app.get("/api/health", tags=["health"])
def health():
    """Reports whether the API can reach the database and how many devices it holds."""
    try:
        with SessionLocal() as db:
            count = db.scalar(select(func.count()).select_from(Device))
        return {"status": "ok", "database": "connected", "devices": count}
    except SQLAlchemyError as exc:
        return JSONResponse(
            status_code=503,
            content={"status": "error", "database": "unreachable", "detail": type(exc).__name__},
        )
