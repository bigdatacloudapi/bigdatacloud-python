"""Mocked coverage for all 26 keyed endpoints, sync and async."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from bigdatacloud._deserialise import to_snake
from bigdatacloud._example import (
    EXAMPLE_ASN,
    EXAMPLE_CIDR,
    EXAMPLE_COUNTRY_CODE,
    EXAMPLE_EMAIL,
    EXAMPLE_IP,
    EXAMPLE_LATITUDE,
    EXAMPLE_LONGITUDE,
    EXAMPLE_PHONE,
    EXAMPLE_PHONE_BY_IP,
    EXAMPLE_PHONE_COUNTRY,
    EXAMPLE_TIME_ZONE,
    EXAMPLE_USER_AGENT,
)
from tests.conftest import run

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((ROOT / "endpoints.json").read_text(encoding="utf-8"))
FIELDS = {endpoint["id"]: endpoint["responseFields"] for endpoint in MANIFEST["restEndpoints"]}


def _fixture(endpoint_id: str) -> dict:
    return json.loads(
        (ROOT / "tests" / "fixtures" / f"{endpoint_id}.json").read_text(encoding="utf-8")
    )


def _walk(obj: object, fields: list[dict]) -> None:
    assert obj is not None
    for field in fields:
        name = to_snake(field["name"])
        assert hasattr(obj, name), name
        value = getattr(obj, name)
        children = field.get("fields") or []
        if not children:
            assert value is not None, name
            continue
        if str(field["type"]).startswith("array"):
            assert isinstance(value, list) and value, name
            item = value[0]
            if isinstance(item, str):
                continue
            _walk(item, children)
        else:
            _walk(value, children)


# (endpoint id, caller, expected query params)
CASES = [
    (
        "asn-info",
        lambda c: c.ip_geolocation.get_asn_info(EXAMPLE_ASN, "en"),
        {"asn": EXAMPLE_ASN, "localityLanguage": "en"},
    ),
    (
        "country-by-ip",
        lambda c: c.ip_geolocation.get_country_by_ip(EXAMPLE_IP, "en"),
        {"ip": EXAMPLE_IP, "localityLanguage": "en"},
    ),
    (
        "country-info",
        lambda c: c.ip_geolocation.get_country_info(EXAMPLE_COUNTRY_CODE, "en"),
        {"code": EXAMPLE_COUNTRY_CODE, "localityLanguage": "en"},
    ),
    ("hazard-report", lambda c: c.ip_geolocation.get_hazard_report(EXAMPLE_IP), {"ip": EXAMPLE_IP}),
    (
        "ip-geolocation",
        lambda c: c.ip_geolocation.get(EXAMPLE_IP, "en"),
        {"ip": EXAMPLE_IP, "localityLanguage": "en"},
    ),
    (
        "ip-geolocation-full",
        lambda c: c.ip_geolocation.get_full(EXAMPLE_IP, "en"),
        {"ip": EXAMPLE_IP, "localityLanguage": "en"},
    ),
    (
        "ip-geolocation-with-confidence",
        lambda c: c.ip_geolocation.get_with_confidence_area(EXAMPLE_IP, "en"),
        {"ip": EXAMPLE_IP, "localityLanguage": "en"},
    ),
    (
        "network-by-ip",
        lambda c: c.ip_geolocation.get_network_by_ip(EXAMPLE_IP, "en"),
        {"ip": EXAMPLE_IP, "localityLanguage": "en"},
    ),
    (
        "timezone-by-ip",
        lambda c: c.ip_geolocation.get_timezone_by_ip(EXAMPLE_IP, 0),
        {"ip": EXAMPLE_IP, "utcReference": 0},
    ),
    (
        "timezone-info",
        lambda c: c.ip_geolocation.get_timezone_by_iana_id(EXAMPLE_TIME_ZONE, 0),
        {"timeZoneId": EXAMPLE_TIME_ZONE, "utcReference": 0},
    ),
    (
        "user-agent-info",
        lambda c: c.ip_geolocation.parse_user_agent(EXAMPLE_USER_AGENT),
        {"userAgentRaw": EXAMPLE_USER_AGENT},
    ),
    ("user-risk", lambda c: c.ip_geolocation.get_user_risk(EXAMPLE_IP), {"ip": EXAMPLE_IP}),
    (
        "asn-info-full",
        lambda c: c.network_engineering.get_asn_info_full(EXAMPLE_ASN, "en", peers_cap=10),
        {"asn": EXAMPLE_ASN, "localityLanguage": "en", "peersCap": 10},
    ),
    (
        "asn-info-receiving-from",
        lambda c: c.network_engineering.get_receiving_from(EXAMPLE_ASN, 10, 0, "en"),
        {"asn": EXAMPLE_ASN, "batchSize": 10, "offset": 0, "localityLanguage": "en"},
    ),
    (
        "asn-info-transit-to",
        lambda c: c.network_engineering.get_transit_to(EXAMPLE_ASN, 10, 0, "en"),
        {"asn": EXAMPLE_ASN, "batchSize": 10, "offset": 0, "localityLanguage": "en"},
    ),
    (
        "asn-rank-list",
        lambda c: c.network_engineering.get_asn_rank_list(
            10, 0, sort="rank", order="asc", locality_language="en"
        ),
        {"batchSize": 10, "offset": 0, "sort": "rank", "order": "asc", "localityLanguage": "en"},
    ),
    (
        "prefixes-list",
        lambda c: c.network_engineering.get_bgp_prefixes(
            EXAMPLE_ASN,
            True,
            10,
            0,
            bogons_only=False,
            sort="bgpPrefix",
            order="asc",
            locality_language="en",
        ),
        {
            "asn": EXAMPLE_ASN,
            "isv4": True,
            "bogonsOnly": False,
            "batchSize": 10,
            "offset": 0,
            "sort": "bgpPrefix",
            "order": "asc",
            "localityLanguage": "en",
        },
    ),
    (
        "address-space-stats-ipv4",
        lambda c: c.network_engineering.get_address_space_stats_ipv4(),
        {},
    ),
    (
        "network-by-cidr",
        lambda c: c.network_engineering.get_networks_by_cidr(
            EXAMPLE_CIDR, "en", depth_limit=1, subnets_batch_size=20, subnets_offset=0
        ),
        {
            "cidr": EXAMPLE_CIDR,
            "localityLanguage": "en",
            "depthLimit": 1,
            "subnetsBatchSize": 20,
            "subnetsOffset": 0,
        },
    ),
    (
        "tor-exit-nodes-list",
        lambda c: c.network_engineering.get_tor_exit_nodes(
            10, 0, sort="ip", order="asc", locality_language="en"
        ),
        {"batchSize": 10, "offset": 0, "sort": "ip", "order": "asc", "localityLanguage": "en"},
    ),
    (
        "email-verify",
        lambda c: c.verification.verify_email(EXAMPLE_EMAIL),
        {"emailAddress": EXAMPLE_EMAIL},
    ),
    (
        "phone-number-validate",
        lambda c: c.verification.validate_phone(EXAMPLE_PHONE, EXAMPLE_PHONE_COUNTRY, "en"),
        {"number": EXAMPLE_PHONE, "countryCode": EXAMPLE_PHONE_COUNTRY, "localityLanguage": "en"},
    ),
    (
        "phone-number-validate-by-ip",
        lambda c: c.verification.validate_phone_by_ip(EXAMPLE_PHONE_BY_IP, EXAMPLE_IP, "en"),
        {"number": EXAMPLE_PHONE_BY_IP, "ip": EXAMPLE_IP, "localityLanguage": "en"},
    ),
    (
        "reverse-geocode",
        lambda c: c.reverse_geocoding.reverse_geocode(EXAMPLE_LATITUDE, EXAMPLE_LONGITUDE, "en"),
        {"latitude": EXAMPLE_LATITUDE, "longitude": EXAMPLE_LONGITUDE, "localityLanguage": "en"},
    ),
    (
        "reverse-geocode-with-timezone",
        lambda c: c.reverse_geocoding.reverse_geocode_with_timezone(
            EXAMPLE_LATITUDE, EXAMPLE_LONGITUDE, "en"
        ),
        {"latitude": EXAMPLE_LATITUDE, "longitude": EXAMPLE_LONGITUDE, "localityLanguage": "en"},
    ),
    (
        "timezone-by-location",
        lambda c: c.reverse_geocoding.get_timezone_by_location(
            EXAMPLE_LATITUDE, EXAMPLE_LONGITUDE, 0
        ),
        {"latitude": EXAMPLE_LATITUDE, "longitude": EXAMPLE_LONGITUDE, "utcReference": 0},
    ),
]


def _expected_wire(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("endpoint_id,call,expected", CASES, ids=[case[0] for case in CASES])
def test_endpoint_round_trip(mode, endpoint_id, call, expected):
    payload = _fixture(endpoint_id)
    result, captured = run(mode, payload, call)
    assert len(captured) == 1
    request = captured[0]
    assert request.method == "GET"
    assert request.url.path == f"/data/{endpoint_id}"
    assert request.headers["x-bdc-key"] == "test-key"
    assert "key" not in request.url.params
    assert dict(request.url.params) == {
        key: _expected_wire(value) for key, value in expected.items()
    }
    _walk(result, FIELDS[endpoint_id])
    assert result.extra["zzUnknownFutureField"] == "kept-by-passthrough"
    assert result.raw["zzUnknownFutureField"] == "kept-by-passthrough"
    assert "zzUnknownFutureField" not in {to_snake(field["name"]) for field in FIELDS[endpoint_id]}


@pytest.mark.parametrize("mode", ["sync", "async"])
def test_unset_optional_params_are_omitted(mode):
    _result, captured = run(mode, {"ip": "example"}, lambda c: c.ip_geolocation.get())
    params = captured[0].url.params
    assert "ip" not in params
    assert "localityLanguage" not in params
    assert "key" not in params


@pytest.mark.parametrize("mode", ["sync", "async"])
def test_required_paging_defaults(mode):
    _result, captured = run(
        mode,
        {"asn": EXAMPLE_ASN},
        lambda c: c.network_engineering.get_receiving_from(EXAMPLE_ASN),
    )
    params = dict(captured[0].url.params)
    assert params["batchSize"] == "10"
    assert params["offset"] == "0"
    assert "localityLanguage" not in params


@pytest.mark.parametrize("mode", ["sync", "async"])
def test_optional_paging_is_omitted_until_set(mode):
    _result, captured = run(mode, {"total": 0}, lambda c: c.network_engineering.get_bgp_prefixes())
    params = captured[0].url.params
    assert "isv4" not in params
    assert "batchSize" not in params
    assert "bogonsOnly" not in params
    assert "asn" not in params
