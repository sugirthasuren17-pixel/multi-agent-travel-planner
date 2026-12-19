"""One place for every outgoing web request: timeouts, retries, backoff and Retry-After handling."""
import random
import time
from typing import Any

import httpx

from app.services import cache

RETRY_STATUS = {429, 500, 502, 503, 504}

_transport: httpx.BaseTransport | None = None  # tests replace this with a fake network
_sleep = time.sleep


class ServiceError(Exception):
    """An external service failed even after retries."""


def _retry_after(response: httpx.Response) -> float | None:
    value = response.headers.get("Retry-After")
    if value and value.isdigit():
        return min(float(value), 30.0)
    return None


def request_json(
    method: str,
    url: str,
    *,
    service: str,
    params: dict | None = None,
    data: dict | None = None,
    headers: dict | None = None,
    timeout: float = 20.0,
    retries: int = 3,
) -> Any:
    last_problem = "unknown problem"
    for attempt in range(1, retries + 1):
        cache.bump(service, "call")
        delay: float | None = None
        try:
            with httpx.Client(transport=_transport, timeout=timeout) as client:
                response = client.request(method, url, params=params, data=data, headers=headers)
        except httpx.TransportError as exc:
            last_problem = f"network error ({type(exc).__name__})"
        else:
            if response.status_code in RETRY_STATUS:
                last_problem = f"HTTP {response.status_code}"
                delay = _retry_after(response)
            elif response.status_code >= 400:
                cache.bump(service, "error")
                raise ServiceError(f"{service}: HTTP {response.status_code}")
            else:
                try:
                    return response.json()
                except ValueError:
                    cache.bump(service, "error")
                    raise ServiceError(f"{service}: the reply was not valid JSON")

        if attempt < retries:
            cache.bump(service, "retry")
            _sleep(delay if delay is not None else min(2**attempt + random.uniform(0, 0.5), 30.0))

    cache.bump(service, "error")
    raise ServiceError(f"{service} failed after {retries} attempts ({last_problem})")
