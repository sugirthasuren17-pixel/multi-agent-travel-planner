import time
from datetime import datetime, timezone

from app.schemas.trip import AgentLogEntry


def log_entry(agent: str, status: str, message: str, data_source: str = "", started: float | None = None) -> AgentLogEntry:
    duration = int((time.monotonic() - started) * 1000) if started else 0
    return AgentLogEntry(
        agent=agent,
        status=status,
        message=message,
        data_source=data_source,
        duration_ms=duration,
        timestamp=datetime.now(timezone.utc).isoformat(),
    )