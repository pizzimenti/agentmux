from __future__ import annotations

import secrets
from pathlib import Path

SESSION_DIR_PREFIX = "/tmp/agentmux-"


def generate_session_id() -> str:
    """Generate a short, readable session ID like 'mux-a3f2'."""
    return f"mux-{secrets.token_hex(2)}"


def get_session_dir(session_id: str) -> Path:
    return Path(f"{SESSION_DIR_PREFIX}{session_id}")


def get_bus_dir(session_id: str) -> Path:
    return get_session_dir(session_id) / "messages"
