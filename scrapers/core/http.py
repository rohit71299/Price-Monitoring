"""HTTP client for scrapers: curl_cffi browser impersonation, timeouts, retries.

Each client picks a random browser profile from BROWSER_PROFILES. curl_cffi then
sends that browser's User-Agent together with matching sec-ch-ua headers and its
TLS/HTTP2 fingerprint. We deliberately don't set a free-standing random
User-Agent string: one that disagrees with the fingerprint is easier to flag
than a consistent browser.
"""

from __future__ import annotations

import logging
import os
import random
import time
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any, Self

from curl_cffi import requests as cr
from curl_cffi.requests import BrowserType
from curl_cffi.requests.exceptions import (
    ChunkedEncodingError,
    ConnectionError,
    IncompleteRead,
    ProxyError,
    RequestException,
    SSLError,
    Timeout,
)

log = logging.getLogger(__name__)

# Recent desktop browsers. Each name must be a curl_cffi impersonation target;
# refresh this list when upgrading curl_cffi.
BROWSER_PROFILES: tuple[str, ...] = (
    "chrome150",
    "chrome151",
    "chrome152",
    "chrome154",
    "chrome152_macos",
    "firefox155",
    "firefox160",
    "safari260",
    "safari270",
)

DEFAULT_HEADERS = {"Accept-Language": "en-IN,en-US;q=0.9,en;q=0.8"}

RETRY_STATUSES = frozenset({408, 429, 500, 502, 503, 504})
# Transient network failures. SSL errors subclass ConnectionError but won't fix
# themselves, so they are excluded explicitly in request().
RETRY_EXCEPTIONS = (Timeout, ConnectionError, IncompleteRead, ChunkedEncodingError, ProxyError)

# Indirection so tests can skip real waiting.
_sleep = time.sleep
_monotonic = time.monotonic

Response = cr.Response


class HttpError(Exception):
    """A request failed: network error after retries, or an HTTP status >= 400."""

    def __init__(self, message: str, url: str, response: Response | None = None) -> None:
        super().__init__(message)
        self.url = url
        self.response = response

    @property
    def status(self) -> int | None:
        return self.response.status_code if self.response is not None else None


class HttpClient:
    """A browser-impersonating session with retries and polite pacing.

    Retries network errors and HTTP 408/429/5xx up to `max_retries` times, with
    exponential backoff and jitter, honouring `Retry-After` (capped at
    `backoff_max`). Any other status >= 400, or a retryable one that persists,
    raises HttpError. Requests from one client are spaced at least
    `min_interval` seconds apart (default: SCRAPER_REQUEST_DELAY_SECONDS, else 0).
    """

    def __init__(
        self,
        *,
        timeout: float | tuple[float, float] = (10.0, 30.0),
        max_retries: int = 3,
        backoff_base: float = 1.0,
        backoff_max: float = 60.0,
        min_interval: float | None = None,
        profiles: Sequence[str] = BROWSER_PROFILES,
        headers: Mapping[str, str] | None = None,
        proxy: str | None = None,
    ) -> None:
        known = {b.value for b in BrowserType}
        unknown = [p for p in profiles if p not in known]
        if not profiles or unknown:
            raise ValueError(f"unknown or empty browser profiles: {unknown or profiles!r}")
        if min_interval is None:
            min_interval = float(os.environ.get("SCRAPER_REQUEST_DELAY_SECONDS", "0"))

        self.profile = random.choice(list(profiles))
        self.max_retries = max_retries
        self.backoff_base = backoff_base
        self.backoff_max = backoff_max
        self.min_interval = min_interval
        self._last_request_at: float | None = None
        self._session = cr.Session(
            impersonate=self.profile,
            timeout=timeout,
            headers={**DEFAULT_HEADERS, **(headers or {})},
            proxy=proxy,
        )

    # -- public API ---------------------------------------------------------

    def get(self, url: str, **kwargs: Any) -> Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs: Any) -> Response:
        return self.request("POST", url, **kwargs)

    def request(self, method: str, url: str, **kwargs: Any) -> Response:
        """Send a request; kwargs go to curl_cffi (params, json, headers, timeout, ...)."""
        attempt = 0
        while True:
            self._throttle()
            try:
                resp = self._session.request(method, url, **kwargs)
            except SSLError as exc:
                raise HttpError(f"{method} {url} failed: {exc}", url) from exc
            except RETRY_EXCEPTIONS as exc:
                if attempt >= self.max_retries:
                    raise HttpError(
                        f"{method} {url} failed after {attempt + 1} attempts: {exc}", url
                    ) from exc
                delay = self._backoff(attempt)
                log.warning("%s %s: %s; retry %d in %.1fs",
                            method, url, type(exc).__name__, attempt + 1, delay)
            except RequestException as exc:
                raise HttpError(f"{method} {url} failed: {exc}", url) from exc
            else:
                if resp.status_code < 400:
                    return resp
                if resp.status_code not in RETRY_STATUSES or attempt >= self.max_retries:
                    raise HttpError(f"{method} {url} -> HTTP {resp.status_code}", url, resp)
                retry_after = self._retry_after(resp)
                delay = retry_after if retry_after is not None else self._backoff(attempt)
                log.warning("%s %s: HTTP %d; retry %d in %.1fs",
                            method, url, resp.status_code, attempt + 1, delay)
            attempt += 1
            _sleep(delay)

    def close(self) -> None:
        self._session.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # -- internals ------------------------------------------------------------

    def _throttle(self) -> None:
        now = _monotonic()
        if self._last_request_at is not None:
            wait = self.min_interval - (now - self._last_request_at)
            if wait > 0:
                _sleep(wait)
                now = _monotonic()
        self._last_request_at = now

    def _backoff(self, attempt: int) -> float:
        cap = min(self.backoff_max, self.backoff_base * 2**attempt)
        return cap / 2 + random.uniform(0, cap / 2)

    def _retry_after(self, resp: Response) -> float | None:
        value = resp.headers.get("Retry-After")
        if not value:
            return None
        try:
            seconds = float(value)
        except ValueError:
            try:
                when = parsedate_to_datetime(value)
            except (TypeError, ValueError):
                return None
            if when.tzinfo is None:
                when = when.replace(tzinfo=UTC)
            seconds = (when - datetime.now(UTC)).total_seconds()
        return min(max(seconds, 0.0), self.backoff_max)
