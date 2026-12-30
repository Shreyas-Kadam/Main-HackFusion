"""Socket.IO server for real-time events (Akash).

Wraps the FastAPI app with python-socketio for authenticated,
room-based real-time updates.
"""

from __future__ import annotations

from app.realtime.auth import authenticate_socket
from app.realtime.rooms import join_room, leave_room
from app.realtime.events import emit_event

__all__ = ["authenticate_socket", "join_room", "leave_room", "emit_event"]
