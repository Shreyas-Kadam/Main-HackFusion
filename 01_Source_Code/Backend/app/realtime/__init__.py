"""Socket.IO server for real-time events (Akash).

Wraps the FastAPI app with python-socketio for authenticated,
room-based real-time updates.
"""

from __future__ import annotations

from app.realtime.auth import authenticate_socket
from app.realtime.events import emit_event
from app.realtime.rooms import join_room, leave_room

__all__ = ["authenticate_socket", "emit_event", "join_room", "leave_room"]
