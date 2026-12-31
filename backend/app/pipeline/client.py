"""Reusable HTTP client for official openFDA Device Recall & Adverse Event APIs.

Features:
- Configurable base URL, timeout, retries, and optional API key.
- Exponential backoff with jitter for HTTP 429 (honors `Retry-After`) and 5xx.
- Safe handling of HTTP 404 (openFDA returns 404 for empty search results).
- No infinite retries on permanent 4xx errors.
- Redacts API keys from all log messages and raised exceptions.
"""

from __future__ import annotations

import logging
import random
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx

logger = logging.getLogger("devicewatch.pipeline.client")

RECALL_ENDPOINT = "/device/recall.json"
EVENT_ENDPOINT = "/device/event.json"
MAX_LIMIT = 1000


class OpenFDAError(RuntimeError):
    """Base exception for openFDA API client errors."""


class OpenFDARateLimitError(OpenFDAError):
    """Raised when HTTP 429 persists past max_retries."""


class OpenFDAClientError(OpenFDAError):
    """Raised on non-retryable 4xx client errors (excluding 404 empty result)."""


@dataclass(frozen=True)
class OpenFDAPage:
    """Parsed single-page response from openFDA."""

    results: list[dict[str, Any]]
    total: int
    skip: int
    limit: int
    last_updated: str | None = None


def _redact_api_key(text: str, api_key: str | None) -> str:
    if api_key and api_key in text:
        return text.replace(api_key, "***REDACTED***")
    return text


def _parse_retry_after(header_value: str | None) -> float | None:
    if not header_value:
        return None
    try:
        delay = float(header_value.strip())
        return max(0.0, min(delay, 120.0))
    except ValueError:
        return None


class OpenFDAClient:
    """Thin HTTP client for openFDA device APIs with retry and secret redaction."""

    def __init__(
        self,
        base_url: str = "https://api.fda.gov",
        api_key: str | None = None,
        timeout: float = 30.0,
        max_retries: int = 5,
        http_client: httpx.Client | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key.strip() if api_key else None
        self.timeout = timeout
        self.max_retries = max(0, max_retries)
        self._owns_client = http_client is None
        self._client = http_client or httpx.Client(timeout=timeout)
        self._sleep = sleep_fn

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> OpenFDAClient:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def _backoff_seconds(self, attempt: int, retry_after: str | None = None) -> float:
        parsed = _parse_retry_after(retry_after)
        if parsed is not None:
            return parsed
        base = min(60.0, float(2**attempt))
        return base + random.uniform(0.0, 0.5)

    def fetch_page(
        self,
        source_api: str,
        search: str,
        limit: int = 100,
        skip: int = 0,
    ) -> OpenFDAPage:
        """Fetch one page from `device/recall.json` or `device/event.json`."""
        if source_api == "recall":
            endpoint = RECALL_ENDPOINT
        elif source_api == "event":
            endpoint = EVENT_ENDPOINT
        else:
            raise ValueError(f"Unsupported source_api: {source_api!r}")

        bounded_limit = max(1, min(limit, MAX_LIMIT))
        bounded_skip = max(0, skip)

        # Build query string without URL-encoding openFDA's `+AND+` / `[...]` syntax
        url = f"{self.base_url}{endpoint}?search={search}&limit={bounded_limit}&skip={bounded_skip}"
        if self._api_key:
            url = f"{url}&api_key={self._api_key}"

        safe_url = _redact_api_key(url, self._api_key)
        last_error: str | None = None

        for attempt in range(self.max_retries + 1):
            try:
                response = self._client.get(url, timeout=self.timeout)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = _redact_api_key(f"{type(exc).__name__}: {exc}", self._api_key)
                if attempt >= self.max_retries:
                    logger.error(
                        "openFDA transport failure after %d retries: %s", attempt, last_error
                    )
                    raise OpenFDAError(
                        f"openFDA request failed for {safe_url}: {last_error}"
                    ) from exc
                wait = self._backoff_seconds(attempt)
                logger.warning(
                    "openFDA transient error (%s), retrying in %.2fs (attempt %d/%d)",
                    last_error,
                    wait,
                    attempt + 1,
                    self.max_retries,
                )
                self._sleep(wait)
                continue

            status = response.status_code

            # openFDA returns 404 NOT_FOUND when a valid search matches zero records
            if status == 404:
                return OpenFDAPage(results=[], total=0, skip=bounded_skip, limit=bounded_limit)

            # Rate limit (HTTP 429)
            if status == 429:
                if attempt >= self.max_retries:
                    raise OpenFDARateLimitError(
                        "openFDA rate limit (429) persisted after "
                        f"{self.max_retries} retries: {safe_url}"
                    )
                wait = self._backoff_seconds(attempt, response.headers.get("Retry-After"))
                logger.warning(
                    "openFDA rate limited (429), sleeping %.2fs (attempt %d/%d)",
                    wait,
                    attempt + 1,
                    self.max_retries,
                )
                self._sleep(wait)
                continue

            # Transient server errors (HTTP 5xx)
            if 500 <= status <= 599:
                if attempt >= self.max_retries:
                    raise OpenFDAError(
                        f"openFDA server error ({status}) persisted after "
                        f"{self.max_retries} retries: {safe_url}"
                    )
                wait = self._backoff_seconds(attempt, response.headers.get("Retry-After"))
                logger.warning(
                    "openFDA HTTP %d, retrying in %.2fs (attempt %d/%d)",
                    status,
                    wait,
                    attempt + 1,
                    self.max_retries,
                )
                self._sleep(wait)
                continue

            # Non-retryable 4xx client errors
            if 400 <= status <= 499:
                snippet = _redact_api_key(response.text[:300], self._api_key)
                raise OpenFDAClientError(
                    f"openFDA client error (HTTP {status}) for {safe_url}: {snippet}"
                )

            if status != 200:
                raise OpenFDAError(f"Unexpected openFDA HTTP {status} for {safe_url}")

            try:
                payload: Any = response.json()
            except ValueError as exc:
                raise OpenFDAError(f"Malformed JSON from openFDA for {safe_url}") from exc

            if not isinstance(payload, dict):
                raise OpenFDAError(f"Unexpected JSON root type from openFDA for {safe_url}")

            results = payload.get("results")
            if results is None:
                results = []
            if not isinstance(results, list):
                raise OpenFDAError(f"openFDA `results` field is not a list for {safe_url}")

            meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
            meta_results = meta.get("results") if isinstance(meta.get("results"), dict) else {}
            total_raw = meta_results.get("total", len(results))
            try:
                total = int(total_raw)
            except (TypeError, ValueError):
                total = len(results)

            return OpenFDAPage(
                results=results,
                total=total,
                skip=bounded_skip,
                limit=bounded_limit,
                last_updated=meta.get("last_updated")
                if isinstance(meta.get("last_updated"), str)
                else None,
            )

        raise OpenFDAError(f"openFDA request exhausted retries for {safe_url}: {last_error}")
