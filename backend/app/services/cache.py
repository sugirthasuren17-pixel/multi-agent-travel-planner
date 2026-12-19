"""A small persistent cache (SQLite) plus call counters. A cache failure must never break a trip plan."""
import json
import sqlite3
import time
from collections import defaultdict
from contextlib import closing
from typing import Any

from app.config import settings

MISS = object()  # returned when nothing usable is cached (None is a valid cached value)

_counters: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))


def bump(service: str, event: str) -> None:
    _counters[service][event] += 1


def usage_stats() -> dict[str, dict[str, int]]:
    return {service: dict(events) for service, events in _counters.items()}


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(settings.cache_path, timeout=10)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS cache ("
        "namespace TEXT, key TEXT, value TEXT, expires_at REAL, PRIMARY KEY (namespace, key))"
    )
    return conn


def get(namespace: str, key: str) -> Any:
    try:
        with closing(_connect()) as conn:
            row = conn.execute(
                "SELECT value, expires_at FROM cache WHERE namespace = ? AND key = ?", (namespace, key)
            ).fetchone()
    except sqlite3.Error:
        return MISS
    if row is None or row[1] < time.time():
        return MISS
    bump(namespace, "cache_hit")
    return json.loads(row[0])


def put(namespace: str, key: str, value: Any, ttl_seconds: float) -> None:
    try:
        with closing(_connect()) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO cache (namespace, key, value, expires_at) VALUES (?, ?, ?, ?)",
                (namespace, key, json.dumps(value), time.time() + ttl_seconds),
            )
            conn.commit()
    except (sqlite3.Error, TypeError):
        pass
