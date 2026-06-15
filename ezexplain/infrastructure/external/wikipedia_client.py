"""
Wikipedia API client using ``httpx.AsyncClient``.

Provides:
- ``get_summary(topic)`` — fetch the first-section extract of an article.
- ``search(query, limit)`` — full-text search across Wikipedia.

Both methods return parsed dicts and raise ``WikipediaClientError`` on
failure.
"""

from __future__ import annotations

import structlog
import httpx

logger = structlog.get_logger()

WIKIPEDIA_API_URL = "https://en.wikipedia.org/w/api.php"
"""Base URL for the MediaWiki action API."""


class WikipediaClientError(Exception):
    """Raised when the Wikipedia API returns an error or is unreachable."""


class WikipediaClient:
    """Client for the public Wikipedia API.

    Uses a lazy-initialised ``httpx.AsyncClient`` that can be explicitly
    closed via ``.close()``.

    Args:
        timeout: Request timeout in seconds (default 10.0).
    """

    def __init__(self, timeout: float = 10.0) -> None:
        self._timeout = timeout
        self._client: httpx.AsyncClient | None = None

    # ------------------------------------------------------------------
    # HTTP client management
    # ------------------------------------------------------------------

    async def _get_client(self) -> httpx.AsyncClient:
        """Return (or create) the shared ``httpx.AsyncClient``."""
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self._timeout)
        return self._client

    async def close(self) -> None:
        """Close the underlying HTTP client and release resources."""
        if self._client is not None:
            await self._client.aclose()
            self._client = None
            logger.debug("wikipedia_client_closed")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def get_summary(self, topic: str) -> dict:
        """Fetch a short summary of the given topic from Wikipedia.

        Uses the ``action=query&prop=extracts`` API to retrieve the
        introductory section of the article.

        Args:
            topic: The article title to look up (case-sensitive, but
                Wikipedia normalises it).

        Returns:
            A dict with keys:
            - ``title``: Normalised article title.
            - ``summary``: First-paragraph extract (plain text).
            - ``url``: Full URL to the article.
            - ``page_id``: Wikipedia page ID (integer).

        Raises:
            WikipediaClientError: If the topic is not found or the API
                returns an error.
        """
        log = logger.bind(topic=topic)
        log.info("wikipedia_summary_requested")

        client = await self._get_client()

        params: dict = {
            "action": "query",
            "format": "json",
            "titles": topic,
            "prop": "extracts",
            "exintro": True,
            "explaintext": True,
            "redirects": 1,
        }

        try:
            response = await client.get(WIKIPEDIA_API_URL, params=params)
            response.raise_for_status()
            data = response.json()
        except httpx.HTTPStatusError as exc:
            log.error(
                "wikipedia_http_error",
                status_code=exc.response.status_code,
            )
            raise WikipediaClientError(
                f"Wikipedia API returned HTTP {exc.response.status_code} "
                f"for topic {topic!r}"
            ) from exc
        except httpx.RequestError as exc:
            log.error("wikipedia_request_error", error=str(exc))
            raise WikipediaClientError(
                f"Wikipedia request failed for topic {topic!r}: {exc}"
            ) from exc
        except ValueError as exc:
            log.error("wikipedia_json_decode_error", error=str(exc))
            raise WikipediaClientError(
                f"Invalid JSON response from Wikipedia for topic {topic!r}"
            ) from exc

        pages = data.get("query", {}).get("pages", {})
        if not pages:
            raise WikipediaClientError(
                f"No pages found on Wikipedia for topic: {topic}"
            )

        # The pages dict is keyed by page ID; "-1" means "missing"
        page_id_str, page = next(iter(pages.items()))
        if page_id_str == "-1" or not page.get("extract"):
            raise WikipediaClientError(
                f"Topic not found on Wikipedia: {topic}"
            )

        title = page.get("title", topic)
        summary = page.get("extract", "")
        url = f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}"

        log.info(
            "wikipedia_summary_found",
            title=title,
            summary_length=len(summary),
            page_id=page_id_str,
        )

        return {
            "title": title,
            "summary": summary,
            "url": url,
            "page_id": int(page_id_str),
        }

    async def search(self, query: str, limit: int = 5) -> list[dict]:
        """Search Wikipedia for articles matching *query*.

        Uses the ``action=query&list=search`` API.

        Args:
            query: The search string.
            limit: Maximum number of results (default 5, capped at 50).

        Returns:
            A list of dicts, each with keys:
            - ``title``: Article title.
            - ``page_id``: Page ID (integer).
            - ``snippet``: Short HTML snippet (may contain ``<span>`` tags).

        Raises:
            WikipediaClientError: If the API call fails.
        """
        log = logger.bind(query=query, limit=limit)
        log.info("wikipedia_search_requested")

        client = await self._get_client()

        params: dict = {
            "action": "query",
            "format": "json",
            "list": "search",
            "srsearch": query,
            "srlimit": min(limit, 50),
        }

        try:
            response = await client.get(WIKIPEDIA_API_URL, params=params)
            response.raise_for_status()
            data = response.json()
        except httpx.HTTPStatusError as exc:
            log.error(
                "wikipedia_search_http_error",
                status_code=exc.response.status_code,
            )
            raise WikipediaClientError(
                f"Wikipedia search API returned HTTP "
                f"{exc.response.status_code}"
            ) from exc
        except httpx.RequestError as exc:
            log.error("wikipedia_search_request_error", error=str(exc))
            raise WikipediaClientError(
                f"Wikipedia search request failed: {exc}"
            ) from exc
        except ValueError as exc:
            log.error("wikipedia_search_json_decode_error", error=str(exc))
            raise WikipediaClientError(
                "Invalid JSON response from Wikipedia search API"
            ) from exc

        results = []
        for item in data.get("query", {}).get("search", []):
            results.append({
                "title": item.get("title", ""),
                "page_id": item.get("pageid", 0),
                "snippet": item.get("snippet", ""),
            })

        log.info("wikipedia_search_results", count=len(results))
        return results
