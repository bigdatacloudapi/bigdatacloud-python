"""Shared mocked-transport helpers."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from typing import Any

import httpx
from bigdatacloud import AsyncBigDataCloudClient, BigDataCloudClient


def _handler(
    payload: Any, status: int, captured: list[httpx.Request]
) -> Callable[[httpx.Request], httpx.Response]:
    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        if isinstance(payload, BaseException):
            raise payload
        if isinstance(payload, str):
            body = payload
        else:
            body = json.dumps(payload)
        return httpx.Response(status, content=body, headers={"Content-Type": "application/json"})

    return handler


def run_sync(
    payload: Any,
    call: Callable[[BigDataCloudClient], Any],
    *,
    status: int = 200,
    api_key: str = "test-key",
    max_retries: int = 0,
) -> tuple[Any, list[httpx.Request]]:
    captured: list[httpx.Request] = []
    http = httpx.Client(transport=httpx.MockTransport(_handler(payload, status, captured)))
    client = BigDataCloudClient(api_key, http_client=http, max_retries=max_retries)
    client._transport._sleep = lambda _delay: None
    try:
        return call(client), captured
    finally:
        client.close()
        http.close()


async def _run_async(
    payload: Any,
    call: Callable[[AsyncBigDataCloudClient], Any],
    *,
    status: int,
    api_key: str,
    max_retries: int,
) -> tuple[Any, list[httpx.Request]]:
    captured: list[httpx.Request] = []
    http = httpx.AsyncClient(transport=httpx.MockTransport(_handler(payload, status, captured)))
    client = AsyncBigDataCloudClient(api_key, http_client=http, max_retries=max_retries)

    async def _noop(_delay: float) -> None:
        return None

    client._transport._sleep = _noop
    try:
        return await call(client), captured
    finally:
        await client.aclose()
        await http.aclose()


def run(
    mode: str,
    payload: Any,
    call: Callable[..., Any],
    *,
    status: int = 200,
    api_key: str = "test-key",
    max_retries: int = 0,
) -> tuple[Any, list[httpx.Request]]:
    if mode == "sync":
        return run_sync(payload, call, status=status, api_key=api_key, max_retries=max_retries)
    return asyncio.run(
        _run_async(payload, call, status=status, api_key=api_key, max_retries=max_retries)
    )
