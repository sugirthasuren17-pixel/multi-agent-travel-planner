import time
from typing import TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel

from app.config import settings

T = TypeVar("T", bound=BaseModel)
_client: genai.Client | None = None


class GeminiError(Exception):
    pass


def _get_client() -> genai.Client:
    global _client
    if _client is None:
        if not settings.gemini_api_key:
            raise GeminiError("GEMINI_API_KEY is not set")
        _client = genai.Client(api_key=settings.gemini_api_key)
    return _client


def generate_structured(prompt: str, schema: type[T], system: str | None = None, retries: int = 3) -> T:
    """Ask Gemini for JSON that must match a Pydantic model. Retries on failure."""
    client = _get_client()
    last_error: Exception | None = None

    for attempt in range(1, retries + 1):
        try:
            response = client.models.generate_content(
                model=settings.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    response_mime_type="application/json",
                    response_schema=schema,
                    temperature=0.4,
                ),
            )
            if isinstance(response.parsed, schema):
                return response.parsed
            return schema.model_validate_json(response.text)  # validates malformed output
        except Exception as exc:  # network errors, rate limits, bad JSON
            last_error = exc
            if attempt < retries:
                time.sleep(2**attempt)  # wait 2s, then 4s

    raise GeminiError(f"Gemini failed after {retries} attempts: {last_error}")