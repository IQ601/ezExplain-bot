"""
Groq LLM client with retry logic, error handling, and structured logging.

Wraps ``groq.AsyncGroq`` and adds exponential back-off retry for transient
failures, comprehensive ``structlog`` logging, and a Whisper transcription
helper.
"""

from __future__ import annotations

import asyncio
import tempfile
import os

import structlog

import groq
from groq import AsyncGroq

from config import settings

logger = structlog.get_logger()


class GroqClientError(Exception):
    """Raised when the Groq API call ultimately fails after all retries."""


class GroqClient:
    """Asynchronous Groq API client with automatic retry and structured logging.

    Args:
        api_key: Groq API key.  Defaults to ``settings.groq_api_key``.
        default_model: Default model ID.  Defaults to ``settings.groq_model``.
        max_retries: Maximum number of retries on transient failures.
        base_delay: Base delay in seconds for exponential back-off.
    """

    def __init__(
        self,
        api_key: str | None = None,
        default_model: str | None = None,
        max_retries: int = 3,
        base_delay: float = 1.0,
    ) -> None:
        self.client = AsyncGroq(api_key=api_key or settings.groq_api_key)
        self.default_model = default_model or settings.groq_model
        self.max_retries = max_retries
        self.base_delay = base_delay

    # ------------------------------------------------------------------
    # Chat completions
    # ------------------------------------------------------------------

    async def chat(
        self,
        messages: list[dict],
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 2048,
        response_format: dict | None = None,
    ) -> groq.types.chat.ChatCompletion:
        """Send a chat completion request with automatic retry.

        Args:
            messages: List of ``{"role": ..., "content": ...}`` dicts.
            model: Groq model ID (defaults to ``self.default_model``).
            temperature: Sampling temperature (0.0 – 2.0).
            max_tokens: Maximum tokens in the response.
            response_format: Optional format override, e.g.
                ``{"type": "json_object"}``.

        Returns:
            A ``ChatCompletion`` object from the Groq SDK.

        Raises:
            GroqClientError: If all retries are exhausted.
        """
        model_name = model or self.default_model
        log = logger.bind(
            model=model_name,
            temperature=temperature,
            max_tokens=max_tokens,
        )

        kwargs: dict = {
            "model": model_name,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if response_format:
            kwargs["response_format"] = response_format

        last_exception: Exception | None = None

        for attempt in range(1, self.max_retries + 1):
            try:
                log.info("llm_chat_attempt", attempt=attempt)
                response = await self.client.chat.completions.create(**kwargs)
                usage = getattr(response, "usage", None)
                log.info(
                    "llm_chat_success",
                    attempt=attempt,
                    tokens_used=usage.total_tokens if usage else None,
                    model=response.model,
                )
                return response

            except groq.RateLimitError as exc:
                last_exception = exc
                retry_after = getattr(exc, "retry_after", None) or (
                    self.base_delay * (2 ** (attempt - 1))
                )
                log.warning(
                    "llm_rate_limited",
                    attempt=attempt,
                    retry_after=retry_after,
                )
                if attempt < self.max_retries:
                    await asyncio.sleep(retry_after)

            except groq.APIStatusError as exc:
                last_exception = exc
                log.error(
                    "llm_api_error",
                    attempt=attempt,
                    status_code=exc.status_code,
                    response=exc.response.text[:500] if exc.response else None,
                )
                # Non-retryable client errors (4xx) except 429 (rate limit)
                if 400 <= exc.status_code < 500 and exc.status_code != 429:
                    raise GroqClientError(
                        f"Non-retryable API error ({exc.status_code}): {exc}"
                    ) from exc
                if attempt < self.max_retries:
                    await asyncio.sleep(self.base_delay * (2 ** (attempt - 1)))

            except (groq.APIConnectionError, groq.APITimeoutError) as exc:
                last_exception = exc
                log.warning(
                    "llm_connection_error",
                    attempt=attempt,
                    error=str(exc),
                )
                if attempt < self.max_retries:
                    await asyncio.sleep(self.base_delay * (2 ** (attempt - 1)))

            except Exception as exc:
                last_exception = exc
                log.exception(
                    "llm_unexpected_error",
                    attempt=attempt,
                    error=str(exc),
                )
                if attempt < self.max_retries:
                    await asyncio.sleep(self.base_delay * (2 ** (attempt - 1)))

        raise GroqClientError(
            f"Groq API call failed after {self.max_retries} retries. "
            f"Last error: {last_exception}"
        ) from last_exception

    # ------------------------------------------------------------------
    # Audio transcription
    # ------------------------------------------------------------------

    async def transcribe(
        self,
        audio_data: bytes,
        filename: str = "audio.webm",
    ) -> str:
        """Transcribe audio data using Groq's Whisper endpoint.

        Args:
            audio_data: Raw audio bytes (WebM / OGG / WAV / MP3).
            filename: Filename hint for the API (determines codec).

        Returns:
            The transcribed text.

        Raises:
            GroqClientError: If transcription fails after retries.
        """
        log = logger.bind(filename=filename, size_bytes=len(audio_data))

        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=f"_{filename}")
        try:
            tmp.write(audio_data)
            tmp.close()

            last_exception: Exception | None = None
            for attempt in range(1, self.max_retries + 1):
                try:
                    log.info("transcribe_attempt", attempt=attempt)
                    with open(tmp.name, "rb") as f:
                        transcription = (
                            await self.client.audio.transcriptions.create(
                                file=(filename, f),
                                model="whisper-large-v3-turbo",
                            )
                        )
                    text = transcription.text
                    log.info(
                        "transcribe_success",
                        attempt=attempt,
                        text_length=len(text),
                    )
                    return text

                except groq.RateLimitError as exc:
                    last_exception = exc
                    retry_after = getattr(exc, "retry_after", None) or (
                        self.base_delay * (2 ** (attempt - 1))
                    )
                    log.warning(
                        "transcribe_rate_limited",
                        attempt=attempt,
                        retry_after=retry_after,
                    )
                    if attempt < self.max_retries:
                        await asyncio.sleep(retry_after)

                except (
                    groq.APIStatusError,
                    groq.APIConnectionError,
                    groq.APITimeoutError,
                ) as exc:
                    last_exception = exc
                    log.warning(
                        "transcribe_api_error",
                        attempt=attempt,
                        error=str(exc),
                    )
                    if attempt < self.max_retries:
                        await asyncio.sleep(
                            self.base_delay * (2 ** (attempt - 1))
                        )

                except Exception as exc:
                    last_exception = exc
                    log.exception(
                        "transcribe_unexpected_error",
                        attempt=attempt,
                        error=str(exc),
                    )
                    if attempt < self.max_retries:
                        await asyncio.sleep(
                            self.base_delay * (2 ** (attempt - 1))
                        )

            raise GroqClientError(
                f"Transcription failed after {self.max_retries} retries. "
                f"Last error: {last_exception}"
            ) from last_exception

        finally:
            try:
                os.unlink(tmp.name)
            except OSError:
                pass
