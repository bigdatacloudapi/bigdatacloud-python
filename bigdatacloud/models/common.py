"""Shared response objects. Every documented field is optional.

A missing boolean or number stays ``None``. Unknown keys are kept on ``extra``,
and ``raw`` is the parsed JSON object they came from.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Model:
    """Base for every typed response object."""

    raw: dict[str, Any] = field(default_factory=dict, repr=False, compare=False)
    extra: dict[str, Any] = field(default_factory=dict, repr=False, compare=False)


@dataclass
class Language(Model):
    """An ISO administrative language associated with a country."""

    iso_alpha3: str | None = None
    """ISO 639-3 three-letter language code (for example 'eng')."""
    iso_alpha2: str | None = None
    """ISO 639-1 two-letter language code (for example 'en')."""
    iso_name: str | None = None
    """English name of the language as defined by ISO."""
    native_name: str | None = None
    """The language's own name written in that language."""


@dataclass
class Currency(Model):
    """Currency information as defined by ISO 4217."""

    numeric_code: int | None = None
    """ISO 4217 numeric currency code (for example 36 for AUD)."""
    code: str | None = None
    """ISO 4217 alphabetic code (for example 'AUD')."""
    name: str | None = None
    """English name of the currency."""
    minor_units: int | None = None
    """Number of minor units (decimal places) for the currency."""


@dataclass
class WorldBankRegion(Model):
    """A World Bank classification node (region or income level)."""

    id: str | None = None
    iso2_code: str | None = None
    value: str | None = None


@dataclass
class Country(Model):
    """Country information, including ISO codes, currency, and World Bank classification."""

    iso_alpha2: str | None = None
    iso_alpha3: str | None = None
    m49_code: int | None = None
    name: str | None = None
    iso_name: str | None = None
    iso_name_full: str | None = None
    iso_admin_languages: list[Language] | None = None
    un_region: str | None = None
    currency: Currency | None = None
    wb_region: WorldBankRegion | None = None
    wb_income_level: WorldBankRegion | None = None
    calling_code: str | None = None
    country_flag_emoji: str | None = None
    wikidata_id: str | None = None
    geoname_id: int | None = None
    is_independent: bool | None = None


@dataclass
class Fips(Model):
    """United States FIPS place codes, when the location is in the US."""

    state: str | None = None
    county: str | None = None
    county_subdivision: str | None = None
    place: str | None = None


@dataclass
class LocalityItem(Model):
    """One entry in a locality hierarchy."""

    name: str | None = None
    description: str | None = None
    iso_name: str | None = None
    order: int | None = None
    admin_level: int | None = None
    iso_code: str | None = None
    wikidata_id: str | None = None
    geoname_id: int | None = None
    china_admin_code: str | None = None


@dataclass
class LocalityInfo(Model):
    """Administrative and informative locality hierarchies."""

    administrative: list[LocalityItem] | None = None
    informative: list[LocalityItem] | None = None


@dataclass
class TimeZone(Model):
    """Time zone information, including the effective offset and local time."""

    iana_time_id: str | None = None
    display_name: str | None = None
    effective_time_zone_full: str | None = None
    effective_time_zone_short: str | None = None
    utc_offset_seconds: int | None = None
    utc_offset: str | None = None
    is_daylight_saving_time: bool | None = None
    local_time: str | None = None
    utc_time: str | None = None


@dataclass
class GeoPoint(Model):
    """A latitude/longitude coordinate. Missing coordinates stay ``None``."""

    latitude: float | None = None
    longitude: float | None = None


@dataclass
class Carrier(Model):
    """An autonomous system that announces a network, or a short peer record.

    Peer and via-carrier objects leave the fields they do not return as ``None``.
    """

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
class Network(Model):
    """Network information for an IP address, including the BGP prefix and carriers."""

    registry: str | None = None
    registry_status: str | None = None
    registered_country: str | None = None
    registered_country_name: str | None = None
    organisation: str | None = None
    is_reachable_globally: bool | None = None
    is_bogon: bool | None = None
    bgp_prefix: str | None = None
    bgp_prefix_network_address: str | None = None
    bgp_prefix_last_address: str | None = None
    total_addresses: int | None = None
    carriers: list[Carrier] | None = None
    via_carriers: list[Carrier] | None = None


@dataclass
class Location(Model):
    """Geolocation of an IP address: place, coordinates, time zone, and locality."""

    principal_subdivision: str | None = None
    iso_principal_subdivision: str | None = None
    iso_principal_subdivision_code: str | None = None
    continent: str | None = None
    continent_code: str | None = None
    city: str | None = None
    locality_name: str | None = None
    postcode: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    plus_code: str | None = None
    fips: Fips | None = None
    csd_code: str | None = None
    time_zone: TimeZone | None = None
    locality_info: LocalityInfo | None = None
