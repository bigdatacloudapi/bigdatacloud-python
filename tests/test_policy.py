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
    EXAMPLE_TIME_ZONE,
)
from bigdatacloud._transport import network_error
from bigdatacloud.errors import redact
from bigdatacloud.graphql.builders import (
    AsnInfoFullQueryBuilder,
    IpDataQueryBuilder,
    LocationDataQueryBuilder,
)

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


# None marks a scalar. A string names the nested GraphQL type.
# Field sets match the live schema: Currency has no `name`, Timezone has no `utcTime`,
# and AddressSpaceIpv4 uses total/announced/bogon rather than the REST names.
_GRAPHQL_TYPES: dict[str, dict[str, str | None]] = {
    "Country": {
        "isoAlpha2": None,
        "isoAlpha3": None,
        "m49Code": None,
        "name": None,
        "isoName": None,
        "isoNameFull": None,
        "isoAdminLanguages": "Language",
        "unRegion": None,
        "currency": "Currency",
        "wbRegion": "WbValue",
        "wbIncomeLevel": "WbValue",
        "callingCode": None,
        "countryFlagEmoji": None,
        "wikidataId": None,
        "geonameId": None,
        "isIndependent": None,
        "bdcStats": "BdcStats",
    },
    "Currency": {
        "numericCode": None,
        "code": None,
        "isoName": None,
        "minorUnits": None,
    },
    "WbValue": {"id": None, "iso2Code": None, "value": None},
    "Fips": {
        "state": None,
        "county": None,
        "countySubdivision": None,
        "place": None,
    },
    "BdcStats": {
        "totalIps": None,
        "highConfidence": None,
        "moderateConfidence": None,
        "lowConfidence": None,
        "totalHosting": None,
        "totalCellular": None,
        "highConfidencePercentage": None,
        "moderateConfidencePercentage": None,
        "lowConfidencePercentage": None,
        "hostingPercentage": None,
        "cellularPercentage": None,
    },
    "Language": {"isoAlpha2": None, "isoAlpha3": None, "isoName": None, "nativeName": None},
    "Timezone": {
        "ianaTimeId": None,
        "displayName": None,
        "effectiveTimeZoneFull": None,
        "effectiveTimeZoneShort": None,
        "utcOffsetSeconds": None,
        "utcOffset": None,
        "isDaylightSavingTime": None,
        "localTime": None,
    },
    "UserAgent": {
        "device": None,
        "os": None,
        "userAgent": None,
        "family": None,
        "versionMajor": None,
        "versionMinor": None,
        "versionPatch": None,
        "isSpider": None,
        "isMobile": None,
        "userAgentDisplay": None,
        "userAgentRaw": None,
    },
    "AsnInfo": {
        "asn": None,
        "asnNumeric": None,
        "organisation": None,
        "name": None,
        "registry": None,
        "registeredCountry": None,
        "registrationDate": None,
        "registrationLastChange": None,
        "totalIpv4Addresses": None,
        "totalIpv4Prefixes": None,
        "totalIpv4BogonPrefixes": None,
        "totalIpv6Prefixes": None,
        "totalIpv6BogonPrefixes": None,
        "rank": None,
        "rankText": None,
    },
    "AsnInfoFull": {
        "asn": None,
        "asnNumeric": None,
        "organisation": None,
        "name": None,
        "registry": None,
        "registrationDate": None,
        "registrationLastChange": None,
        "totalIpv4Addresses": None,
        "totalIpv4Prefixes": None,
        "totalIpv4BogonPrefixes": None,
        "totalIpv6Prefixes": None,
        "totalIpv6BogonPrefixes": None,
        "rank": None,
        "rankText": None,
        "registeredCountry": "Country",
        "totalReceivingFrom": None,
        "totalTransitTo": None,
        "receivingFrom": "AsnInfo",
        "transitTo": "AsnInfo",
        "bgpPrefixesListIpV4": "Network",
        "bgpPrefixesListIpV6": "Network",
        "confidenceArea": "LatLng",
        "bdcStatistics": None,
    },
    "EmailVerification": {
        "inputData": None,
        "isValid": None,
        "isSyntaxValid": None,
        "isMailServerDefined": None,
        "isKnownSpammerDomain": None,
        "isDisposable": None,
    },
    "PhoneNumber": {
        "isValid": None,
        "e164Format": None,
        "internationalFormat": None,
        "nationalFormat": None,
        "lineType": None,
        "country": "Country",
    },
    "Network": {
        "bgpPrefix": "Cidr",
        "registryStatus": None,
        "isBogon": None,
        "carriers": "AsnInfo",
        "viaCarriers": "AsnInfo",
    },
    "Cidr": {
        "firstIp": "IpAddress",
        "lastIp": "IpAddress",
        "networkLength": None,
        "cidrString": None,
        "totalIps": None,
    },
    "IpAddress": {"ipString": None, "ipNumeric": None, "addressFamily": None},
    "LatLng": {"latitude": None, "longitude": None, "plusCode": None},
    "Confidence": {"value": None, "description": None},
    "Locality": {
        "continent": None,
        "continentCode": None,
        "principalSubdivision": None,
        "isoPrincipalSubdivision": None,
        "isoPrincipalSubdivisionCode": None,
        "city": None,
        "localityName": None,
        "postcode": None,
        "fips": "Fips",
        "csdCode": None,
        "administrative": "LocProperty",
        "informative": "LocProperty",
        "allProperties": "LocProperty",
    },
    "LocProperty": {
        "order": None,
        "adminLevel": None,
        "name": None,
        "description": None,
        "isoName": None,
        "isoCode": None,
        "wikidataId": None,
        "geonameId": None,
        "chinaAdminCode": None,
    },
    "HazardReport": {
        "securityThreat": None,
        "isKnownAsTorServer": None,
        "isKnownAsVpn": None,
        "isKnownAsProxy": None,
        "isKnownAsMailServer": None,
        "mailServerDomain": None,
        "isKnownAsPublicRouter": None,
        "isBogon": None,
        "isUnreachable": None,
        "isSpamhausDrop": None,
        "isSpamhausEdrop": None,
        "isSpamhausAsnDrop": None,
        "isBlacklistedUceprotect": None,
        "isBlacklistedBlocklistDe": None,
        "hostingLikelihood": None,
        "isHostingAsn": None,
        "isCellular": None,
        "iCloudPrivateRelay": None,
        "isAnycast": None,
        "userRisk": "UserRisk",
    },
    "UserRisk": {"risk": None, "description": None},
    "IpData": {
        "ipAddress": "IpAddress",
        "latLng": "LatLng",
        "confidence": "Confidence",
        "country": "Country",
        "locality": "Locality",
        "timezone": "Timezone",
        "confidenceArea": "LatLng",
        "deploymentExtentKm": None,
        "hazardReport": "HazardReport",
        "inetnum": "Inetnum",
        "network": "Network",
    },
    "LocationData": {
        "latLng": "LatLng",
        "country": "Country",
        "locality": "Locality",
        "timezone": "Timezone",
    },
    "AddressSpaceIpv4": {
        "bgpDataTimestamp": None,
        "rirDataTimestamp": None,
        "total": None,
        "announced": None,
        "bogon": None,
        "distribution": None,
    },
    "Inetnum": {
        "firstIp": "IpAddress",
        "lastIp": "IpAddress",
        "registry": None,
        "countryCode": None,
        "organisation": None,
        "description": None,
        "lastModified": None,
    },
}


def _parse_selection(selection: str) -> list[tuple[str, list[tuple[str, object]] | None]]:
    tokens = re.findall(r"[A-Za-z_][A-Za-z0-9_]*|[{}]", selection)
    index = 0

    def parse() -> list[tuple[str, list[tuple[str, object]] | None]]:
        nonlocal index
        fields: list[tuple[str, list[tuple[str, object]] | None]] = []
        while index < len(tokens) and tokens[index] != "}":
            name = tokens[index]
            index += 1
            nested = None
            if index < len(tokens) and tokens[index] == "{":
                index += 1
                nested = parse()
                assert tokens[index] == "}"
                index += 1
            fields.append((name, nested))
        return fields

    parsed = parse()
    assert index == len(tokens)
    return parsed


def _check_fields(
    type_name: str, fields: list[tuple[str, list[tuple[str, object]] | None]]
) -> None:
    spec = _GRAPHQL_TYPES[type_name]
    for name, nested in fields:
        if name == "__typename":
            assert nested is None
            continue
        assert name in spec, f"{type_name}.{name} is not a live field"
        child = spec[name]
        if child is None:
            assert nested is None, f"{type_name}.{name} is a scalar"
        else:
            assert nested is not None, f"{type_name}.{name} needs a selection"
            _check_fields(child, nested)  # type: ignore[arg-type]


def _root_selection(query: str, field: str) -> str:
    match = re.search(rf"\b{field}\b(?:\([^)]*\))?\s*\{{", query)
    assert match is not None, query
    depth = 1
    start = match.end()
    for offset, char in enumerate(query[start:]):
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return query[start : start + offset]
    raise AssertionError(query)


def test_graphql_selections_use_live_fields():
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json={"data": {}})

    http = httpx.Client(transport=httpx.MockTransport(handler))
    client = BigDataCloudClient("test-key", http_client=http, max_retries=0)
    graphql = client.graphql
    documents = {
        "Country": graphql.ip_geolocation.country_info(EXAMPLE_COUNTRY_CODE),
        "Timezone": graphql.ip_geolocation.timezone_info(EXAMPLE_TIME_ZONE),
        "UserAgent": graphql.ip_geolocation.user_agent("ExampleAgent/1.0"),
        "AsnInfo": graphql.ip_geolocation.asn_info(EXAMPLE_ASN),
        "EmailVerification": graphql.verification.email_verification(EXAMPLE_EMAIL),
        "PhoneNumber": graphql.verification.phone_number(
            EXAMPLE_PHONE, country_code=EXAMPLE_PHONE_COUNTRY
        ),
        "AddressSpaceIpv4": graphql.network_engineering.ipv4(),
        "Inetnum": graphql.network_engineering.inetnum(EXAMPLE_IP),
        "Network": graphql.network_engineering.network_by_ip(EXAMPLE_IP),
        "IpData": graphql.ip_geolocation.ip_data(
            EXAMPLE_IP,
            lambda query: (
                query.lat_lng()
                .confidence()
                .country(lambda country: country.iso_names().world_bank().currency().flag_emoji())
                .locality(lambda locality: locality.iso_subdivision().administrative())
                .timezone()
                .hazard_report()
                .network()
            ),
        ),
        "LocationData": graphql.reverse_geocoding.location_data(
            EXAMPLE_LATITUDE,
            EXAMPLE_LONGITUDE,
            lambda query: (
                query.lat_lng()
                .country(lambda country: country.iso_names().world_bank().currency().flag_emoji())
                .locality(lambda locality: locality.iso_subdivision().administrative())
                .timezone()
            ),
        ),
        "AsnInfoFull": graphql.network_engineering.asn_info_full(
            EXAMPLE_ASN,
            lambda query: query.basic_info().receiving_from().transit_to().confidence_area(),
        ),
    }
    client.close()
    http.close()
    roots = {
        "Country": "countryInfo",
        "Timezone": "timezoneInfo",
        "UserAgent": "userAgent",
        "AsnInfo": "asnInfo",
        "EmailVerification": "emailVerification",
        "PhoneNumber": "phoneNumber",
        "AddressSpaceIpv4": "ipV4",
        "Inetnum": "inetnum",
        "Network": "network",
        "IpData": "ipData",
        "LocationData": "locationData",
        "AsnInfoFull": "asnInfoFull",
    }
    assert len(captured) == len(documents)
    for request, (type_name, _value) in zip(captured, documents.items(), strict=True):
        query = json.loads(request.content)["query"]
        selection = _root_selection(query, roots[type_name])
        _check_fields(type_name, _parse_selection(selection))
        if type_name == "Country":
            assert "currency { code isoName numericCode minorUnits }" in selection
            assert "currency { code name }" not in selection
        if type_name == "Timezone":
            assert "utcTime" not in selection
            assert "effectiveTimeZoneFull" in selection
            assert "effectiveTimeZoneShort" in selection
        if type_name == "AddressSpaceIpv4":
            assert selection.strip() == "total announced bogon"

    built = IpDataQueryBuilder().country(lambda country: country.currency()).build()
    assert "currency { code isoName numericCode minorUnits }" in built
    assert "code name" not in built
    location = LocationDataQueryBuilder().timezone().build()
    assert "utcTime" not in location
    full = AsnInfoFullQueryBuilder().basic_info().receiving_from().transit_to().confidence_area()
    _check_fields("AsnInfoFull", _parse_selection(full.build()))
