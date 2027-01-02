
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

# Gemini rate limiter
_lock = threading.Lock()
_last_call = 0.0

# FreeLLMAPI rate limiter
_freellm_lock = threading.Lock()
_freellm_last_call = 0.0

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

    # Gemini request spacing
    with _lock:
        now = time.monotonic()
        scheduled = max(
            now,
            _last_call + settings.gemini_min_interval_seconds,
        )
        _last_call = scheduled
        wait = scheduled - now

    if wait > 0:
        _sleep(wait)


def _wait_freellm_turn() -> None:
    global _freellm_last_call

    # FreeLLMAPI request spacing
    with _freellm_lock:
        now = time.monotonic()
        scheduled = max(
            now,
            _freellm_last_call
            + settings.freellmapi_min_interval_seconds,
        )
        _freellm_last_call = scheduled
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

    schema_json = json.dumps(
        schema.model_json_schema(),
        indent=2,
    )

    sys_msg = (
        (system.strip() + "\n\n") if system else ""
    ) + (
        "Respond ONLY with a valid JSON object that strictly matches "
        "this JSON Schema. Do not include markdown code fences, "
        "explanations, or extra text.\n\n"
        f"JSON Schema:\n{schema_json}"
    )

    # Wait before every FreeLLMAPI request.
    _wait_freellm_turn()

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

    auto_mode = settings.llm_provider == "auto"
    explicit_freellm = settings.llm_provider == "freellmapi"

    has_gemini = bool(settings.gemini_api_key)
    has_freellm = bool(settings.freellmapi_key)

    if explicit_freellm and not has_freellm:
        raise GeminiError("FREELLMAPI_KEY is not set")

    if not has_gemini and not has_freellm:
        if settings.llm_provider == "freellmapi":
            raise GeminiError("FREELLMAPI_KEY is not set")

        raise GeminiError("GEMINI_API_KEY is not set")

    # Provider selection
    primary = (
        "freellmapi"
        if explicit_freellm or (auto_mode and not has_gemini)
        else "gemini"
    )

    active_model = (
        settings.freellmapi_model or "auto"
        if primary == "freellmapi"
        else settings.gemini_model
    )

    # Cache lookup
    key = ""

    if settings.gemini_cache_enabled:
        key = hashlib.sha256(
            f"{settings.llm_provider}|{active_model}|"
            f"{schema.__name__}|{system}|{prompt}".encode()
        ).hexdigest()

        cached = cache.get("gemini", key)

        if cached is not cache.MISS:
            return schema.model_validate(cached)

    provider_errors: list[str] = []

    def save_result(result: T) -> T:
        if settings.gemini_cache_enabled:
            cache.put(
                "gemini",
                key,
                result.model_dump(mode="json"),
                CACHE_TTL,
            )

        return result

    def try_freellmapi() -> T | None:

        if not has_freellm:
            provider_errors.append(
                "FreeLLMAPI: FREELLMAPI_KEY is not set"
            )
            return None

        cache.bump("gemini", "call")

        try:
            return save_result(
                _call_freellmapi(prompt, schema, system)
            )

        except Exception as exc:
            cache.bump("gemini", "error")
            provider_errors.append(f"FreeLLMAPI: {exc}")
            return None

    # Explicit FreeLLMAPI mode
    if primary == "freellmapi":

        result = try_freellmapi()

        if result is not None:
            return result

        if not has_gemini:
            raise GeminiError("; ".join(provider_errors))

    # Gemini requests
    if has_gemini:

        models = [
            model
            for model in (
                settings.gemini_model,
                settings.gemini_fallback_model,
            )
            if model
        ]

        gemini_attempts = (
            1 if auto_mode else max(1, retries)
        )

        for model in models:

            for attempt in range(1, gemini_attempts + 1):

                _wait_turn()
                cache.bump("gemini", "call")

                try:
                    return save_result(
                        _call(model, prompt, schema, system)
                    )

                except Exception as exc:

                    cache.bump("gemini", "error")

                    provider_errors.append(
                        f"Gemini ({model}): {exc}"
                    )

                    if _skip_model(exc):
                        break

                    if (
                        "thinking" in str(exc).lower()
                        and not _thinking_disabled
                    ):
                        _thinking_disabled = True
                        continue

                    if attempt < gemini_attempts:

                        cache.bump("gemini", "retry")

                        _sleep(
                            _retry_delay(exc)
                            or BACKOFF_SECONDS[
                                min(
                                    attempt - 1,
                                    len(BACKOFF_SECONDS) - 1,
                                )
                            ]
                        )

    # Automatic fallback to FreeLLMAPI
    if (
        auto_mode
        and has_freellm
        and primary != "freellmapi"
    ):

        result = try_freellmapi()

        if result is not None:
            return result

    raise GeminiError(
        "; ".join(provider_errors)
        or "No AI provider is configured"
    )
