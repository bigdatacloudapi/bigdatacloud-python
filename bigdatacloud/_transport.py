"""Shared HTTP transport for the synchronous and asynchronous clients."""

from __future__ import annotations

import json
import random
import time
from typing import Any
from urllib.parse import urlsplit

import httpx

from ._version import user_agent
from .errors import ConfigurationError, NetworkError, ServerError, error_from_response, redact

USER_AGENT = user_agent()
_API_KEY_HEADER = "x-bdc-key"
_RETRY_STATUSES = frozenset({500, 502, 503, 504})


def clean_params(params: dict[str, Any] | None) -> dict[str, Any]:
    """Drop values the caller did not set. Booleans use the wire spellings."""
    cleaned: dict[str, Any] = {}
    for key, value in (params or {}).items():
        if value is None:
            continue
        if isinstance(value, bool):
            cleaned[key] = "true" if value else "false"
        else:
            cleaned[key] = value
    return cleaned


def normalise_base_url(base_url: str) -> str:
    """Origin only. A trailing ``/data`` from the 1.x default is stripped."""
    if not base_url or not str(base_url).strip():
        raise ConfigurationError("base_url must not be empty.")
    url = str(base_url).strip().rstrip("/")
    if url.endswith("/data"):
        url = url[: -len("/data")]
    return url


def backoff_delay(attempt: int) -> float:
    """Exponential delay with jitter. ``attempt`` is the zero-based retry index."""
    base = min(8.0, 0.2 * (2**attempt))
    return base * (0.5 + random.random() * 0.5)


def _headers(api_key: str) -> dict[str, str]:
    return {
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
        _API_KEY_HEADER: api_key,
    }


def _join(base_url: str, path: str) -> str:
    return base_url.rstrip("/") + "/" + path.lstrip("/")


def parse_success(status: int, text: str, endpoint: str, secret: str) -> Any:
    if not 200 <= status < 300:
        raise error_from_response(status, endpoint, text, secret)
    try:
        if text == "":
            raise ValueError("empty body")
        return json.loads(text)
    except ValueError as exc:
        raise ServerError(
            redact(secret, f"BigDataCloud API returned a non-JSON response on '{endpoint}'."),
            status_code=status,
            description=None,
            endpoint=endpoint,
            body=redact(secret, text),
        ) from exc


def network_error(endpoint: str, exc: Exception, secret: str) -> NetworkError:
    detail = redact(secret, str(exc))
    return NetworkError(
        f"BigDataCloud network error on '{endpoint}': {detail}",
        endpoint=endpoint,
    )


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
        attempts = (self._max_retries + 1) if retry else 1
        last_network: Exception | None = None
        for attempt in range(attempts):
            try:
                response = self._http.request(
                    method,
                    url,
                    params=params,
                    json=json_body,
                    headers=_headers(self._api_key),
                    timeout=self._timeout,
                )
            except httpx.RequestError as exc:
                last_network = exc
                if attempt + 1 >= attempts:
                    raise network_error(endpoint, exc, self._api_key) from exc
                self._sleep(backoff_delay(attempt))
                continue
            if retry and response.status_code in _RETRY_STATUSES and attempt + 1 < attempts:
                self._sleep(backoff_delay(attempt))
                continue
            return response.status_code, response.text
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
        attempts = (self._max_retries + 1) if retry else 1
        last_network: Exception | None = None
        for attempt in range(attempts):
            try:
                response = await self._http.request(
                    method,
                    url,
                    params=params,
                    json=json_body,
                    headers=_headers(self._api_key),
                    timeout=self._timeout,
                )
            except httpx.RequestError as exc:
                last_network = exc
                if attempt + 1 >= attempts:
                    raise network_error(endpoint, exc, self._api_key) from exc
                await self._sleep(backoff_delay(attempt))
                continue
            if retry and response.status_code in _RETRY_STATUSES and attempt + 1 < attempts:
                await self._sleep(backoff_delay(attempt))
                continue
            return response.status_code, response.text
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
