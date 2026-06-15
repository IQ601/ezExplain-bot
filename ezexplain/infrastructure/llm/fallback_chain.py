"""
Fallback chain that tries multiple Groq models until one succeeds.

Useful for resilience: if the primary model is rate-limited or down, the
chain falls through to progressively smaller / cheaper models.
"""

from __future__ import annotations

import structlog

from ezexplain.common.constants import FALLBACK_MODELS
from ezexplain.infrastructure.llm.groq_client import GroqClient, GroqClientError

logger = structlog.get_logger()


class AllModelsExhausted(Exception):
    """Raised when every model in the fallback chain has failed."""


class FallbackChain:
    """Try models in order; return the first successful response.

    Args:
        client: A ``GroqClient`` instance used for all model calls.
        models: Ordered list of model IDs to try.  Defaults to
            ``FALLBACK_MODELS`` from ``ezexplain.common.constants``.
    """

    def __init__(
        self,
        client: GroqClient,
        models: list[str] | None = None,
    ) -> None:
        self.client = client
        self.models = models or list(FALLBACK_MODELS)

    async def chat(
        self,
        messages: list[dict],
        temperature: float = 0.7,
        max_tokens: int = 2048,
    ) -> str:
        """Iterate through the model chain until one returns valid content.

        Args:
            messages: Chat message history.
            temperature: Sampling temperature.
            max_tokens: Maximum tokens in the response.

        Returns:
            The content text from the first successful model.

        Raises:
            AllModelsExhausted: If every model in the chain fails.
        """
        last_error: Exception | None = None

        for model in self.models:
            log = logger.bind(model=model)
            try:
                log.info("fallback_attempt")
                result = await self.client.chat(
                    messages=messages,
                    model=model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                content = result.choices[0].message.content
                if content and content.strip():
                    log.info("fallback_success")
                    return content
                else:
                    log.warning("fallback_empty_content")
                    last_error = ValueError(
                        f"Model {model} returned empty content"
                    )
                    continue

            except GroqClientError as exc:
                log.warning("fallback_model_failed", error=str(exc))
                last_error = exc
                continue
            except Exception as exc:
                log.warning("fallback_unexpected_error", error=str(exc))
                last_error = exc
                continue

        raise AllModelsExhausted(
            f"All {len(self.models)} models failed. "
            f"Last error: {last_error}"
        ) from last_error
