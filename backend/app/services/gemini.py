import hashlib
import re
import threading
import time
from typing import TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel

from app.config import settings
from app.services import cache

T = TypeVar("T", bound=BaseModel)

_client: genai.Client | None = None
_lock = threading.Lock()
_last_call = 0.0
_sleep = time.sleep
_thinking_disabled = False  # set if the model rejects the thinking setting
CACHE_TTL = 24 * 3600
BACKOFF_SECONDS = (3.0, 10.0, 25.0)  # overloaded models (503) need more than a couple of seconds


class GeminiError(Exception):
    pass


def _get_client() -> genai.Client:
    global _client
    if _client is None:
        _client = genai.Client(api_key=settings.gemini_api_key)
    return _client


def _wait_turn() -> None:
    """Keeps calls spaced out, even when agents run in parallel threads."""
    global _last_call
    with _lock:
        wait = settings.gemini_min_interval_seconds - (time.monotonic() - _last_call)
        if wait > 0:
            _sleep(wait)
        _last_call = time.monotonic()


def _retry_delay(exc: Exception) -> float | None:
    """Gemini tells us how long to wait when we are rate limited."""
    text = str(exc)
    for pattern in (r"retryDelay['\"]?\s*:\s*['\"]?(\d+(?:\.\d+)?)s", r"retry in (\d+(?:\.\d+)?)s"):
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return min(float(match.group(1)) + 1, 60.0)
    return None


def _skip_model(exc: Exception) -> bool:
    """Retrying the same model is pointless if it does not exist or its daily quota is gone."""
    text = str(exc)
    return "NOT_FOUND" in text or "404" in text or "PerDay" in text or "per day" in text.lower()


def _call(model: str, prompt: str, schema: type[T], system: str | None) -> T:
    options: dict = {}
    if settings.gemini_thinking_budget is not None and not _thinking_disabled:
        options["thinking_config"] = types.ThinkingConfig(thinking_budget=settings.gemini_thinking_budget)
    response = _get_client().models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            response_schema=schema,
            temperature=0.4,
            **options,
        ),
    )
    if isinstance(response.parsed, schema):
        return response.parsed
    return schema.model_validate_json(response.text)  # validates malformed output


def generate_structured(prompt: str, schema: type[T], system: str | None = None, retries: int = 4) -> T:
    """Ask Gemini for JSON that must match a Pydantic model.
    Paced, retried with Gemini's own suggested delay, and falls back to a second model."""
    global _thinking_disabled
    if not settings.gemini_api_key:
        raise GeminiError("GEMINI_API_KEY is not set")

    key = ""
    if settings.gemini_cache_enabled:
        key = hashlib.sha256(f"{settings.gemini_model}|{schema.__name__}|{system}|{prompt}".encode()).hexdigest()
        cached = cache.get("gemini", key)
        if cached is not cache.MISS:
            return schema.model_validate(cached)

    models = [m for m in (settings.gemini_model, settings.gemini_fallback_model) if m]
    last_error: Exception | None = None

    for model in models:
        for attempt in range(1, retries + 1):
            _wait_turn()
            cache.bump("gemini", "call")
            try:
                result = _call(model, prompt, schema, system)
            except Exception as exc:  # network errors, rate limits, bad JSON
                last_error = exc
                cache.bump("gemini", "error")
                if _skip_model(exc):
                    break  # go straight to the next model
                if "thinking" in str(exc).lower() and not _thinking_disabled:
                    _thinking_disabled = True  # this model does not accept the setting, so stop sending it
                    continue
                if attempt < retries:
                    cache.bump("gemini", "retry")
                    _sleep(_retry_delay(exc) or BACKOFF_SECONDS[min(attempt - 1, len(BACKOFF_SECONDS) - 1)])
                continue
            if settings.gemini_cache_enabled:
                cache.put("gemini", key, result.model_dump(mode="json"), CACHE_TTL)
            return result

    raise GeminiError(f"Gemini failed on {', '.join(models)}: {last_error}")
