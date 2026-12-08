"""IPv6 address counts are 128-bit integers and must survive decoding exactly."""

from __future__ import annotations

import json
from pathlib import Path

from bigdatacloud._deserialise import from_dict
from bigdatacloud.models.ip_geolocation import IpGeolocationWithConfidenceAreaResponse
from bigdatacloud.models.network import NetworkByCidrResponse

ROOT = Path(__file__).resolve().parent / "fixtures"
CONFIDENCE_TOTAL = 4835703278458516698824704
CIDR_TOTAL = 39614081257132168796771975168


def test_ipv6_confidence_total_addresses_is_exact():
    payload = json.loads((ROOT / "ipv6-with-confidence.json").read_text(encoding="utf-8"))
    decoded = from_dict(IpGeolocationWithConfidenceAreaResponse, payload)
    assert decoded is not None
    assert decoded.network is not None
    assert decoded.network.total_addresses == CONFIDENCE_TOTAL
    assert type(decoded.network.total_addresses) is int
    assert decoded.ip == "2001:db8:4860::8888"


def test_ipv6_network_by_cidr_counts_are_exact():
    payload = json.loads((ROOT / "ipv6-network-by-cidr.json").read_text(encoding="utf-8"))
    decoded = from_dict(NetworkByCidrResponse, payload)
    assert decoded is not None
    assert decoded.networks is not None
    first, second = decoded.networks
    assert first.total_announced == CIDR_TOTAL
    assert first.size == CIDR_TOTAL
    assert type(first.total_announced) is int
    assert type(first.size) is int
    assert second.total_addresses == CIDR_TOTAL
    assert type(second.total_addresses) is int
