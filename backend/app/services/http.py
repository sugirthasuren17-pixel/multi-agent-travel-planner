"""One place for every outgoing web request: timeouts, retries, backoff and Retry-After handling."""
import random
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

from app.services import cache

RETRY_STATUS = {429, 500, 502, 503, 504}
MAX_AUTOMATIC_RATE_LIMIT_WAIT = 30.0

_transport: httpx.BaseTransport | None = None  # tests replace this with a fake network
_sleep = time.sleep


class ServiceError(Exception):
    """An external service failed even after retries."""


def _retry_after(response: httpx.Response) -> float | None:
    """Read Retry-After in either seconds or HTTP-date format."""
    value = response.headers.get("Retry-After")
    if not value:
        return None

    try:
        return max(0.0, float(value))
    except ValueError:
        pass

    try:
        retry_at = parsedate_to_datetime(value)
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=timezone.utc)
        return max(0.0, (retry_at - datetime.now(timezone.utc)).total_seconds())
    except (TypeError, ValueError, OverflowError):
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

                # A long Retry-After usually signals a quota window, not a brief
                # burst limit. Do not keep a trip request waiting or retry early.
                if response.status_code == 429 and delay is not None and delay > MAX_AUTOMATIC_RATE_LIMIT_WAIT:
                    cache.bump(service, "rate_limited")
                    cache.bump(service, "error")
                    raise ServiceError(
                        f"{service}: HTTP 429 rate limited; retry after approximately "
                        f"{int(delay)} seconds"
                    )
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
            if last_problem == "HTTP 429" and delay is None:
                # Use a gentler backoff for rate limits when the server omitted
                # Retry-After. Keep the retry count bounded by the caller.
                wait = min(5 * (2 ** (attempt - 1)) + random.uniform(0, 1), 30.0)
            else:
                wait = delay if delay is not None else min(2**attempt + random.uniform(0, 0.5), 30.0)
            _sleep(wait)

    cache.bump(service, "error")
    raise ServiceError(f"{service} failed after {retries} attempts ({last_problem})")
