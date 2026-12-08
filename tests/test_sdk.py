"""Construction, errors, transport, GraphQL, confidence area, and live tests."""

from __future__ import annotations

import asyncio
import json
import os

import httpx
import pytest
from bigdatacloud import (
    EXAMPLE_ASN,
    EXAMPLE_COUNTRY_CODE,
    EXAMPLE_IP,
    EXAMPLE_LATITUDE,
    EXAMPLE_LONGITUDE,
    EXAMPLE_TIME_ZONE,
    AccessDeniedError,
    AsyncBigDataCloudClient,
    BigDataCloudClient,
    BigDataCloudError,
    BigDataCloudGraphQLException,
    ConfigurationError,
    InvalidKeyError,
    InvalidRequestError,
    NetworkError,
    NotFoundError,
    QuotaExceededError,
    ServerError,
    split_into_polygons,
)
from bigdatacloud._version import package_version
from bigdatacloud.client import USER_AGENT
from bigdatacloud.graphql.builders import IpDataQueryBuilder
from bigdatacloud.graphql.client import _pick
from bigdatacloud.models.common import GeoPoint
from tests.conftest import run

SECRET = "super-secret-key-value"


def point(lat: float, lng: float) -> GeoPoint:
    return GeoPoint(latitude=lat, longitude=lng)


class TestConstruction:
    def test_empty_api_key_raises(self):
        with pytest.raises(ValueError):
            BigDataCloudClient("")

    def test_whitespace_api_key_raises(self):
        with pytest.raises(ConfigurationError):
            BigDataCloudClient("   ")

    def test_valid_api_key_succeeds(self):
        client = BigDataCloudClient("test-key")
        try:
            assert client.ip_geolocation is not None
            assert client.reverse_geocoding is not None
            assert client.verification is not None
            assert client.network_engineering is not None
            assert client.graphql is not None
            assert "test-key" not in repr(client)
        finally:
            client.close()

    def test_from_environment_without_key_raises(self, monkeypatch):
        monkeypatch.delenv("BIGDATACLOUD_API_KEY", raising=False)
        with pytest.raises(EnvironmentError) as exc:
            BigDataCloudClient.from_environment()
        assert isinstance(exc.value, ConfigurationError)
        assert exc.value.kind == "Configuration"

    def test_async_from_environment_without_key_raises(self, monkeypatch):
        monkeypatch.delenv("BIGDATACLOUD_API_KEY", raising=False)
        with pytest.raises(OSError):
            AsyncBigDataCloudClient.from_environment()


class TestNullsAndPassthrough:
    def test_missing_values_stay_null_and_false_and_zero_are_kept(self):
        result, _captured = run(
            "sync",
            {
                "hostingLikelihood": 0,
                "isBogon": False,
                "isAnycast": None,
                "zzNested": {"kept": True},
            },
            lambda c: c.ip_geolocation.get_hazard_report(EXAMPLE_IP),
        )
        assert result.hosting_likelihood == 0
        assert result.is_bogon is False
        assert result.is_anycast is None
        assert result.is_known_as_tor_server is None
        assert result.extra["zzNested"] == {"kept": True}
        assert result.raw["zzNested"]["kept"] is True

    def test_nested_unknown_field_is_kept_on_that_object(self):
        result, _captured = run(
            "sync",
            {
                "country": {"name": "Australia", "zzFuture": 1},
                "zzUnknownFutureField": "kept-by-passthrough",
            },
            lambda c: c.ip_geolocation.get(EXAMPLE_IP),
        )
        assert result.country.name == "Australia"
        assert result.country.extra["zzFuture"] == 1
        assert result.country.raw["zzFuture"] == 1
        assert result.extra["zzUnknownFutureField"] == "kept-by-passthrough"


class TestErrors:
    def test_monthly_quota_text_is_quota_exceeded(self):
        description = "the maximum allowed amount of monthly api requests has been reached"
        with pytest.raises(QuotaExceededError) as exc:
            run(
                "sync",
                {"status": 403, "description": description},
                lambda c: c.ip_geolocation.get(EXAMPLE_IP),
                status=403,
            )
        err = exc.value
        assert err.kind == "QuotaExceeded"
        assert err.status_code == 403
        assert err.api_description == description
        assert "monthly" in str(err)

    def test_generic_access_denied_sentence_is_invalid_key(self):
        description = "access denied or your quota limit has been exceeded"
        with pytest.raises(InvalidKeyError) as exc:
            run(
                "sync",
                {"status": 403, "description": description},
                lambda c: c.ip_geolocation.get(EXAMPLE_IP),
                status=403,
            )
        assert exc.value.kind == "InvalidKey"
        assert exc.value.api_description == description

    def test_quota_word_alone_is_access_denied(self):
        with pytest.raises(AccessDeniedError) as exc:
            run(
                "sync",
                {"status": 403, "description": "quota exceeded"},
                lambda c: c.ip_geolocation.get(EXAMPLE_IP),
                status=403,
            )
        assert exc.value.kind == "AccessDenied"

    def test_invalid_key_wording_without_the_generic_sentence_is_access_denied(self):
        with pytest.raises(AccessDeniedError) as exc:
            run(
                "sync",
                {"status": 403, "description": "invalid api key"},
                lambda c: c.ip_geolocation.get(EXAMPLE_IP),
                status=403,
            )
        assert exc.value.kind == "AccessDenied"

    def test_http_401_is_invalid_request(self):
        with pytest.raises(InvalidRequestError) as exc:
            run(
                "sync",
                {"status": 401, "description": "unauthorized"},
                lambda c: c.ip_geolocation.get(EXAMPLE_IP),
                status=401,
            )
        assert exc.value.kind == "InvalidRequest"
        assert exc.value.status_code == 401

    def test_access_denied_when_description_matches_neither(self):
        with pytest.raises(AccessDeniedError) as exc:
            run(
                "sync",
                {"status": 403, "description": "not permitted for this account"},
                lambda c: c.ip_geolocation.get(EXAMPLE_IP),
                status=403,
            )
        assert exc.value.kind == "AccessDenied"

    def test_not_found_and_invalid_request(self):
        with pytest.raises(NotFoundError):
            run(
                "sync",
                {"description": "missing"},
                lambda c: c.ip_geolocation.get(EXAMPLE_IP),
                status=404,
            )
        with pytest.raises(InvalidRequestError):
            run(
                "sync",
                {"description": "IP address is not valid"},
                lambda c: c.ip_geolocation.get(EXAMPLE_IP),
                status=405,
            )
        with pytest.raises(InvalidRequestError):
            run(
                "sync",
                {"description": "bad request"},
                lambda c: c.ip_geolocation.get_country_info("au"),
                status=400,
            )

    def test_non_json_error_body(self):
        with pytest.raises(ServerError) as exc:
            run("sync", "<html>500</html>", lambda c: c.ip_geolocation.get(EXAMPLE_IP), status=500)
        assert exc.value.status_code == 500
        assert exc.value.api_description is None

    def test_server_error_retries_then_raises(self):
        calls = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            calls["n"] += 1
            return httpx.Response(503, content="unavailable")

        http = httpx.Client(transport=httpx.MockTransport(handler))
        client = BigDataCloudClient(SECRET, http_client=http, max_retries=2)
        client._transport._sleep = lambda _delay: None
        try:
            with pytest.raises(ServerError) as exc:
                client.ip_geolocation.get(EXAMPLE_IP)
        finally:
            client.close()
            http.close()
        assert calls["n"] == 3
        assert exc.value.kind == "Server"
        assert SECRET not in str(exc.value)

    def test_retries_then_succeeds(self):
        calls = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            calls["n"] += 1
            if calls["n"] < 3:
                return httpx.Response(500, content="try again")
            return httpx.Response(200, json={"ip": "example", "country": {"name": "Australia"}})

        http = httpx.Client(transport=httpx.MockTransport(handler))
        client = BigDataCloudClient("test-key", http_client=http, max_retries=2)
        client._transport._sleep = lambda _delay: None
        try:
            geo = client.ip_geolocation.get(EXAMPLE_IP)
        finally:
            client.close()
            http.close()
        assert calls["n"] == 3
        assert geo.country.name == "Australia"

    def test_client_error_is_not_retried(self):
        calls = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            calls["n"] += 1
            return httpx.Response(403, json={"description": "invalid api key"})

        http = httpx.Client(transport=httpx.MockTransport(handler))
        client = BigDataCloudClient("test-key", http_client=http, max_retries=2)
        try:
            with pytest.raises(AccessDeniedError):
                client.ip_geolocation.get(EXAMPLE_IP)
        finally:
            client.close()
            http.close()
        assert calls["n"] == 1

    def test_network_failure(self):
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("connection refused")

        http = httpx.Client(transport=httpx.MockTransport(handler))
        client = BigDataCloudClient(SECRET, http_client=http, max_retries=0)
        try:
            with pytest.raises(NetworkError) as exc:
                client.ip_geolocation.get(EXAMPLE_IP)
        finally:
            client.close()
            http.close()
        assert exc.value.kind == "Network"
        assert SECRET not in str(exc.value)

    def test_api_key_never_appears_in_error(self):
        with pytest.raises(BigDataCloudError) as exc:
            run(
                "sync",
                {"status": 403, "description": f"rejected {SECRET}"},
                lambda c: c.ip_geolocation.get(EXAMPLE_IP),
                status=403,
                api_key=SECRET,
            )
        assert SECRET not in str(exc.value)
        assert SECRET not in exc.value.response_body
        assert SECRET[:4] in str(exc.value)


class TestValidation:
    def test_coordinates_and_batch_size_fail_before_a_request(self):
        client = BigDataCloudClient("test-key")
        try:
            with pytest.raises(ConfigurationError):
                client.reverse_geocoding.reverse_geocode(91, 0)
            with pytest.raises(ConfigurationError):
                client.reverse_geocoding.reverse_geocode(0, 181)
            with pytest.raises(ConfigurationError):
                client.network_engineering.get_receiving_from(EXAMPLE_ASN, batch_size=51)
            with pytest.raises(ConfigurationError):
                client.network_engineering.get_bgp_prefixes(batch_size=1001)
            with pytest.raises(ConfigurationError):
                client.network_engineering.get_asn_info_full(EXAMPLE_ASN, peers_cap=51)
            with pytest.raises(ConfigurationError):
                client.network_engineering.get_networks_by_cidr(EXAMPLE_ASN, subnets_batch_size=21)
            with pytest.raises(ConfigurationError):
                client.ip_geolocation.get_asn_info("  ")
            with pytest.raises(ConfigurationError):
                client.verification.verify_email("")
            with pytest.raises(ConfigurationError):
                client.request("/graphql/ip-geolocation")
            with pytest.raises(ConfigurationError):
                client.request("https://api-bdc.net/data/ip-geolocation")
        finally:
            client.close()

    def test_request_escape_hatch_returns_raw_json(self):
        result, captured = run(
            "sync",
            {"ip": "example", "zzUnknownFutureField": "kept-by-passthrough"},
            lambda c: c.request("/data/ip-geolocation", {"ip": EXAMPLE_IP}),
        )
        assert result["zzUnknownFutureField"] == "kept-by-passthrough"
        assert captured[0].url.path == "/data/ip-geolocation"
        assert "key" not in captured[0].url.params
        assert captured[0].headers["x-bdc-key"] == "test-key"

    def test_deprecated_alias_warns_and_calls_full(self):
        with pytest.warns(DeprecationWarning, match="get_asn_info_full"):
            result, captured = run(
                "sync",
                {"asn": EXAMPLE_ASN},
                lambda c: c.network_engineering.get_asn_info_extended(EXAMPLE_ASN),
            )
        assert result.asn == EXAMPLE_ASN
        assert captured[0].url.path == "/data/asn-info-full"

    def test_legacy_utc_reference_keyword_warns(self):
        with pytest.warns(DeprecationWarning, match="utc_reference"):
            _result, captured = run(
                "sync",
                {"ianaTimeId": EXAMPLE_TIME_ZONE},
                lambda c: c.ip_geolocation.get_timezone_by_iana_id(
                    EXAMPLE_TIME_ZONE, utc_reference_seconds=0
                ),
            )
        assert captured[0].url.params["utcReference"] == "0"


class TestGraphQl:
    @staticmethod
    def _client(body: str, status_code: int = 200, captured: list | None = None):
        def handler(request: httpx.Request) -> httpx.Response:
            if captured is not None:
                captured.append(request)
            return httpx.Response(status_code, content=body)

        http = httpx.Client(transport=httpx.MockTransport(handler))
        return BigDataCloudClient("test-key", http_client=http, max_retries=0), http

    def test_empty_error_array_does_not_raise(self):
        client, http = self._client(
            json.dumps({"errors": [], "data": {"ipData": {"ip": EXAMPLE_IP}}})
        )
        try:
            data = client.graphql._execute("ip-geolocation", "{ ipData { ip } }")
        finally:
            client.close()
            http.close()
        assert data == {"ipData": {"ip": EXAMPLE_IP}}

    def test_error_without_message_field(self):
        client, http = self._client('{"errors":[{"extensions":{"code":"X"}}]}', 400)
        try:
            with pytest.raises(BigDataCloudGraphQLException) as exc:
                client.graphql._execute("ip-geolocation", "{ ipData { ip } }")
        finally:
            client.close()
            http.close()
        assert "no error message supplied" in str(exc.value)

    def test_multiple_errors_all_messages_surfaced(self):
        client, http = self._client(
            '{"errors":[{"message":"first problem"},{"message":"second problem"}]}', 400
        )
        try:
            with pytest.raises(BigDataCloudGraphQLException) as exc:
                client.graphql._execute("ip-geolocation", "{ bad }")
        finally:
            client.close()
            http.close()
        assert "first problem" in str(exc.value)
        assert "second problem" in str(exc.value)

    def test_non_json_body(self):
        client, http = self._client("<html>502 Bad Gateway</html>", 502)
        try:
            with pytest.raises(BigDataCloudGraphQLException) as exc:
                client.graphql._execute("ip-geolocation", "{ ipData { ip } }")
        finally:
            client.close()
            http.close()
        assert "non-JSON" in str(exc.value)

    def test_http_error_without_errors_array(self):
        client, http = self._client('{"data":null}', 500)
        try:
            with pytest.raises(BigDataCloudGraphQLException):
                client.graphql._execute("ip-geolocation", "{ ipData { ip } }")
        finally:
            client.close()
            http.close()

    def test_header_auth_and_escape_hatch(self):
        captured: list[httpx.Request] = []
        client, http = self._client(
            json.dumps({"data": {"ipData": {"ipAddress": EXAMPLE_IP}}}),
            captured=captured,
        )
        try:
            data = client.graphql("ip-geolocation", '{ ipData(ip: "54.91.86.70") { ipAddress } }')
        finally:
            client.close()
            http.close()
        assert data["ipData"]["ipAddress"] == EXAMPLE_IP
        request = captured[0]
        assert request.method == "POST"
        assert request.url.path == "/graphql/ip-geolocation"
        assert request.headers["x-bdc-key"] == "test-key"
        assert "key" not in request.url.params
        assert SECRET not in str(request.url)

    def test_new_roots_and_hazard_selection_omits_is_anycast(self):
        selection = IpDataQueryBuilder().hazard_report().build()
        assert "isAnycast" not in selection
        assert "securityThreat" in selection
        assert "userRisk" in selection
        assert "risk" in selection
        assert "description" in selection
        assert "isKnownAsTorServer" in selection
        assert "iCloudPrivateRelay" in selection

        captured: list[httpx.Request] = []
        body = json.dumps(
            {
                "data": {
                    "ipV4": {"totalAddresses": 1},
                    "asnInfo": {"asn": EXAMPLE_ASN},
                    "inetnum": {"__typename": "Inetnum"},
                }
            }
        )
        # Each call returns the whole data map; the helper indexes one key.
        client, http = self._client(body, captured=captured)
        try:
            ipv4 = client.graphql.network_engineering.ipv4()
            info = client.graphql.ip_geolocation.asn_info(EXAMPLE_ASN)
            inetnum = client.graphql.network_engineering.inetnum(EXAMPLE_IP)
        finally:
            client.close()
            http.close()
        assert ipv4["totalAddresses"] == 1
        assert info["asn"] == EXAMPLE_ASN
        assert inetnum["__typename"] == "Inetnum"
        assert all(item.url.path.startswith("/graphql/") for item in captured)
        assert all("key" not in item.url.params for item in captured)
        posted = captured[0].read().decode()
        assert "ipV4" in posted
        assert "isAnycast" not in posted

    def test_missing_graphql_field_is_none(self):
        client, http = self._client(json.dumps({"data": {}}))
        try:
            assert client.graphql.network_engineering.ipv4() is None
        finally:
            client.close()
            http.close()
        assert _pick({"data": {}}, "missing") is None
        assert _pick("not-a-dict", "ipV4") is None

    def test_argument_values_are_graphql_variables(self):
        nasty = 'say "hi" {not a field}\nnext'
        captured: list[httpx.Request] = []
        client, http = self._client(
            json.dumps({"data": {"ipData": {"locality": {"city": "Sydney"}}}}),
            captured=captured,
        )
        try:
            client.graphql.ip_geolocation.ip_data(nasty, lambda query: query.locality())
            client.graphql.ip_geolocation.ip_data("plain", lambda query: query.locality())
        finally:
            client.close()
            http.close()
        first = json.loads(captured[0].content)
        second = json.loads(captured[1].content)
        assert first["query"] == second["query"]
        assert nasty not in first["query"]
        assert "{not a field}" not in first["query"]
        assert '"' not in first["query"]
        assert "\n" not in first["query"]
        assert first["variables"]["ip"] == nasty
        assert second["variables"]["ip"] == "plain"
        assert "$ip: String" in first["query"]
        assert "ip: $ip" in first["query"]
        assert "locality" in first["query"]
        assert "isAnycast" not in first["query"]

        async_captured: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            async_captured.append(request)
            return httpx.Response(
                200,
                content=json.dumps({"data": {"ipData": {"locality": {"city": "Sydney"}}}}),
            )

        async def exercise() -> None:
            async_http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
            async_client = AsyncBigDataCloudClient(
                "test-key", http_client=async_http, max_retries=0
            )
            try:
                await async_client.graphql.ip_geolocation.ip_data(
                    nasty, lambda query: query.locality()
                )
            finally:
                await async_client.aclose()

        asyncio.run(exercise())
        posted = json.loads(async_captured[0].content)
        assert posted["query"] == first["query"]
        assert posted["variables"]["ip"] == nasty

    def test_graphql_invalid_key_joins_the_error_family(self):
        client, http = self._client(
            json.dumps(
                {"errors": [{"message": "access denied or your quota limit has been exceeded"}]}
            ),
            500,
        )
        try:
            with pytest.raises(BigDataCloudGraphQLException) as exc:
                client.graphql._execute("ip-geolocation", "{ ipData { ip } }")
        finally:
            client.close()
            http.close()
        assert isinstance(exc.value, BigDataCloudError)
        assert exc.value.kind == "InvalidKey"
        assert exc.value.status_code == 500

    def test_graphql_monthly_quota_is_quota_exceeded(self):
        client, http = self._client(
            json.dumps(
                {
                    "errors": [
                        {
                            "message": (
                                "the maximum allowed amount of monthly api requests has been reached"
                            )
                        }
                    ]
                }
            ),
            403,
        )
        try:
            with pytest.raises(BigDataCloudGraphQLException) as exc:
                client.graphql._execute("ip-geolocation", "{ ipData { ip } }")
        finally:
            client.close()
            http.close()
        assert isinstance(exc.value, BigDataCloudError)
        assert exc.value.kind == "QuotaExceeded"
        assert exc.value.status_code == 403


class TestConfidenceArea:
    def test_null_or_empty_returns_empty(self):
        assert split_into_polygons(None) == []
        assert split_into_polygons([]) == []

    def test_multi_polygon_splits_into_separate_rings(self):
        pts = []
        for poly in range(3):
            base = poly * 10
            pts += [point(base, 0), point(base, 1), point(base + 1, 1), point(base, 0)]
        rings = split_into_polygons(pts)
        assert len(rings) == 3
        assert all(len(ring) == 4 for ring in rings)

    def test_trailing_unclosed_ring_is_not_dropped(self):
        pts = [
            point(0, 0),
            point(0, 1),
            point(1, 1),
            point(0, 0),
            point(5, 5),
            point(5, 6),
            point(6, 6),
        ]
        rings = split_into_polygons(pts)
        assert len(rings) == 2


class TestTransport:
    def test_user_agent_identifies_sdk_and_version(self):
        assert USER_AGENT.startswith("bigdatacloud-python/")
        assert package_version() in USER_AGENT
        assert "Python" in USER_AGENT

    def test_user_agent_header_is_sent(self):
        _result, captured = run(
            "sync", {"ip": "example"}, lambda c: c.ip_geolocation.get(EXAMPLE_IP)
        )
        sent = captured[0].headers.get("user-agent")
        assert sent is not None
        assert sent.startswith("bigdatacloud-python/")
        assert captured[0].headers["accept"] == "application/json"


@pytest.mark.live
@pytest.mark.skipif(
    not os.environ.get("BIGDATACLOUD_API_KEY"),
    reason="Set BIGDATACLOUD_API_KEY to run live integration tests.",
)
class TestLive:
    @pytest.fixture(scope="class")
    def client(self):
        live = BigDataCloudClient.from_environment()
        yield live
        live.close()

    def test_ip_geolocation(self, client):
        geo = client.ip_geolocation.get(EXAMPLE_IP)
        assert geo.ip

    def test_hazard_report_records_is_anycast(self, client):
        report = client.ip_geolocation.get_hazard_report(EXAMPLE_IP)
        # Logged for the owner: confirms whether the example address is anycast.
        print(f"hazardReport.isAnycast={report.is_anycast!r}")
        assert report.is_anycast in (True, False, None)

    def test_reverse_geocode(self, client):
        place = client.reverse_geocoding.reverse_geocode(EXAMPLE_LATITUDE, EXAMPLE_LONGITUDE)
        assert place is not None

    def test_asn_info(self, client):
        asn = client.ip_geolocation.get_asn_info(EXAMPLE_ASN)
        assert asn.asn

    def test_country_info(self, client):
        info = client.ip_geolocation.get_country_info(EXAMPLE_COUNTRY_CODE)
        assert info.iso_alpha2
