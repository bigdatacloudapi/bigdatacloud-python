"""Reverse geocoding responses."""

from __future__ import annotations

from dataclasses import dataclass

from .common import Fips, LocalityInfo, LocalityItem, Model, TimeZone

__all__ = [
    "LocalityItem",
    "LocalityInfo",
    "ReverseGeocodeResponse",
    "ReverseGeocodeWithTimezoneResponse",
]


@dataclass
class ReverseGeocodeResponse(Model):
    """Locality for a latitude and longitude."""

    latitude: float | None = None
    longitude: float | None = None
    locality_language_requested: str | None = None
    continent: str | None = None
    continent_code: str | None = None
    country_name: str | None = None
    country_code: str | None = None
    principal_subdivision: str | None = None
    principal_subdivision_code: str | None = None
    city: str | None = None
    locality: str | None = None
    postcode: str | None = None
    plus_code: str | None = None
    fips: Fips | None = None
    csd_code: str | None = None
    locality_info: LocalityInfo | None = None


@dataclass
class ReverseGeocodeWithTimezoneResponse(ReverseGeocodeResponse):
    """Reverse geocode result plus the time zone at that point."""

    time_zone: TimeZone | None = None
