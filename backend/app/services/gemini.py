
import hashlib
import json
import re
import threading
import time
from typing import TypeVar

from google import genai
from google.genai import types
from openai import OpenAI
from pydantic import BaseModel

from app.config import settings
from app.services import cache

T = TypeVar("T", bound=BaseModel)

_client: genai.Client | None = None
_freellm_client: OpenAI | None = None
_lock = threading.Lock()
_last_call = 0.0
_sleep = time.sleep
_thinking_disabled = False
CACHE_TTL = 24 * 3600
BACKOFF_SECONDS = (3.0, 10.0, 25.0)


class GeminiError(Exception):
    pass


def _get_client() -> genai.Client:
    global _client
    if _client is None:
        _client = genai.Client(
            api_key=settings.gemini_api_key,
            http_options=types.HttpOptions(timeout=30_000),
        )
    return _client


def _get_freellm_client() -> OpenAI:
    global _freellm_client
    if _freellm_client is None:
        _freellm_client = OpenAI(
            api_key=settings.freellmapi_key,
            base_url=settings.freellmapi_base_url,
            timeout=30.0,
            max_retries=0,
        )
    return _freellm_client


def _wait_turn() -> None:
    global _last_call
    # Reserve a request slot while holding the lock, but sleep outside it.
    # This keeps the configured start-time spacing without blocking other workers.
    with _lock:
        now = time.monotonic()
        scheduled = max(now, _last_call + settings.gemini_min_interval_seconds)
        _last_call = scheduled
        wait = scheduled - now
    if wait > 0:
        _sleep(wait)


def _retry_delay(exc: Exception) -> float | None:
    text = str(exc)
    for pattern in (
        r"retryDelay['\"]?\s*:\s*['\"]?(\d+(?:\.\d+)?)s",
        r"retry in (\d+(?:\.\d+)?)s",
    ):
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return min(float(match.group(1)) + 1, 60.0)
    return None


def _skip_model(exc: Exception) -> bool:
    text = str(exc)
    return (
        "NOT_FOUND" in text
        or "404" in text
        or "PerDay" in text
        or "per day" in text.lower()
    )


def _extract_json(text: str) -> str:
    cleaned = text.strip()
    fence = re.search(
        r"```(?:json)?\s*([\s\S]*?)```",
        cleaned,
        re.IGNORECASE,
    )
    if fence:
        cleaned = fence.group(1).strip()

    start = min(
        (cleaned.find(ch) for ch in ("{", "[") if ch in cleaned),
        default=-1,
    )
    if start > 0:
        cleaned = cleaned[start:]

    end = max(cleaned.rfind("}"), cleaned.rfind("]"))
    if end != -1:
        cleaned = cleaned[:end + 1]

    return cleaned


def _call_freellmapi(
    prompt: str,
    schema: type[T],
    system: str | None,
) -> T:
    schema_json = json.dumps(schema.model_json_schema(), indent=2)

    sys_msg = (
        (system.strip() + "\n\n") if system else ""
    ) + (
        "Respond ONLY with a valid JSON object that strictly matches "
        "this JSON Schema. Do not include markdown code fences, "
        "explanations, or extra text.\n\n"
        f"JSON Schema:\n{schema_json}"
    )

    response = _get_freellm_client().chat.completions.create(
        model=settings.freellmapi_model or "auto",
        messages=[
            {"role": "system", "content": sys_msg},
            {"role": "user", "content": prompt},
        ],
        temperature=0.4,
    )

    raw = response.choices[0].message.content or ""
    return schema.model_validate_json(_extract_json(raw))


def _call_gemini(
    model: str,
    prompt: str,
    schema: type[T],
    system: str | None,
) -> T:
    options: dict = {}

    if (
        settings.gemini_thinking_budget is not None
        and not _thinking_disabled
    ):
        options["thinking_config"] = types.ThinkingConfig(
            thinking_budget=settings.gemini_thinking_budget
        )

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

    return schema.model_validate_json(response.text)


# Common wrapper used by Gemini calls and tests.
def _call(
    model: str,
    prompt: str,
    schema: type[T],
    system: str | None,
) -> T:
    return _call_gemini(model, prompt, schema, system)


def generate_structured(
    prompt: str,
    schema: type[T],
    system: str | None = None,
    retries: int = 3,
) -> T:
    global _thinking_disabled

    use_freellmapi = (
        settings.llm_provider == "freellmapi"
        or (
            settings.llm_provider == "auto"
            and bool(settings.freellmapi_key)
        )
    )

    key = ""
    active_model = (
        settings.freellmapi_model or "auto"
        if use_freellmapi
        else settings.gemini_model
    )

    if settings.gemini_cache_enabled:
        key = hashlib.sha256(
            f"{active_model}|{schema.__name__}|{system}|{prompt}".encode()
        ).hexdigest()

        cached = cache.get("gemini", key)
        if cached is not cache.MISS:
            return schema.model_validate(cached)

    last_error: Exception | None = None

    # 1. Try FreeLLMAPI first when enabled.
    if use_freellmapi:
        if not settings.freellmapi_key:
            raise GeminiError("FREELLMAPI_KEY is not set")

        # In auto mode, fail over promptly instead of spending several retries
        # on a provider that may be unavailable. Explicit FreeLLMAPI mode keeps
        # one retry before falling back to Gemini when a Gemini key is present.
        provider_attempts = 1 if settings.llm_provider == "auto" else min(retries, 2)
        for attempt in range(1, provider_attempts + 1):
            cache.bump("gemini", "call")

            try:
                result = _call_freellmapi(prompt, schema, system)

                if settings.gemini_cache_enabled:
                    cache.put(
                        "gemini",
                        key,
                        result.model_dump(mode="json"),
                        CACHE_TTL,
                    )

                return result

            except Exception as exc:
                last_error = exc
                cache.bump("gemini", "error")

                if attempt < provider_attempts:
                    cache.bump("gemini", "retry")
                    _sleep(
                        BACKOFF_SECONDS[
                            min(attempt - 1, len(BACKOFF_SECONDS) - 1)
                        ]
                    )

        if not settings.gemini_api_key:
            raise GeminiError(f"FreeLLMAPI failed: {last_error}")

    # 2. Gemini primary or fallback.
    if not settings.gemini_api_key:
        raise GeminiError("GEMINI_API_KEY is not set")

    models = [
        model
        for model in (
            settings.gemini_model,
            settings.gemini_fallback_model,
        )
        if model
    ]

    for model in models:
        for attempt in range(1, retries + 1):
            _wait_turn()
            cache.bump("gemini", "call")

            try:
                result = _call(model, prompt, schema, system)

            except Exception as exc:
                last_error = exc
                cache.bump("gemini", "error")

                if _skip_model(exc):
                    break

                if (
                    "thinking" in str(exc).lower()
                    and not _thinking_disabled
                ):
                    _thinking_disabled = True
                    continue

                if attempt < retries:
                    cache.bump("gemini", "retry")
                    _sleep(
                        _retry_delay(exc)
                        or BACKOFF_SECONDS[
                            min(attempt - 1, len(BACKOFF_SECONDS) - 1)
                        ]
                    )

                continue

            if settings.gemini_cache_enabled:
                cache.put(
                    "gemini",
                    key,
                    result.model_dump(mode="json"),
                    CACHE_TTL,
                )

            return result

    raise GeminiError(
        f"Gemini failed on {', '.join(models)}: {last_error}"
    )
