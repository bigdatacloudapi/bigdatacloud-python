"""
Test suite for the BigDataCloud Python SDK.

Mirrors the canonical suite in bigdatacloud-dotnet:
  - construction / validation
  - REST parsing
  - REST error handling (status, body, api_description)
  - GraphQL error handling (the defect class found in 1.0.1)
  - confidence-area multi-polygon splitting
  - transport headers (User-Agent)
  - API key never leaked into errors

Run:  pytest -q
Live tests run only when BIGDATACLOUD_API_KEY is set.
"""
from __future__ import annotations

import json
import os

import httpx
import pytest

from bigdatacloud.client import (
    USER_AGENT,
    BigDataCloudClient,
    BigDataCloudException,
    _describe_error,
)
from bigdatacloud.confidence_area import split_into_polygons
from bigdatacloud.graphql.client import BigDataCloudGraphQLException
from bigdatacloud.models.common import GeoPoint


# ── Helpers ──────────────────────────────────────────────────────────────────

def client_returning(payload, status_code: int = 200, capture: dict | None = None):
    """Build a client whose transport always returns the given payload."""
    body = payload if isinstance(payload, str) else json.dumps(payload)

    def handler(request: httpx.Request) -> httpx.Response:
        if capture is not None:
            capture["request"] = request
        return httpx.Response(
            status_code,
            content=body,
            headers={"Content-Type": "application/json"},
        )

    transport = httpx.MockTransport(handler)
    http = httpx.Client(
        base_url="https://api-bdc.net/data/",
        transport=transport,
        headers={"Accept": "application/json", "User-Agent": USER_AGENT},
    )
    return BigDataCloudClient("test-key", http_client=http)


def point(lat: float, lng: float) -> GeoPoint:
    return GeoPoint(latitude=lat, longitude=lng)


# ── Construction ─────────────────────────────────────────────────────────────

class TestConstruction:
    def test_empty_api_key_raises(self):
        with pytest.raises(ValueError):
            BigDataCloudClient("")

    def test_whitespace_api_key_raises(self):
        with pytest.raises(ValueError):
            BigDataCloudClient("   ")

    def test_valid_api_key_succeeds(self):
        c = BigDataCloudClient("test-key")
        assert c.ip_geolocation is not None
        assert c.reverse_geocoding is not None
        assert c.verification is not None
        assert c.network_engineering is not None
        assert c.graphql is not None

    def test_from_environment_without_key_raises(self, monkeypatch):
        monkeypatch.delenv("BIGDATACLOUD_API_KEY", raising=False)
        with pytest.raises(EnvironmentError):
            BigDataCloudClient.from_environment()


# ── REST parsing ─────────────────────────────────────────────────────────────

class TestRestParsing:
    def test_ip_geolocation_get_parses_response(self):
        c = client_returning({
            "ip": "1.1.1.1",
            "country": {"isoAlpha2": "AU", "name": "Australia"},
        })
        geo = c.ip_geolocation.get("1.1.1.1")
        assert geo.ip == "1.1.1.1"
        assert geo.country.name == "Australia"


# ── REST error handling ──────────────────────────────────────────────────────

class TestRestErrors:
    def test_error_response_exposes_description_and_body(self):
        c = client_returning(
            {"status": 403, "description": "access denied or your quota limit has been exceeded"},
            status_code=403,
        )
        with pytest.raises(BigDataCloudException) as exc:
            c.ip_geolocation.get("1.1.1.1")

        err = exc.value
        assert err.status_code == 403
        assert err.response_body  # must not be empty
        assert err.api_description == "access denied or your quota limit has been exceeded"
        assert "quota limit" in str(err)

    def test_non_json_error_body_still_raises_cleanly(self):
        c = client_returning("<html>500</html>", status_code=500)
        with pytest.raises(BigDataCloudException) as exc:
            c.ip_geolocation.get("1.1.1.1")
        assert exc.value.status_code == 500
        assert exc.value.api_description is None

    def test_describe_error_parses_description(self):
        message, description = _describe_error(
            403, "ip-geolocation",
            '{"status":403,"description":"access denied"}',
        )
        assert description == "access denied"
        assert "access denied" in message

    def test_describe_error_tolerates_garbage(self):
        message, description = _describe_error(500, "x", "not json at all")
        assert description is None
        assert "500" in message

    def test_api_key_never_appears_in_error(self):
        secret = "super-secret-key-value"

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(403, content='{"status":403,"description":"denied"}')

        http = httpx.Client(
            base_url="https://api-bdc.net/data/",
            transport=httpx.MockTransport(handler),
        )
        c = BigDataCloudClient(secret, http_client=http)
        with pytest.raises(BigDataCloudException) as exc:
            c.ip_geolocation.get("1.1.1.1")

        assert secret not in str(exc.value)
        assert secret not in (exc.value.response_body or "")


# ── GraphQL error handling (regression: defects found in 1.0.1) ───────────────

class TestGraphQlErrors:
    @staticmethod
    def _graphql_client(body: str, status_code: int = 200):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(status_code, content=body)

        http = httpx.Client(
            base_url="https://api-bdc.net/",
            transport=httpx.MockTransport(handler),
        )
        c = BigDataCloudClient("test-key")
        c.graphql._http = http
        return c.graphql

    def test_empty_error_array_does_not_raise_index_error(self):
        gql = self._graphql_client('{"errors":[],"data":{"ipData":{"ip":"1.1.1.1"}}}')
        data = gql._execute("ip-geolocation", "{ ipData { ip } }")
        assert data == {"ipData": {"ip": "1.1.1.1"}}

    def test_error_without_message_field_raises_typed_exception(self):
        gql = self._graphql_client('{"errors":[{"extensions":{"code":"X"}}]}', 400)
        with pytest.raises(BigDataCloudGraphQLException) as exc:
            gql._execute("ip-geolocation", "{ ipData { ip } }")
        assert "no error message supplied" in str(exc.value)

    def test_multiple_errors_all_messages_surfaced(self):
        gql = self._graphql_client(
            '{"errors":[{"message":"first problem"},{"message":"second problem"}]}', 400)
        with pytest.raises(BigDataCloudGraphQLException) as exc:
            gql._execute("ip-geolocation", "{ bad }")
        assert "first problem" in str(exc.value)
        assert "second problem" in str(exc.value)

    def test_non_json_body_raises_typed_exception(self):
        gql = self._graphql_client("<html>502 Bad Gateway</html>", 502)
        with pytest.raises(BigDataCloudGraphQLException) as exc:
            gql._execute("ip-geolocation", "{ ipData { ip } }")
        assert "non-JSON" in str(exc.value)

    def test_http_error_without_errors_array_raises(self):
        gql = self._graphql_client('{"data":null}', 500)
        with pytest.raises(BigDataCloudGraphQLException):
            gql._execute("ip-geolocation", "{ ipData { ip } }")


# ── Confidence area ──────────────────────────────────────────────────────────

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
        assert all(len(r) == 4 for r in rings)

    def test_trailing_unclosed_ring_is_not_dropped(self):
        pts = [
            point(0, 0), point(0, 1), point(1, 1), point(0, 0),  # closed
            point(5, 5), point(5, 6), point(6, 6),               # unclosed
        ]
        rings = split_into_polygons(pts)
        assert len(rings) == 2, "trailing unclosed ring must not be silently dropped"


# ── Transport ────────────────────────────────────────────────────────────────

class TestTransport:
    def test_user_agent_identifies_sdk_and_version(self):
        assert USER_AGENT.startswith("bigdatacloud-python/")
        assert "Python" in USER_AGENT

    def test_user_agent_header_is_sent(self):
        capture: dict = {}
        c = client_returning({"ip": "1.1.1.1"}, capture=capture)
        c.ip_geolocation.get("1.1.1.1")
        sent = capture["request"].headers.get("user-agent")
        assert sent is not None
        assert sent.startswith("bigdatacloud-python/")

    def test_api_key_is_sent_as_query_param(self):
        capture: dict = {}
        c = client_returning({"ip": "1.1.1.1"}, capture=capture)
        c.ip_geolocation.get("1.1.1.1")
        assert "key=test-key" in str(capture["request"].url)


# ── Live integration (skipped without a key) ─────────────────────────────────

live = pytest.mark.skipif(
    not os.environ.get("BIGDATACLOUD_API_KEY"),
    reason="Set BIGDATACLOUD_API_KEY to run live integration tests.",
)


@live
class TestLive:
    @pytest.fixture(scope="class")
    def client(self):
        return BigDataCloudClient.from_environment()

    def test_ip_geolocation_endpoints(self, client):
        geo = client.ip_geolocation.get("1.1.1.1")
        assert geo.ip == "1.1.1.1"
        assert client.ip_geolocation.get_full("1.1.1.1").ip == "1.1.1.1"
        assert client.ip_geolocation.get_with_confidence_area("1.1.1.1").ip == "1.1.1.1"

    def test_confidence_area_splits_real_payload(self, client):
        full = client.ip_geolocation.get_full("1.1.1.1")
        rings = split_into_polygons(full.confidence_area)
        assert len(rings) >= 1
        for ring in rings:
            assert ring[0].latitude == pytest.approx(ring[-1].latitude, abs=1e-5)
            assert ring[0].longitude == pytest.approx(ring[-1].longitude, abs=1e-5)

    def test_reverse_geocoding(self, client):
        res = client.reverse_geocoding.reverse_geocode(-33.8688, 151.2093)
        assert res is not None

    def test_invalid_key_surfaces_api_description(self):
        bad = BigDataCloudClient("INVALID")
        with pytest.raises(BigDataCloudException) as exc:
            bad.ip_geolocation.get("1.1.1.1")
        assert exc.value.status_code == 403
        assert exc.value.api_description
