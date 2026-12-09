"""Time zone and country-info responses."""

from __future__ import annotations

from dataclasses import dataclass

from .common import Country, TimeZone


@dataclass
class TimezoneResponse(TimeZone):
    """Time zone response from any of the time zone endpoints."""


@dataclass
class CountryInfoResponse(Country):
    """Country information looked up by ISO code."""
