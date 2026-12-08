"""Phone and email verification responses."""

from __future__ import annotations

from dataclasses import dataclass

from .common import Country, Model


@dataclass
class PhoneValidationResponse(Model):
    """Result of validating a phone number."""

    is_valid: bool | None = None
    e164_format: str | None = None
    international_format: str | None = None
    national_format: str | None = None
    location: str | None = None
    line_type: str | None = None
    country: Country | None = None


@dataclass
class PhoneValidationByIpResponse(PhoneValidationResponse):
    """Phone validation that used an IP address for country detection."""


@dataclass
class EmailVerificationResponse(Model):
    """Result of verifying an email address."""

    input_data: str | None = None
    is_valid: bool | None = None
    is_syntax_valid: bool | None = None
    is_mail_server_defined: bool | None = None
    is_known_spammer_domain: bool | None = None
    is_disposable: bool | None = None
