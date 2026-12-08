"""GraphQL client. The key is sent on ``x-bdc-key``, never in the URL."""

from __future__ import annotations

import inspect
import json
import re
from collections.abc import Callable
from typing import Any
from urllib.parse import urlsplit

from ..errors import ConfigurationError, redact
from .builders import AsnInfoFullQueryBuilder, IpDataQueryBuilder, LocationDataQueryBuilder

_SCHEMA = re.compile(r"^[a-z0-9-]+$")


class BigDataCloudGraphQLException(Exception):
    """Raised when a GraphQL response contains errors or is not JSON."""

    def __init__(self, message: str, errors: list):
        super().__init__(message)
        self.errors = errors


def interpret_graphql(status: int, text: str, schema: str, secret: str = "") -> dict[str, Any]:
    """Turn a GraphQL HTTP response into the ``data`` object."""
    try:
        data = json.loads(text) if text else None
    except ValueError as exc:
        raise BigDataCloudGraphQLException(
            redact(
                secret,
                f"BigDataCloud GraphQL returned a non-JSON response from "
                f"'{schema}' (HTTP {status}).",
            ),
            [],
        ) from exc

    errors = data.get("errors") if isinstance(data, dict) else None
    if errors:
        messages = [
            error["message"]
            for error in errors
            if isinstance(error, dict) and isinstance(error.get("message"), str)
        ]
        detail = "; ".join(messages) if messages else "no error message supplied by the API"
        raise BigDataCloudGraphQLException(
            redact(secret, f"GraphQL error on '{schema}': {detail}"),
            errors,
        )

    if not 200 <= status < 300:
        raise BigDataCloudGraphQLException(
            redact(secret, f"BigDataCloud GraphQL error {status} on '{schema}'."),
            [],
        )
    if not isinstance(data, dict):
        return {}
    payload = data.get("data", {})
    return payload if isinstance(payload, dict) else {}


def _quote(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _selection(field: str, args: list[tuple[str, str | None]], selection: str) -> str:
    parts = [f"{name}: {value}" for name, value in args if value is not None]
    rendered = f"({', '.join(parts)})" if parts else ""
    return f"{{ {field}{rendered} {{ {selection} }} }}"


def _pick(result: Any, key: str) -> Any:
    if inspect.isawaitable(result):

        async def _inner() -> Any:
            data = await result
            return data[key]

        return _inner()
    return result[key]


class GraphQLClient:
    """GraphQL for all four packages, plus a generic ``query`` escape hatch.

    Calling the client runs a raw document::

        client.graphql("ip-geolocation", "{ ipData { ipAddress } }")
    """

    def __init__(self, transport: Any):
        self._transport = transport
        self.ip_geolocation = IpGeolocationGraphQL(self)
        self.reverse_geocoding = ReverseGeocodingGraphQL(self)
        self.verification = VerificationGraphQL(self)
        self.network_engineering = NetworkEngineeringGraphQL(self)

    def query(
        self,
        schema: str,
        query: str,
        variables: dict[str, Any] | None = None,
        operation_name: str | None = None,
    ) -> dict[str, Any]:
        """Generic escape hatch: ``graphql(schema, query, variables)``."""
        return self._execute(schema, query, variables, operation_name)

    def __call__(
        self,
        schema: str,
        query: str,
        variables: dict[str, Any] | None = None,
        operation_name: str | None = None,
    ) -> dict[str, Any]:
        return self.query(schema, query, variables, operation_name)

    def _execute(
        self,
        schema: str,
        query: str,
        variables: dict[str, Any] | None = None,
        operation_name: str | None = None,
    ) -> Any:
        if not isinstance(schema, str) or not _SCHEMA.match(schema):
            raise ConfigurationError("GraphQL schema name is not valid.")
        if not isinstance(query, str) or not query.strip():
            raise ConfigurationError("GraphQL query must not be empty.")
        body: dict[str, Any] = {"query": query}
        if variables is not None:
            body["variables"] = variables
        if operation_name:
            body["operationName"] = operation_name
        path = f"/graphql/{schema}"
        result = self._transport.request_text("POST", path, json_body=body, retry=False)
        secret = getattr(self._transport, "_api_key", "")

        def _finish(status: int, text: str) -> dict[str, Any]:
            endpoint = urlsplit(path).path
            return interpret_graphql(status, text, endpoint or schema, secret)

        if inspect.isawaitable(result):

            async def _done() -> dict[str, Any]:
                status, text = await result
                return _finish(status, text)

            return _done()
        status, text = result
        return _finish(status, text)

    def close(self) -> None:
        """Close is owned by the parent client, which shares this transport."""
        return None


class IpGeolocationGraphQL:
    """GraphQL queries for the IP Geolocation package."""

    def __init__(self, client: GraphQLClient):
        self._c = client

    def ip_data(
        self,
        ip: str | None = None,
        configure: Callable[[IpDataQueryBuilder], None] | None = None,
        locale: str | None = None,
    ) -> dict[str, Any]:
        """Query ``ipData``. Omit ``ip`` to use the caller's address."""
        builder = IpDataQueryBuilder()
        if configure is None:
            builder.lat_lng().confidence().country().locality().timezone()
        else:
            configure(builder)
        query = _selection(
            "ipData",
            [("ip", _quote(ip) if ip else None), ("locale", _quote(locale) if locale else None)],
            builder.build(),
        )
        return _pick(self._c._execute("ip-geolocation", query), "ipData")

    def country_info(self, country_code: str, locale: str | None = None) -> dict[str, Any]:
        """Query ``countryInfo`` for an ISO country code."""
        if not country_code or not country_code.strip():
            raise ConfigurationError("country_code must not be empty.")
        query = _selection(
            "countryInfo",
            [
                ("code", _quote(country_code)),
                ("locale", _quote(locale) if locale else None),
            ],
            "isoAlpha2 name callingCode currency { code name } "
            "wbRegion { value } wbIncomeLevel { value }",
        )
        return _pick(self._c._execute("ip-geolocation", query), "countryInfo")

    def user_agent(self, user_agent_string: str) -> dict[str, Any]:
        """Query ``userAgent``."""
        if not user_agent_string or not user_agent_string.strip():
            raise ConfigurationError("user_agent_string must not be empty.")
        query = _selection(
            "userAgent",
            [("ua", _quote(user_agent_string))],
            "device os family isMobile isSpider userAgentDisplay",
        )
        return _pick(self._c._execute("ip-geolocation", query), "userAgent")

    def asn_info(self, asn: str, locale: str | None = None) -> dict[str, Any]:
        """Query ``asnInfo``."""
        if not asn or not asn.strip():
            raise ConfigurationError("asn must not be empty.")
        query = _selection(
            "asnInfo",
            [("asn", _quote(asn)), ("locale", _quote(locale) if locale else None)],
            "asn asnNumeric organisation name registry rank rankText totalIpv4Addresses",
        )
        return _pick(self._c._execute("ip-geolocation", query), "asnInfo")

    def timezone_info(self, iana_time_zone_id: str) -> dict[str, Any]:
        """Query ``timezoneInfo`` for an IANA time zone id."""
        if not iana_time_zone_id or not iana_time_zone_id.strip():
            raise ConfigurationError("time zone id must not be empty.")
        query = _selection(
            "timezoneInfo",
            [("timeZoneId", _quote(iana_time_zone_id))],
            "ianaTimeId displayName utcOffset utcOffsetSeconds isDaylightSavingTime localTime utcTime",
        )
        return _pick(self._c._execute("ip-geolocation", query), "timezoneInfo")

    def query_raw(self, query: str) -> dict[str, Any]:
        """Send a raw document to the IP Geolocation schema."""
        return self._c._execute("ip-geolocation", query)


class ReverseGeocodingGraphQL:
    """GraphQL queries for the Reverse Geocoding package."""

    def __init__(self, client: GraphQLClient):
        self._c = client

    def location_data(
        self,
        latitude: float,
        longitude: float,
        configure: Callable[[LocationDataQueryBuilder], None] | None = None,
        locale: str | None = None,
    ) -> dict[str, Any]:
        """Query ``locationData``."""
        builder = LocationDataQueryBuilder()
        if configure is None:
            builder.country().locality().timezone()
        else:
            configure(builder)
        query = _selection(
            "locationData",
            [
                ("latitude", str(latitude)),
                ("longitude", str(longitude)),
                ("locale", _quote(locale) if locale else None),
            ],
            builder.build(),
        )
        return _pick(self._c._execute("reverse-geocoding", query), "locationData")

    def query_raw(self, query: str) -> dict[str, Any]:
        return self._c._execute("reverse-geocoding", query)


class VerificationGraphQL:
    """GraphQL queries for the Phone and Email package."""

    def __init__(self, client: GraphQLClient):
        self._c = client

    def email_verification(self, email_address: str) -> dict[str, Any]:
        """Query ``emailVerification``."""
        if not email_address or not email_address.strip():
            raise ConfigurationError("email_address must not be empty.")
        query = _selection(
            "emailVerification",
            [("email", _quote(email_address))],
            "inputData isValid isSyntaxValid isMailServerDefined isKnownSpammerDomain isDisposable",
        )
        return _pick(self._c._execute("phone-email", query), "emailVerification")

    def phone_number(
        self,
        phone_number: str,
        country_code: str | None = None,
        ip: str | None = None,
        locale: str | None = None,
    ) -> dict[str, Any]:
        """Query ``phoneNumber``. Pass ``ip`` or ``country_code`` when you have them."""
        if not phone_number or not phone_number.strip():
            raise ConfigurationError("phone_number must not be empty.")
        query = _selection(
            "phoneNumber",
            [
                ("number", _quote(phone_number)),
                ("ip", _quote(ip) if ip else None),
                ("countryCode", _quote(country_code) if country_code else None),
                ("locale", _quote(locale) if locale else None),
            ],
            "isValid e164Format internationalFormat nationalFormat lineType "
            "country { isoAlpha2 name callingCode }",
        )
        return _pick(self._c._execute("phone-email", query), "phoneNumber")

    def query_raw(self, query: str) -> dict[str, Any]:
        return self._c._execute("phone-email", query)


class NetworkEngineeringGraphQL:
    """GraphQL queries for the Network Engineering package."""

    def __init__(self, client: GraphQLClient):
        self._c = client

    def asn_info_full(
        self,
        asn: str,
        configure: Callable[[AsnInfoFullQueryBuilder], None] | None = None,
        locale: str | None = None,
    ) -> dict[str, Any]:
        """Query ``asnInfoFull``."""
        if not asn or not asn.strip():
            raise ConfigurationError("asn must not be empty.")
        builder = AsnInfoFullQueryBuilder()
        if configure is None:
            builder.basic_info().receiving_from()
        else:
            configure(builder)
        query = _selection(
            "asnInfoFull",
            [("asn", _quote(asn)), ("locale", _quote(locale) if locale else None)],
            builder.build(),
        )
        return _pick(self._c._execute("network-engineering", query), "asnInfoFull")

    def network_by_ip(self, ip: str, locale: str | None = None) -> dict[str, Any]:
        """Query ``network`` for an IP address."""
        if not ip or not ip.strip():
            raise ConfigurationError("ip must not be empty.")
        query = _selection(
            "network",
            [("ip", _quote(ip)), ("locale", _quote(locale) if locale else None)],
            "bgpPrefix { cidrString firstIp { ipString } lastIp { ipString } } "
            "registryStatus isBogon carriers { asn organisation registeredCountry }",
        )
        return _pick(self._c._execute("network-engineering", query), "network")

    def ipv4(self, selection: str = "totalAddresses totalAnnounced totalBogon") -> dict[str, Any]:
        """Query ``ipV4``, the GraphQL twin of address-space-stats-ipv4.

        The default selection uses the REST field names. Pass ``selection`` if you
        need a different set, or use :meth:`query_raw`.
        """
        if not selection or not selection.strip():
            raise ConfigurationError("selection must not be empty.")
        query = _selection("ipV4", [], selection)
        return _pick(self._c._execute("network-engineering", query), "ipV4")

    def inetnum(self, ip: str | None = None, selection: str = "__typename") -> dict[str, Any]:
        """Query ``inetnum``.

        The public field list for this root is not in the REST manifest, so the
        default selection is ``__typename``. Pass ``selection`` for the fields
        you need.
        """
        if not selection or not selection.strip():
            raise ConfigurationError("selection must not be empty.")
        query = _selection("inetnum", [("ip", _quote(ip) if ip else None)], selection)
        return _pick(self._c._execute("network-engineering", query), "inetnum")

    def query_raw(self, query: str) -> dict[str, Any]:
        return self._c._execute("network-engineering", query)
