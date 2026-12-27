import asyncio
import logging
import os
import sqlite3
from contextlib import asynccontextmanager, closing, suppress

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

import access
import adherence
import caregiver_notify
import config
import db
from livekit_integration.service import livekit_service
from routes import adherence as adherence_routes
from routes import agent_tools as agent_tools_routes
from routes import auth as auth_routes
from routes import greetings as greetings_routes
from routes import links as links_routes
from routes import livekit as livekit_routes
from routes import mobile as mobile_routes
from routes import state as state_routes
from routes import user as user_routes
from routes.state import broadcast_adherence_state

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Load environment variables from .env file
load_dotenv()


async def _check_missed():
    while True:
        await asyncio.sleep(30)
        try:
            if not await asyncio.to_thread(access.owner_id):
                continue
            alerts = await asyncio.to_thread(adherence.sync_missed_alerts, defer=True)
            if alerts:
                await broadcast_adherence_state()
                await asyncio.gather(*(caregiver_notify.notify_committed(a) for a in alerts))
        except Exception as exc:
            logger.warning("missed_check_failed kind=%s", type(exc).__name__)


@asynccontextmanager
async def lifespan(app):
    await asyncio.to_thread(db.init_db)
    medication_scheduler.start()
    monitor = asyncio.create_task(_check_missed())
    try:
        yield
    finally:
        monitor.cancel()
        with suppress(asyncio.CancelledError):
            await monitor
        medication_scheduler.shutdown()


app = FastAPI(
    lifespan=lifespan,
    title="DoseLuma Backend",
    description="Medication adherence API with LiveKit voice agent",
    version="1.0.0",
)

# Add CORS middleware for mobile app - restrict to localhost in dev, specific domains in prod
allowed_origins = os.getenv("ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type", "Authorization", "X-User-Token", "Idempotency-Key"],
)

# Add security headers middleware
from starlette.middleware.base import BaseHTTPMiddleware


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response


app.add_middleware(SecurityHeadersMiddleware)

app.include_router(agent_tools_routes.router, dependencies=[Depends(access.operator)])
app.include_router(livekit_routes.router, dependencies=[Depends(access.owner)])
app.include_router(state_routes.router)
app.include_router(adherence_routes.router)
app.include_router(greetings_routes.router, dependencies=[Depends(access.owner)])
app.include_router(auth_routes.router)
app.include_router(links_routes.router)
app.include_router(mobile_routes.router)
app.include_router(user_routes.router)

###############################################################################
# Proactive scheduling engine
#
# Fires at each medication's scheduled time and dispatches the voice agent
# into the room automatically — the system-initiated call, independent of
# the patient opening the app. See scheduler.py.
###############################################################################

from scheduler import MedicationScheduler, recent_events  # noqa: E402

medication_scheduler = MedicationScheduler(
    dispatch=livekit_service.dispatch_agent,
    room_name=config.default_room(),
)


@app.exception_handler(RequestValidationError)
async def _invalid(request, exc):
    return JSONResponse({"detail": [{"loc": list(e["loc"]), "type": e["type"]} for e in exc.errors()]}, 422)


@app.exception_handler(sqlite3.OperationalError)
async def _storage_error(request, exc):
    logger.warning("storage_unavailable kind=%s", type(exc).__name__)
    return JSONResponse({"detail": "Storage unavailable"}, 503, headers={"Retry-After": "1"})


@app.get("/api/ready")
def readiness():
    with closing(db.get_connection()) as conn:
        conn.execute("SELECT key FROM request_receipts LIMIT 1")
    if not medication_scheduler.running:
        raise HTTPException(503, "Scheduler unavailable")
    return {"status": "ready", "database": "ok", "scheduler": "running"}


@app.get("/api/scheduler/events", dependencies=[Depends(access.owner)])
def get_scheduler_events(limit: int = Query(20, ge=1, le=200)):
    """Recent proactive-initiation events (scheduled vs actual time, drift)."""
    return {"events": recent_events(limit=limit)}


@app.get("/")
def read_root():
    return {
        "service": "DoseLuma Backend",
        "version": app.version,
        "docs": "/docs",
        "health": "/api/health",
    }


@app.get("/api/health")
async def health_check():
    """Health check endpoint for mobile/web/CI probes."""
    from health import build_health_payload

    return build_health_payload(livekit_url=livekit_service.livekit_url)


class MedicationEntry(BaseModel):
    id: str | None = Field(None, max_length=128)
    name: str = Field(min_length=1, max_length=200)
    time: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")


class RemindersBody(BaseModel):
    enabled: bool = True
    medications: list[MedicationEntry] = Field(
        max_length=500,
        default_factory=lambda: [
            MedicationEntry(name="Reminder 1", time="08:00"),
            MedicationEntry(name="Reminder 2", time="08:05"),
            MedicationEntry(name="Reminder 3", time="08:10"),
            MedicationEntry(name="Reminder 4", time="08:15"),
            MedicationEntry(name="Reminder 5", time="08:20"),
            MedicationEntry(name="Reminder 6", time="08:25"),
        ],
    )


@app.get("/api/reminders", dependencies=[Depends(access.owner)])
def get_reminders():
    """Medication reminder schedule for Expo local notifications."""
    from reminders import load_reminders

    return load_reminders()


@app.put("/api/reminders", dependencies=[Depends(access.owner)])
async def put_reminders(body: RemindersBody):
    from reminders import save_reminders

    try:
        doc = await asyncio.to_thread(save_reminders, body.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    medication_scheduler.rebuild_jobs()
    await broadcast_adherence_state()
    return doc


# Voice agent greetings, real-time state (/ws/state), and adherence +
# caregiver alerts + intent classification now live in routes/greetings.py,
# routes/state.py, and routes/adherence.py — see the app.include_router
# calls above. LiveKit token issuance/dispatch (/api/livekit/*) lives in
# routes/livekit.py.
