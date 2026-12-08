"""Shared HTTP transport for the synchronous and asynchronous clients."""

from __future__ import annotations

import json
import math
import random
import time
from typing import Any, cast
from urllib.parse import urlsplit

import httpx

from ._version import user_agent
from .errors import (
    ConfigurationError,
    NetworkError,
    ServerError,
    error_from_response,
    redact,
    scrub_exception,
)

USER_AGENT = user_agent()
_API_KEY_HEADER = "x-bdc-key"
_LOOPBACK = frozenset({"localhost", "127.0.0.1", "::1"})


def clean_params(params: dict[str, Any] | None) -> dict[str, Any]:
    """Drop values the caller did not set. Booleans use the wire spellings."""
    cleaned: dict[str, Any] = {}
    for key, value in (params or {}).items():
        if value is None:
            continue
        if isinstance(value, bool):
            cleaned[key] = "true" if value else "false"
        elif isinstance(value, float):
            if not math.isfinite(value):
                raise ConfigurationError(f"{key} must be a finite number.")
            cleaned[key] = _plain_decimal(value)
        else:
            cleaned[key] = value
    return cleaned


def _plain_decimal(value: float) -> str:
    """Decimal text, never exponent form such as ``1e-05``."""
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if text in {"", "-", "-0"}:
        return "0"
    return text


def normalise_base_url(base_url: str) -> str:
    """HTTPS origin. ``http`` is allowed only for loopback. A trailing ``/data`` is stripped."""
    if not base_url or not str(base_url).strip():
        raise ConfigurationError("base_url must not be empty.")
    url = str(base_url).strip().rstrip("/")
    if url.endswith("/data"):
        url = url[: -len("/data")]
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.scheme == "https" and host:
        return url
    if parts.scheme == "http" and host in _LOOPBACK:
        return url
    raise ConfigurationError("base_url must be https, or http on localhost, 127.0.0.1, or [::1].")


def backoff_delay(attempt: int) -> float:
    """Exponential delay with jitter. ``attempt`` is the zero-based retry index."""
    base = cast(float, min(8.0, 0.2 * (2**attempt)))
    return base * (0.5 + random.random() * 0.5)


def _headers(api_key: str) -> dict[str, str]:
    return {
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
        _API_KEY_HEADER: api_key,
    }


def _join(base_url: str, path: str) -> str:
    return base_url.rstrip("/") + "/" + path.lstrip("/")


def _server_body(secret: str, endpoint: str, status: int, text: str, message: str) -> ServerError:
    return ServerError(
        redact(secret, message),
        status_code=status,
        description=None,
        endpoint=endpoint,
        body=redact(secret, text),
    )


def parse_success(status: int, text: str, endpoint: str, secret: str) -> Any:
    if not 200 <= status < 300:
        raise error_from_response(status, endpoint, text, secret)
    if text.strip() == "":
        raise _server_body(
            secret,
            endpoint,
            status,
            text,
            f"BigDataCloud API returned an empty response on '{endpoint}'.",
        )
    try:
        parsed = json.loads(text)
    except ValueError as exc:
        raise _server_body(
            secret,
            endpoint,
            status,
            text,
            f"BigDataCloud API returned a non-JSON response on '{endpoint}'.",
        ) from exc
    if parsed is None:
        raise _server_body(
            secret,
            endpoint,
            status,
            text,
            f"BigDataCloud API returned a null response on '{endpoint}'.",
        )
    return parsed


def network_error(endpoint: str, exc: Exception, secret: str) -> NetworkError:
    scrub_exception(exc, secret)
    detail = redact(secret, str(exc))
    return NetworkError(
        f"BigDataCloud network error on '{endpoint}': {detail}",
        endpoint=endpoint,
    )


def _phase_limit(value: object, budget: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return budget
    return min(float(value), budget)


def _attempt_timeout(configured: httpx.Timeout, budget: float) -> httpx.Timeout:
    """Keep a caller's phase limits, and cap every phase by the attempt budget."""
    return httpx.Timeout(
        connect=_phase_limit(configured.connect, budget),
        read=_phase_limit(configured.read, budget),
        write=_phase_limit(configured.write, budget),
        pool=_phase_limit(configured.pool, budget),
    )


def _decode_body(chunks: list[bytes], encoding: str | None) -> str:
    return b"".join(chunks).decode(encoding or "utf-8", errors="replace")


def _past_deadline(deadline: float) -> None:
    if time.monotonic() > deadline:
        raise httpx.ReadTimeout("The request exceeded the timeout while reading the body.")


class SyncTransport:
    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        timeout: float,
        max_retries: int,
        http: httpx.Client | None,
    ) -> None:
        self._api_key = api_key
        self._base_url = normalise_base_url(base_url)
        self._timeout = timeout
        self._max_retries = max_retries
        self._owns = http is None
        self._http = http or httpx.Client(timeout=timeout)
        self._sleep = time.sleep

    def __repr__(self) -> str:
        return f"SyncTransport(base_url={self._base_url!r})"

    def _read_stream(self, response: httpx.Response, deadline: float) -> str:
        chunks: list[bytes] = []
        for chunk in response.iter_bytes():
            _past_deadline(deadline)
            chunks.append(chunk)
        return _decode_body(chunks, response.encoding)

    def request_text(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        retry: bool = False,
    ) -> tuple[int, str]:
        url = _join(self._base_url, path)
        endpoint = urlsplit(url).path
        # POST, including GraphQL, is not retried. Neither is any 4xx, including 429.
        attempts = (self._max_retries + 1) if retry and method.upper() == "GET" else 1
        last_network: Exception | None = None
        for attempt in range(attempts):
            deadline = time.monotonic() + self._timeout
            try:
                with self._http.stream(
                    method,
                    url,
                    params=params,
                    json=json_body,
                    headers=_headers(self._api_key),
                    timeout=_attempt_timeout(self._http.timeout, self._timeout),
                    follow_redirects=False,
                ) as response:
                    text = self._read_stream(response, deadline)
                    status = response.status_code
            except httpx.RequestError as exc:
                last_network = exc
                if attempt + 1 >= attempts:
                    raise network_error(endpoint, exc, self._api_key) from exc
                self._sleep(backoff_delay(attempt))
                continue
            except RuntimeError as exc:
                if "closed" in str(exc).lower():
                    raise ConfigurationError("The client is closed.") from None
                raise
            if 300 <= status < 400:
                raise ServerError(
                    "unexpected redirect",
                    status_code=status,
                    description=None,
                    endpoint=endpoint,
                    body=redact(self._api_key, text),
                )
            if retry and 500 <= status < 600 and attempt + 1 < attempts:
                self._sleep(backoff_delay(attempt))
                continue
            return status, text
        raise network_error(endpoint, last_network or RuntimeError("request failed"), self._api_key)

    def get_json(self, path: str, params: dict[str, Any] | None = None) -> Any:
        status, text = self.request_text("GET", path, params=params, retry=True)
        return parse_success(
            status, text, urlsplit(_join(self._base_url, path)).path, self._api_key
        )

    def close(self) -> None:
        if self._owns:
            self._http.close()


class AsyncTransport:
    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        timeout: float,
        max_retries: int,
        http: httpx.AsyncClient | None,
    ) -> None:
        self._api_key = api_key
        self._base_url = normalise_base_url(base_url)
        self._timeout = timeout
        self._max_retries = max_retries
        self._owns = http is None
        self._http = http or httpx.AsyncClient(timeout=timeout)
        self._sleep = _async_sleep

    def __repr__(self) -> str:
        return f"AsyncTransport(base_url={self._base_url!r})"

    async def _read_stream(self, response: httpx.Response, deadline: float) -> str:
        chunks: list[bytes] = []
        async for chunk in response.aiter_bytes():
            _past_deadline(deadline)
            chunks.append(chunk)
        return _decode_body(chunks, response.encoding)

    async def request_text(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        retry: bool = False,
    ) -> tuple[int, str]:
        url = _join(self._base_url, path)
        endpoint = urlsplit(url).path
        attempts = (self._max_retries + 1) if retry and method.upper() == "GET" else 1
        last_network: Exception | None = None
        for attempt in range(attempts):
            deadline = time.monotonic() + self._timeout
            try:
                async with self._http.stream(
                    method,
                    url,
                    params=params,
                    json=json_body,
                    headers=_headers(self._api_key),
                    timeout=_attempt_timeout(self._http.timeout, self._timeout),
                    follow_redirects=False,
                ) as response:
                    text = await self._read_stream(response, deadline)
                    status = response.status_code
            except httpx.RequestError as exc:
                last_network = exc
                if attempt + 1 >= attempts:
                    raise network_error(endpoint, exc, self._api_key) from exc
                await self._sleep(backoff_delay(attempt))
                continue
            except RuntimeError as exc:
                if "closed" in str(exc).lower():
                    raise ConfigurationError("The client is closed.") from None
                raise
            if 300 <= status < 400:
                raise ServerError(
                    "unexpected redirect",
                    status_code=status,
                    description=None,
                    endpoint=endpoint,
                    body=redact(self._api_key, text),
                )
            if retry and 500 <= status < 600 and attempt + 1 < attempts:
                await self._sleep(backoff_delay(attempt))
                continue
            return status, text
        raise network_error(endpoint, last_network or RuntimeError("request failed"), self._api_key)

    async def get_json(self, path: str, params: dict[str, Any] | None = None) -> Any:
        status, text = await self.request_text("GET", path, params=params, retry=True)
        return parse_success(
            status, text, urlsplit(_join(self._base_url, path)).path, self._api_key
        )

    async def aclose(self) -> None:
        if self._owns:
            await self._http.aclose()


async def _async_sleep(delay: float) -> None:
    import asyncio

    await asyncio.sleep(delay)
