"""The one place that talks to an AI model."""

import logging
import os
import time

from google import genai
from google.genai import types

logger = logging.getLogger(__name__)

MODEL = "gemini-3.5-flash-lite"
RETRY_AFTER_SECONDS = 1
# When Gemini is busy it says to come back in 30 seconds, and the SDK would wait while someone watches. We retry instead.
NO_SDK_RETRY = types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1))


class CannotAsk(Exception):
    """The AI could not be asked. The message is safe to show to anyone."""


def ask_gemini(prompt: str, schema: dict, model: str = MODEL, thinking: str = "minimal", seconds: float = 30) -> str:
    """The model's reply, as JSON text in the shape of *schema*. When Gemini is busy, it is asked once more."""
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise CannotAsk("Questions need a Gemini key. Set GEMINI_API_KEY and start the service again.")
    for last_try in (False, True):
        try:
            # `with` holds the client; otherwise the SDK closes it before the request is sent.
            with genai.Client(api_key=key, http_options=NO_SDK_RETRY) as client:
                reply = client.interactions.create(
                    model=model,
                    input=prompt,
                    store=False,
                    timeout=seconds,
                    response_format={"type": "text", "mime_type": "application/json", "schema": schema},
                    generation_config={"thinking_level": thinking},
                )
            return reply.output_text or ""  # type: ignore[union-attr]  # not streamed
        except Exception as error:  # the SDK's error classes are private
            status = getattr(error, "status_code", None) or 0
            if status >= 500 and not last_try:
                time.sleep(RETRY_AFTER_SECONDS)
                continue
            logger.exception("Gemini did not answer")
            if status == 429 and "per day" in str(error):
                raise CannotAsk(
                    "The AI has reached its limit for today. Everything that does not need it still works."
                ) from None
            if status == 429:
                raise CannotAsk("The AI has reached its limit. Try again in a minute.") from None
            if status >= 500:
                raise CannotAsk("The AI is busy right now. Try again in a moment.") from None
            raise CannotAsk("The AI could not answer. Try again in a moment.") from None
    raise AssertionError("unreachable")


def unreadable(text: str) -> CannotAsk:
    logger.error("Gemini gave an answer that could not be read: %.200s", text)
    return CannotAsk("The AI gave an answer that could not be read. Try again.")
