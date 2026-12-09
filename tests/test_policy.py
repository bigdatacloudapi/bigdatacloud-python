"""Round-2 behaviour: retries, redirects, keys, timeouts, and GraphQL errors."""

from __future__ import annotations

import asyncio
import copy
import json
import pickle
import re
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import pytest
from bigdatacloud import (
    EXAMPLE_ASN,
    EXAMPLE_CIDR,
    EXAMPLE_COUNTRY_CODE,
    EXAMPLE_IP,
    AsyncBigDataCloudClient,
    BigDataCloudClient,
    BigDataCloudGraphQLException,
    ConfigurationError,
    InvalidKeyError,
    InvalidRequestError,
    NetworkError,
    ServerError,
)
from bigdatacloud._example import (
    EXAMPLE_EMAIL,
    EXAMPLE_LATITUDE,
    EXAMPLE_LONGITUDE,
    EXAMPLE_PHONE,
    EXAMPLE_PHONE_COUNTRY,
)
from bigdatacloud._transport import network_error
from bigdatacloud.errors import redact

ROOT = Path(__file__).resolve().parents[1]
TYPE_RE = re.compile(r"\$(\w+):\s*([A-Za-z][A-Za-z0-9!]*)")


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self) -> None:
        self.server.hits.append(self.headers.get("x-bdc-key"))
        target = getattr(self.server, "redirect_to", None)
        if target:
            self.send_response(302)
            self.send_header("Location", target)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        body = b"{}"
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt: str, *args: object) -> None:
        return


def _serve(host: str, redirect_to: str | None = None) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, 0), _Handler)
    server.hits = []
    server.redirect_to = redirect_to
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def _stall_server() -> int:
    port: list[int] = []
    ready = threading.Event()

    def run() -> None:
        sock = socket.socket()
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", 0))
        sock.listen(1)
        port.append(sock.getsockname()[1])
        ready.set()
        conn, _addr = sock.accept()
        conn.settimeout(2)
        try:
            conn.recv(65536)
        except TimeoutError:
            pass
        conn.sendall(
            b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 64\r\n\r\n"
        )
        time.sleep(3)
        conn.close()
        sock.close()

    threading.Thread(target=run, daemon=True).start()
    assert ready.wait(2)
    return port[0]


class TestRetries:
    def _count(self, status: int, *, mode: str, graphql: bool = False, retries: int | None = 2):
        calls = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            calls["n"] += 1
            return httpx.Response(status, content=b"no")

        kwargs = {} if retries is None else {"max_retries": retries}
        caught: list[BaseException] = []
        if mode == "sync":
            http = httpx.Client(transport=httpx.MockTransport(handler))
            client = BigDataCloudClient("test-key", http_client=http, **kwargs)
            client._transport._sleep = lambda _delay: None
            try:
                if graphql:
                    client.graphql.network_engineering.ipv4()
                else:
                    client.ip_geolocation.get(EXAMPLE_IP)
            except Exception as exc:
                caught.append(exc)
            finally:
                client.close()
                http.close()
        else:

            async def exercise() -> None:
                http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
                client = AsyncBigDataCloudClient("test-key", http_client=http, **kwargs)
                client._transport._sleep = lambda _delay: asyncio.sleep(0)
                try:
                    if graphql:
                        await client.graphql.network_engineering.ipv4()
                    else:
                        await client.ip_geolocation.get(EXAMPLE_IP)
                except Exception as exc:
                    caught.append(exc)
                finally:
                    await client.aclose()
                    await http.aclose()

            asyncio.run(exercise())
        return calls["n"], caught[0] if caught else None

    @pytest.mark.parametrize("mode", ["sync", "async"])
    @pytest.mark.parametrize("status", [501, 520])
    def test_other_5xx_are_retried_three_times(self, mode, status):
        count, error = self._count(status, mode=mode)
        assert count == 3
        assert isinstance(error, ServerError)

    @pytest.mark.parametrize("mode", ["sync", "async"])
    def test_429_is_sent_once(self, mode):
        count, error = self._count(429, mode=mode)
        assert count == 1
        assert isinstance(error, InvalidRequestError)

    @pytest.mark.parametrize("mode", ["sync", "async"])
    def test_default_is_three_attempts(self, mode):
        count, error = self._count(500, mode=mode, retries=None)
        assert count == 3
        assert isinstance(error, ServerError)

    @pytest.mark.parametrize("mode", ["sync", "async"])
    def test_graphql_post_is_not_retried(self, mode):
        count, error = self._count(500, mode=mode, graphql=True)
        assert count == 1
        assert isinstance(error, BigDataCloudGraphQLException)


class TestRedirects:
    def test_sync_supplied_client_does_not_forward_the_key(self):
        server_b = _serve("localhost")
        port_b = server_b.server_address[1]
        server_a = _serve("127.0.0.1", redirect_to=f"http://localhost:{port_b}/data/ip-geolocation")
        port_a = server_a.server_address[1]
        http = httpx.Client(follow_redirects=True, timeout=2)
        client = BigDataCloudClient(
            "test-key",
            base_url=f"http://127.0.0.1:{port_a}",
            http_client=http,
            max_retries=2,
            timeout=2,
        )
        try:
            with pytest.raises(ServerError, match="unexpected redirect"):
                client.ip_geolocation.get()
        finally:
            client.close()
            http.close()
            server_a.shutdown()
            server_b.shutdown()
        assert server_a.hits == ["test-key"]
        assert server_b.hits == []

    def test_async_supplied_client_does_not_forward_the_key(self):
        server_b = _serve("localhost")
        port_b = server_b.server_address[1]
        server_a = _serve("127.0.0.1", redirect_to=f"http://localhost:{port_b}/data/ip-geolocation")
        port_a = server_a.server_address[1]

        async def exercise() -> None:
            http = httpx.AsyncClient(follow_redirects=True, timeout=2)
            client = AsyncBigDataCloudClient(
                "test-key",
                base_url=f"http://127.0.0.1:{port_a}",
                http_client=http,
                max_retries=2,
                timeout=2,
            )
            try:
                with pytest.raises(ServerError, match="unexpected redirect"):
                    await client.ip_geolocation.get()
            finally:
                await client.aclose()
                await http.aclose()

        try:
            asyncio.run(exercise())
        finally:
            server_a.shutdown()
            server_b.shutdown()
        assert server_a.hits == ["test-key"]
        assert server_b.hits == []


class TestKeyAndTimeout:
    def test_key_is_stripped_and_controls_are_rejected(self):
        calls: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request.headers["x-bdc-key"])
            return httpx.Response(200, json={"ip": "example"})

        http = httpx.Client(transport=httpx.MockTransport(handler))
        client = BigDataCloudClient("  test-key\n", http_client=http, max_retries=0)
        try:
            client.ip_geolocation.get()
        finally:
            client.close()
            http.close()
        assert calls == ["test-key"]
        with pytest.raises(ConfigurationError) as exc:
            BigDataCloudClient("zzqq\nsecretvalue")
        assert "zzqq" not in str(exc.value)
        assert "secretvalue" not in str(exc.value)

    def test_redaction_covers_the_escaped_bytes_form_and_the_cause(self):
        secret = "abcd1234secret\n"
        message = "Illegal header value " + repr(secret.encode())
        cleaned = redact(secret, message)
        assert "abcd1234secret" not in cleaned
        assert "[redacted]" in cleaned
        assert secret[:4] not in cleaned
        try:
            raise RuntimeError(message)
        except RuntimeError as cause:
            err = network_error("/data/ip-geolocation", cause, secret)
            try:
                raise err from cause
            except NetworkError as raised:
                assert "abcd1234secret" not in str(raised)
                assert raised.__cause__ is not None
                assert "abcd1234secret" not in str(raised.__cause__)
                assert "[redacted]" in str(raised.__cause__)

    def test_repr_omits_the_key(self):
        client = BigDataCloudClient("abcd1234secret")
        try:
            assert "abcd1234secret" not in repr(client)
            assert "abcd1234secret" not in repr(client._transport)
        finally:
            client.close()

    def test_closed_client_is_a_typed_error(self):
        client = BigDataCloudClient("test-key")
        client.close()
        with pytest.raises(ConfigurationError, match="closed"):
            client.ip_geolocation.get()

    @pytest.mark.parametrize("mode", ["sync", "async"])
    def test_stalled_body_hits_the_attempt_deadline(self, mode):
        port = _stall_server()
        started = time.monotonic()
        if mode == "sync":
            client = BigDataCloudClient(
                "test-key",
                base_url=f"http://127.0.0.1:{port}",
                timeout=0.4,
                max_retries=0,
            )
            try:
                with pytest.raises(NetworkError):
                    client.ip_geolocation.get()
            finally:
                client.close()
        else:

            async def exercise() -> None:
                client = AsyncBigDataCloudClient(
                    "test-key",
                    base_url=f"http://127.0.0.1:{port}",
                    timeout=0.4,
                    max_retries=0,
                )
                try:
                    with pytest.raises(NetworkError):
                        await client.ip_geolocation.get()
                finally:
                    await client.aclose()

            asyncio.run(exercise())
        assert time.monotonic() - started < 2

    def test_small_coordinate_is_not_exponent_form(self):
        captured: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            captured.append(request)
            return httpx.Response(200, json={})

        http = httpx.Client(transport=httpx.MockTransport(handler))
        client = BigDataCloudClient("test-key", http_client=http, max_retries=0)
        try:
            client.reverse_geocoding.reverse_geocode(1e-05, 0)
        finally:
            client.close()
            http.close()
        assert captured[0].url.params["latitude"] == "0.00001"


class TestValidationAndUrls:
    def test_base_url_must_be_https_or_loopback_http(self):
        for bad in ("api-bdc.net", "ftp://api-bdc.net", "http://api-bdc.net", "http://example.com"):
            with pytest.raises(ConfigurationError):
                BigDataCloudClient("test-key", base_url=bad)
        for ok in ("http://127.0.0.1:9", "http://localhost:9", "http://[::1]:9"):
            client = BigDataCloudClient("test-key", base_url=ok)
            client.close()

    def test_depth_limit_offset_and_batch_size_reject_bad_integers(self):
        client = BigDataCloudClient("test-key")
        try:
            with pytest.raises(ConfigurationError):
                client.network_engineering.get_networks_by_cidr(EXAMPLE_CIDR, depth_limit=0)
            with pytest.raises(ConfigurationError):
                client.network_engineering.get_receiving_from(EXAMPLE_ASN, offset=-1)
            with pytest.raises(ConfigurationError):
                client.network_engineering.get_bgp_prefixes(batch_size=-1)
            with pytest.raises(ConfigurationError, match="must be text"):
                client.ip_geolocation.get_asn_info(14618)  # type: ignore[arg-type]
        finally:
            client.close()

    def test_graphql_coordinates_reject_nan(self):
        client = BigDataCloudClient("test-key")
        try:
            with pytest.raises(ConfigurationError):
                client.graphql.reverse_geocoding.location_data(float("nan"), EXAMPLE_LONGITUDE)
        finally:
            client.close()

    def test_async_graphql_validates_before_await(self):
        client = AsyncBigDataCloudClient("test-key")

        async def exercise() -> None:
            try:
                with pytest.raises(ConfigurationError):
                    client.graphql.ip_geolocation.country_info("  ")
            finally:
                await client.aclose()

        asyncio.run(exercise())


class TestBodies:
    def _rest(self, body: str, status: int, mode: str):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(status, content=body)

        if mode == "sync":
            http = httpx.Client(transport=httpx.MockTransport(handler))
            client = BigDataCloudClient("test-key", http_client=http, max_retries=0)
            try:
                client.ip_geolocation.get(EXAMPLE_IP)
            finally:
                client.close()
                http.close()
        else:

            async def exercise() -> None:
                http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
                client = AsyncBigDataCloudClient("test-key", http_client=http, max_retries=0)
                try:
                    await client.ip_geolocation.get(EXAMPLE_IP)
                finally:
                    await client.aclose()
                    await http.aclose()

            asyncio.run(exercise())

    @pytest.mark.parametrize("mode", ["sync", "async"])
    @pytest.mark.parametrize("body", ["", "null", "<html>no</html>"])
    def test_undecodable_success_is_server(self, mode, body):
        with pytest.raises(ServerError) as exc:
            self._rest(body, 200, mode)
        assert exc.value.kind == "Server"

    def test_graphql_non_json_is_server_whatever_the_status(self):
        for body, status in (
            ("<html>ok</html>", 200),
            ("<html>denied</html>", 403),
            ("", 200),
            ("null", 200),
        ):

            def handler(
                request: httpx.Request, body: str = body, status: int = status
            ) -> httpx.Response:
                return httpx.Response(status, content=body)

            http = httpx.Client(transport=httpx.MockTransport(handler))
            client = BigDataCloudClient("test-key", http_client=http, max_retries=0)
            try:
                with pytest.raises(BigDataCloudGraphQLException) as exc:
                    client.graphql.network_engineering.ipv4()
            finally:
                client.close()
                http.close()
            assert exc.value.kind == "Server"

    def test_graphql_rest_shaped_quota_body(self):
        body = json.dumps(
            {
                "status": 403,
                "description": "the maximum allowed amount of monthly api requests has been reached",
            }
        )

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(403, content=body)

        http = httpx.Client(transport=httpx.MockTransport(handler))
        client = BigDataCloudClient("test-key", http_client=http, max_retries=0)
        try:
            with pytest.raises(BigDataCloudGraphQLException) as exc:
                client.graphql.network_engineering.ipv4()
        finally:
            client.close()
            http.close()
        assert exc.value.kind == "QuotaExceeded"

    def test_errors_can_be_pickled_and_copied(self):
        err = InvalidKeyError(
            "rejected",
            status_code=403,
            description="access denied or your quota limit has been exceeded",
            endpoint="/data/ip-geolocation",
            body="{}",
        )
        restored = pickle.loads(pickle.dumps(err))
        assert restored.kind == "InvalidKey"
        assert restored.status_code == 403
        assert copy.copy(err).endpoint == "/data/ip-geolocation"
        graphql = BigDataCloudGraphQLException(
            "rejected",
            [{"Message": "access denied or your quota limit has been exceeded"}],
            kind="InvalidKey",
            status_code=500,
        )
        again = pickle.loads(pickle.dumps(graphql))
        assert again.kind == "InvalidKey"
        assert again.errors[0]["Message"].startswith("access denied")
        assert copy.copy(graphql).status_code == 500


def test_graphql_variable_types_match_the_manifest():
    manifest = json.loads((ROOT / "endpoints.json").read_text(encoding="utf-8"))
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json={"data": {}})

    http = httpx.Client(transport=httpx.MockTransport(handler))
    client = BigDataCloudClient("test-key", http_client=http, max_retries=0)
    graphql = client.graphql
    calls = {
        "ipData": lambda: graphql.ip_geolocation.ip_data(EXAMPLE_IP, locale="en"),
        "countryInfo": lambda: graphql.ip_geolocation.country_info(
            EXAMPLE_COUNTRY_CODE, locale="en"
        ),
        "userAgent": lambda: graphql.ip_geolocation.user_agent("ExampleAgent/1.0"),
        "asnInfo": lambda: graphql.ip_geolocation.asn_info(EXAMPLE_ASN),
        "timezoneInfo": lambda: graphql.ip_geolocation.timezone_info("Australia/Sydney"),
        "locationData": lambda: graphql.reverse_geocoding.location_data(
            EXAMPLE_LATITUDE, EXAMPLE_LONGITUDE, locale="en"
        ),
        "emailVerification": lambda: graphql.verification.email_verification(EXAMPLE_EMAIL),
        "phoneNumber": lambda: graphql.verification.phone_number(
            EXAMPLE_PHONE, country_code=EXAMPLE_PHONE_COUNTRY, ip=EXAMPLE_IP, locale="en"
        ),
        "asnInfoFull": lambda: graphql.network_engineering.asn_info_full(EXAMPLE_ASN, locale="en"),
        "network": lambda: graphql.network_engineering.network_by_ip(EXAMPLE_IP, locale="en"),
        "inetnum": lambda: graphql.network_engineering.inetnum(EXAMPLE_IP),
        "ipV4": lambda: graphql.network_engineering.ipv4(),
    }
    try:
        for call in calls.values():
            call()
    finally:
        client.close()
        http.close()
    by_field: dict[str, dict[str, str]] = {}
    for request in captured:
        body = json.loads(request.content)
        match = re.search(r"\{\s*(\w+)\b", body["query"])
        assert match is not None
        by_field[match.group(1)] = dict(TYPE_RE.findall(body["query"]))
    for schema in manifest["graphql"]["schemas"].values():
        for root in schema["roots"]:
            declared = by_field[root["field"]]
            for name, spec in (root.get("args") or {}).items():
                expected = spec.split()[0]
                assert declared[name] == expected, (
                    root["field"],
                    name,
                    declared.get(name),
                    expected,
                )
    assert by_field["countryInfo"]["code"] == "String!"
    assert by_field["phoneNumber"]["number"] == "String!"
