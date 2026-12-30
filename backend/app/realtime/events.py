"""Socket.IO event emission: publish to authorised rooms."""

from __future__ import annotations

from datetime import UTC

from app.realtime.server import sio


async def emit_event(
    *,
    room: str,
    event_type: str,
    payload: dict,
) -> None:
    """Emit an event to a Socket.IO room."""
    import uuid
    from datetime import datetime

    event = {
        "event_id": str(uuid.uuid4()),
        "event_type": event_type,
        "version": 1,
        "timestamp": datetime.now(UTC).isoformat(),
        "payload": payload,
    }
    await sio.emit(event_type, event, room=room)
