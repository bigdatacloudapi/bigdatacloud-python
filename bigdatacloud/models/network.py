"""Network engineering responses, plus the IP-geolocation endpoints that share them."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .common import Carrier, Country, GeoPoint, Model, Network


@dataclass
class UserRiskResponse(Model):
    """Risk assessment for an IP address."""

    risk: str | None = None
    description: str | None = None


@dataclass
class AsnSummary(Model):
    """Fields shared by the ASN information responses."""

    asn: str | None = None
    asn_numeric: int | None = None
    organisation: str | None = None
    name: str | None = None
    registry: str | None = None
    registered_country: str | None = None
    registered_country_name: str | None = None
    registration_date: str | None = None
    registration_last_change: str | None = None
    total_ipv4_addresses: int | None = None
    total_ipv4_prefixes: int | None = None
    total_ipv4_bogon_prefixes: int | None = None
    total_ipv6_prefixes: int | None = None
    total_ipv6_bogon_prefixes: int | None = None
    rank: int | None = None
    rank_text: str | None = None


@dataclass
class AsnInfoShortResponse(AsnSummary):
    """Short ASN information, without peer lists."""

    pass


@dataclass
class AsnInfoResponse(AsnSummary):
    """Extended ASN information, including peers, transit, and service area."""

    total_receiving_from: int | None = None
    receiving_from: list[Carrier] | None = None
    total_transit_to: int | None = None
    transit_to: list[Carrier] | None = None
    confidence_area: list[GeoPoint] | None = None


@dataclass
class AsnPeersResponse(AsnSummary):
    """One page of upstream providers for an ASN."""

    total_receiving_from: int | None = None
    receiving_from: list[Carrier] | None = None


@dataclass
class AsnTransitResponse(AsnSummary):
    """One page of downstream peers for an ASN."""

    total_transit_to: int | None = None
    transit_to: list[Carrier] | None = None


@dataclass
class AsnRankEntry(Model):
    """One ASN in the rank list."""

    asn: str | None = None
    asn_numeric: int | None = None
    organisation: str | None = None
    name: str | None = None
    registry: str | None = None
    registered_country: str | None = None
    registered_country_name: str | None = None
    total_ipv4_addresses: int | None = None
    rank: int | None = None
    rank_text: str | None = None


@dataclass
class AsnRankListResponse(Model):
    """One page of ASNs ranked by announced IPv4 space."""

    total: int | None = None
    offset: int | None = None
    batch: int | None = None
    asns: list[AsnRankEntry] | None = None


@dataclass
class BgpPrefix(Model):
    """One BGP prefix."""

    bgp_prefix: str | None = None
    bgp_prefix_network_address: str | None = None
    bgp_prefix_last_address: str | None = None
    registry_status: str | None = None
    is_bogon: bool | None = None
    is_announced: bool | None = None
    carriers: list[Carrier] | None = None


@dataclass
class PrefixesListResponse(Model):
    """One page of BGP prefixes."""

    total: int | None = None
    offset: int | None = None
    batch: int | None = None
    prefixes: list[BgpPrefix] | None = None


@dataclass
class SubnetRange(Model):
    """A registered block inside an announced network."""

    start_address: str | None = None
    end_address: str | None = None
    organisation: str | None = None
    registered_country: str | None = None
    registered_country_name: str | None = None


@dataclass
class CidrNetwork(Network):
    """The single announced network object on a CIDR lookup, when present."""

    total_subnets: int | None = None
    subnets: list[SubnetRange] | None = None


@dataclass
class CidrTreeNode(Network):
    """One row of the ``networks`` array on a CIDR lookup.

    ``subnets`` is not populated by the API today. Values are kept as returned
    rather than forced into a shape.
    """

    cidr: str | None = None
    type: str | None = None
    deep_count: int | None = None
    total_announced: int | None = None
    size: int | None = None
    bogons_count: int | None = None
    subnets: list[Any] | None = None
    total_subnets: int | None = None


@dataclass
class NetworkByCidrResponse(Model):
    """Networks announced inside a CIDR range."""

    cidr: str | None = None
    parent: str | None = None
    networks: list[CidrTreeNode] | None = None
    network: CidrNetwork | None = None


@dataclass
class NetworkByIpResponse(Network):
    """Network information looked up by IP address."""

    ip: str | None = None


@dataclass
class CountryByIpResponse(Model):
    """Country information geolocated from an IP address."""

    ip: str | None = None
    locality_language_requested: str | None = None
    is_reachable_globally: bool | None = None
    country: Country | None = None
    last_updated: str | None = None


@dataclass
class TorExitNode(Model):
    """One geolocated Tor exit node."""

    ip: str | None = None
    country_name: str | None = None
    country_code: str | None = None
    carriers: list[Carrier] | None = None


@dataclass
class TorExitNodesResponse(Model):
    """One page of Tor exit nodes."""

    total: int | None = None
    offset: int | None = None
    batch: int | None = None
    nodes: list[TorExitNode] | None = None


@dataclass
class AddressSpaceRir(Model):
    """Address-space totals for one regional internet registry."""

    name: str | None = None
    total_addresses: int | None = None
    total_announced: int | None = None
    total_bogon: int | None = None


@dataclass
class AddressSpaceDistribution(Model):
    """One slice of the IPv4 address-space distribution."""

    name: str | None = None
    total_addresses: int | None = None
    total_announced: int | None = None
    total_bogon: int | None = None
    rirs: list[AddressSpaceRir] | None = None


@dataclass
class AddressSpaceStatsIpv4Response(Model):
    """IPv4 address-space monitoring totals."""

    total_addresses: int | None = None
    total_announced: int | None = None
    total_bogon: int | None = None
    distribution: list[AddressSpaceDistribution] | None = None
    updated: str | None = None
    bgp_data_time_stamp: str | None = None
    registry_data_time_stamp: str | None = None
