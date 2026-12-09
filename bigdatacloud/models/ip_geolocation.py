"""IP geolocation responses, including confidence area and hazard report."""

from __future__ import annotations

from dataclasses import dataclass

from .common import Country, GeoPoint, Location, Model, Network


@dataclass
class HazardReport(Model):
    """Hazard and threat flags for an IP address.

    Every flag is nullable. ``is_anycast`` is part of the live hazard report.
    """

    is_known_as_tor_server: bool | None = None
    is_known_as_vpn: bool | None = None
    is_known_as_proxy: bool | None = None
    is_spamhaus_drop: bool | None = None
    is_spamhaus_edrop: bool | None = None
    is_spamhaus_asn_drop: bool | None = None
    is_blacklisted_uceprotect: bool | None = None
    is_blacklisted_blocklist_de: bool | None = None
    is_known_as_mail_server: bool | None = None
    mail_server_domain: str | None = None
    is_known_as_public_router: bool | None = None
    is_bogon: bool | None = None
    is_unreachable: bool | None = None
    hosting_likelihood: int | None = None
    """Likelihood from 0 to 10 that the address is in a hosting network."""
    is_hosting_asn: bool | None = None
    is_cellular: bool | None = None
    i_cloud_private_relay: bool | None = None
    is_anycast: bool | None = None


# Standalone hazard-report responses use the same object.
HazardReportResponse = HazardReport


@dataclass
class IpGeolocationResponse(Model):
    """Response from IP Geolocation."""

    ip: str | None = None
    locality_language_requested: str | None = None
    is_reachable_globally: bool | None = None
    country: Country | None = None
    location: Location | None = None
    network: Network | None = None
    last_updated: str | None = None


@dataclass
class IpGeolocationWithConfidenceAreaResponse(IpGeolocationResponse):
    """IP Geolocation plus confidence and the confidence-area polygon."""

    confidence: str | None = None
    confidence_area: list[GeoPoint] | None = None
    """Flat list of one or more closed polygons. Use ``split_into_polygons``."""
    deployment_extent_km: int | None = None


@dataclass
class IpGeolocationFullResponse(IpGeolocationWithConfidenceAreaResponse):
    """IP Geolocation plus confidence area, security summary, and hazard report."""

    security_threat: str | None = None
    hazard_report: HazardReport | None = None


#: Previous name for the geolocation network object.
IpNetwork = Network
