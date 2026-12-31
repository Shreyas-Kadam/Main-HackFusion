"""HackFusion FastAPI application entry point.

Wires together:
- FastAPI app with CORS and the `/api/v1` router
- Socket.IO server for real-time events (authorised rooms)
- Startup: verify database connection, seed demo clock row
- Health check endpoint
"""

from __future__ import annotations

from contextlib import asynccontextmanager

import socketio
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.deps import get_settings
from app.api.v1.router import api_router
from app.database.session import get_db_session
from app.realtime.events import emit_event
from app.realtime.server import sio


@sio.event
async def connect(sid, environ, auth):
    """Authenticate Socket.IO connection."""
    from app.realtime.auth import authenticate_socket

    token = auth.get("token") if auth else None
    profile = await authenticate_socket(token)
    if profile is None:
        return False  # reject connection
    # Store profile in the session
    await sio.save_session(sid, profile)
    return True


@sio.event
async def disconnect(sid):
    """Handle Socket.IO disconnect."""


@sio.event
async def join_room(sid, data):
    """Join a Socket.IO room (authorised)."""
    from app.realtime.rooms import join_room as join_room_fn

    profile = await sio.get_session(sid)
    room = data.get("room") if isinstance(data, dict) else None
    if room and profile:
        allowed = await join_room_fn(sid, room, profile)
        if allowed:
            await sio.enter_room(sid, room)
        return {"ok": allowed, "room": room}
    return {"ok": False, "room": room}


@sio.event
async def leave_room(sid, data):
    """Leave a Socket.IO room."""
    room = data.get("room")
    if room:
        await sio.leave_room(sid, room)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown."""
    # Startup: ensure the demo clock singleton row exists.
    async for session in get_db_session():
        from sqlalchemy import select

        from app.models import AppClock

        result = await session.execute(select(AppClock).where(AppClock.id == 1))
        if result.scalar_one_or_none() is None:
            session.add(AppClock(id=1, offset_seconds=0, fixed_now=None))
            await session.commit()
        break

    from app.workers.scheduler import get_scheduler

    scheduler = get_scheduler()
    scheduler.start()

    yield

    await scheduler.stop()


def _parse_cors_origins(*raw_values: str) -> list[str]:
    """Split comma-separated CORS origin settings into a deduplicated list."""
    origins: list[str] = []
    seen: set[str] = set()
    for raw in raw_values:
        for item in (raw or "").split(","):
            origin = item.strip().rstrip("/")
            if origin and origin not in seen:
                seen.add(origin)
                origins.append(origin)
    return origins


def create_app() -> FastAPI:
    """Build and configure the FastAPI application."""
    settings = get_settings()

    app = FastAPI(
        title="HackFusion Backend",
        description="Agentic AI-Powered Grievance Redressal Ecosystem",
        version="0.1.0",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_parse_cors_origins(settings.frontend_origin, settings.cors_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ValueError -> 400 with clear detail (blocker #10)
    @app.exception_handler(ValueError)
    async def value_error_handler(request, exc: ValueError):
        from fastapi.responses import JSONResponse
        return JSONResponse(
            status_code=400,
            content={
                "success": False,
                "data": None,
                "error": {"code": "VALIDATION_ERROR", "message": str(exc)},
                "meta": {"request_id": "req_value_error", "timestamp": ""},
            },
        )

    # Health check (public, lightweight)
    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "hackfusion-backend"}

    # API routes
    app.include_router(api_router, prefix=settings.api_prefix)

    # Wrap with Socket.IO ASGI app
    socket_app = socketio.ASGIApp(sio, other_asgi_app=app)

    return socket_app


app = create_app()


async def emit_grievance_event(
    *,
    grievance_id: str,
    event_type: str,
    payload: dict,
    room: str | None = None,
) -> None:
    """Emit a Socket.IO event for a grievance state change.

    Emits to the grievance room and the citizen's room.
    """
    target_room = room or f"grievance:{grievance_id}"
    await emit_event(room=target_room, event_type=event_type, payload=payload)
