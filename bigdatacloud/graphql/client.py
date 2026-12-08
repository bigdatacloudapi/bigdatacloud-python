"""GraphQL client. The key is sent on ``x-bdc-key``, never in the URL."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any, NoReturn
from urllib.parse import urlsplit

from .._transport import AsyncTransport, SyncTransport
from ..errors import (
    _GENERIC_KEY_DENIAL,
    BigDataCloudError,
    ConfigurationError,
    redact,
)
from .builders import AsnInfoFullQueryBuilder, IpDataQueryBuilder, LocationDataQueryBuilder

_SCHEMA = re.compile(r"^[a-z0-9-]+$")


class BigDataCloudGraphQLException(BigDataCloudError):
    """GraphQL failure. ``kind`` is one of the REST error kinds.

    Callers can catch :class:`~bigdatacloud.errors.BigDataCloudError` and read
    ``kind``. The historical name is this class.
    """

    def __init__(
        self,
        message: str,
        errors: list | None = None,
        *,
        kind: str,
        status_code: int | None = None,
        description: str | None = None,
        endpoint: str | None = None,
        body: str | None = None,
    ) -> None:
        super().__init__(
            message,
            kind=kind,
            status_code=status_code,
            description=description,
            endpoint=endpoint,
            body=body,
        )
        self.errors = list(errors or [])


def graphql_kind(status: int, detail: str) -> str:
    """Classify a GraphQL failure.

    An invalid key arrives as HTTP 500 with the generic access-denied sentence.
    A used-up monthly quota arrives as HTTP 403 with text that contains both
    "monthly" and "reached".
    """
    text = detail.lower()
    if "monthly" in text and "reached" in text:
        return "QuotaExceeded"
    if _GENERIC_KEY_DENIAL in text:
        return "InvalidKey"
    if status == 403:
        return "AccessDenied"
    if status == 404:
        return "NotFound"
    if status >= 500:
        return "Server"
    return "InvalidRequest"


def _raise_graphql(
    status: int,
    schema: str,
    message: str,
    errors: list,
    secret: str,
    body: str,
    *,
    description: str | None,
    cause: BaseException | None = None,
) -> NoReturn:
    kind = graphql_kind(status, description or message)
    raise BigDataCloudGraphQLException(
        redact(secret, message),
        errors,
        kind=kind,
        status_code=status,
        description=redact(secret, description) if description else None,
        endpoint=schema,
        body=redact(secret, body),
    ) from cause


def interpret_graphql(status: int, text: str, schema: str, secret: str = "") -> dict[str, Any]:
    """Turn a GraphQL HTTP response into the ``data`` object."""
    try:
        data = json.loads(text) if text else None
    except ValueError as exc:
        _raise_graphql(
            status,
            schema,
            f"BigDataCloud GraphQL returned a non-JSON response from '{schema}' (HTTP {status}).",
            [],
            secret,
            text,
            description=None,
            cause=exc,
        )

    errors = data.get("errors") if isinstance(data, dict) else None
    if errors:
        messages = [
            error["message"]
            for error in errors
            if isinstance(error, dict) and isinstance(error.get("message"), str)
        ]
        detail = "; ".join(messages) if messages else "no error message supplied by the API"
        _raise_graphql(
            status,
            schema,
            f"GraphQL error on '{schema}': {detail}",
            errors if isinstance(errors, list) else [],
            secret,
            text,
            description=detail,
        )

    if not 200 <= status < 300:
        _raise_graphql(
            status,
            schema,
            f"BigDataCloud GraphQL error {status} on '{schema}'.",
            [],
            secret,
            text,
            description=None,
        )
    if not isinstance(data, dict):
        return {}
    payload = data.get("data", {})
    return payload if isinstance(payload, dict) else {}


def _present(value: str | None) -> str | None:
    """Omit an optional string when the caller left it unset."""
    if value is None or value == "":
        return None
    return value


def _require(label: str, value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigurationError(f"{label} must not be empty.")
    return value


def _operation(
    field: str, args: list[tuple[str, str, Any]], selection: str
) -> tuple[str, dict[str, Any]]:
    """Build a document whose argument values live only in ``variables``.

    ``args`` entries are ``(name, GraphQL type, value)``. ``None`` is left out.
    The selection set is part of the document, not a variable.
    """
    used = [(name, gql_type, value) for name, gql_type, value in args if value is not None]
    if not used:
        return f"{{ {field} {{ {selection} }} }}", {}
    definitions = ", ".join(f"${name}: {gql_type}" for name, gql_type, _value in used)
    bindings = ", ".join(f"{name}: ${name}" for name, _gql_type, _value in used)
    document = f"query ({definitions}) {{ {field}({bindings}) {{ {selection} }} }}"
    return document, {name: value for name, _gql_type, value in used}


def _pick(result: Any, key: str) -> Any:
    if not isinstance(result, dict):
        return None
    return result.get(key)


def _body(
    schema: str,
    query: str,
    variables: dict[str, Any] | None,
    operation_name: str | None,
) -> tuple[str, dict[str, Any]]:
    if not isinstance(schema, str) or not _SCHEMA.match(schema):
        raise ConfigurationError("GraphQL schema name is not valid.")
    if not isinstance(query, str) or not query.strip():
        raise ConfigurationError("GraphQL query must not be empty.")
    body: dict[str, Any] = {"query": query}
    if variables:
        body["variables"] = variables
    if operation_name:
        body["operationName"] = operation_name
    return f"/graphql/{schema}", body


def _finish(path: str, status: int, text: str, secret: str) -> dict[str, Any]:
    endpoint = urlsplit(path).path
    return interpret_graphql(status, text, endpoint or path, secret)


def _ip_data_request(
    ip: str | None,
    configure: Callable[[IpDataQueryBuilder], None] | None,
    locale: str | None,
) -> tuple[str, str, dict[str, Any], str]:
    builder = IpDataQueryBuilder()
    if configure is None:
        builder.lat_lng().confidence().country().locality().timezone()
    else:
        configure(builder)
    document, variables = _operation(
        "ipData",
        [("ip", "String", _present(ip)), ("locale", "String", _present(locale))],
        builder.build(),
    )
    return "ip-geolocation", document, variables, "ipData"


def _country_info_request(
    country_code: str, locale: str | None
) -> tuple[str, str, dict[str, Any], str]:
    code = _require("country_code", country_code)
    document, variables = _operation(
        "countryInfo",
        [("code", "String", code), ("locale", "String", _present(locale))],
        "isoAlpha2 name callingCode currency { code name } "
        "wbRegion { value } wbIncomeLevel { value }",
    )
    return "ip-geolocation", document, variables, "countryInfo"


def _user_agent_request(user_agent_string: str) -> tuple[str, str, dict[str, Any], str]:
    ua = _require("user_agent_string", user_agent_string)
    document, variables = _operation(
        "userAgent",
        [("ua", "String", ua)],
        "device os family isMobile isSpider userAgentDisplay",
    )
    return "ip-geolocation", document, variables, "userAgent"


def _asn_info_request(asn: str, locale: str | None) -> tuple[str, str, dict[str, Any], str]:
    name = _require("asn", asn)
    document, variables = _operation(
        "asnInfo",
        [("asn", "String", name), ("locale", "String", _present(locale))],
        "asn asnNumeric organisation name registry rank rankText totalIpv4Addresses",
    )
    return "ip-geolocation", document, variables, "asnInfo"


def _timezone_info_request(iana_time_zone_id: str) -> tuple[str, str, dict[str, Any], str]:
    time_zone_id = _require("time zone id", iana_time_zone_id)
    document, variables = _operation(
        "timezoneInfo",
        [("timeZoneId", "String", time_zone_id)],
        "ianaTimeId displayName utcOffset utcOffsetSeconds isDaylightSavingTime localTime utcTime",
    )
    return "ip-geolocation", document, variables, "timezoneInfo"


def _location_data_request(
    latitude: float,
    longitude: float,
    configure: Callable[[LocationDataQueryBuilder], None] | None,
    locale: str | None,
) -> tuple[str, str, dict[str, Any], str]:
    builder = LocationDataQueryBuilder()
    if configure is None:
        builder.country().locality().timezone()
    else:
        configure(builder)
    document, variables = _operation(
        "locationData",
        [
            ("latitude", "Float", latitude),
            ("longitude", "Float", longitude),
            ("locale", "String", _present(locale)),
        ],
        builder.build(),
    )
    return "reverse-geocoding", document, variables, "locationData"


def _email_verification_request(email_address: str) -> tuple[str, str, dict[str, Any], str]:
    email = _require("email_address", email_address)
    document, variables = _operation(
        "emailVerification",
        [("email", "String", email)],
        "inputData isValid isSyntaxValid isMailServerDefined isKnownSpammerDomain isDisposable",
    )
    return "phone-email", document, variables, "emailVerification"


def _phone_number_request(
    phone_number: str,
    country_code: str | None,
    ip: str | None,
    locale: str | None,
) -> tuple[str, str, dict[str, Any], str]:
    number = _require("phone_number", phone_number)
    document, variables = _operation(
        "phoneNumber",
        [
            ("number", "String", number),
            ("ip", "String", _present(ip)),
            ("countryCode", "String", _present(country_code)),
            ("locale", "String", _present(locale)),
        ],
        "isValid e164Format internationalFormat nationalFormat lineType "
        "country { isoAlpha2 name callingCode }",
    )
    return "phone-email", document, variables, "phoneNumber"


def _asn_info_full_request(
    asn: str,
    configure: Callable[[AsnInfoFullQueryBuilder], None] | None,
    locale: str | None,
) -> tuple[str, str, dict[str, Any], str]:
    name = _require("asn", asn)
    builder = AsnInfoFullQueryBuilder()
    if configure is None:
        builder.basic_info().receiving_from()
    else:
        configure(builder)
    document, variables = _operation(
        "asnInfoFull",
        [("asn", "String", name), ("locale", "String", _present(locale))],
        builder.build(),
    )
    return "network-engineering", document, variables, "asnInfoFull"


def _network_by_ip_request(ip: str, locale: str | None) -> tuple[str, str, dict[str, Any], str]:
    address = _require("ip", ip)
    document, variables = _operation(
        "network",
        [("ip", "String", address), ("locale", "String", _present(locale))],
        "bgpPrefix { cidrString firstIp { ipString } lastIp { ipString } } "
        "registryStatus isBogon carriers { asn organisation registeredCountry }",
    )
    return "network-engineering", document, variables, "network"


def _ipv4_request(selection: str) -> tuple[str, str, dict[str, Any], str]:
    fields = _require("selection", selection)
    document, variables = _operation("ipV4", [], fields)
    return "network-engineering", document, variables, "ipV4"


def _inetnum_request(ip: str | None, selection: str) -> tuple[str, str, dict[str, Any], str]:
    fields = _require("selection", selection)
    document, variables = _operation(
        "inetnum",
        [("ip", "String", _present(ip))],
        fields,
    )
    return "network-engineering", document, variables, "inetnum"


_Request = tuple[str, str, dict[str, Any], str]


def _call(client: GraphQLClient, request: _Request) -> Any:
    schema, document, variables, key = request
    return _pick(client._execute(schema, document, variables), key)


class GraphQLClient:
    """Synchronous GraphQL client.

    Typed helpers send argument values as GraphQL variables. ``query`` and
    calling the client send a document exactly as given::

        client.graphql("ip-geolocation", "query ($ip: String) { ipData(ip: $ip) { ipAddress } }", {"ip": "54.91.86.70"})
    """

    def __init__(self, transport: SyncTransport) -> None:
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
    ) -> dict[str, Any]:
        path, body = _body(schema, query, variables, operation_name)
        status, text = self._transport.request_text("POST", path, json_body=body, retry=False)
        return _finish(path, status, text, self._transport._api_key)

    def close(self) -> None:
        """Close is owned by the parent client, which shares this transport."""
        return None


class IpGeolocationGraphQL:
    """GraphQL queries for the IP Geolocation package."""

    def __init__(self, client: GraphQLClient) -> None:
        self._c = client

    def ip_data(
        self,
        ip: str | None = None,
        configure: Callable[[IpDataQueryBuilder], None] | None = None,
        locale: str | None = None,
    ) -> dict[str, Any]:
        """Query ``ipData``. Omit ``ip`` to use the caller's address."""
        return _call(self._c, _ip_data_request(ip, configure, locale))

    def country_info(self, country_code: str, locale: str | None = None) -> dict[str, Any]:
        """Query ``countryInfo`` for an ISO country code."""
        return _call(self._c, _country_info_request(country_code, locale))

    def user_agent(self, user_agent_string: str) -> dict[str, Any]:
        """Query ``userAgent``."""
        return _call(self._c, _user_agent_request(user_agent_string))

    def asn_info(self, asn: str, locale: str | None = None) -> dict[str, Any]:
        """Query ``asnInfo``."""
        return _call(self._c, _asn_info_request(asn, locale))

    def timezone_info(self, iana_time_zone_id: str) -> dict[str, Any]:
        """Query ``timezoneInfo`` for an IANA time zone id."""
        return _call(self._c, _timezone_info_request(iana_time_zone_id))

    def query_raw(self, query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
        """Send a raw document to the IP Geolocation schema."""
        return self._c._execute("ip-geolocation", query, variables)


class ReverseGeocodingGraphQL:
    """GraphQL queries for the Reverse Geocoding package."""

    def __init__(self, client: GraphQLClient) -> None:
        self._c = client

    def location_data(
        self,
        latitude: float,
        longitude: float,
        configure: Callable[[LocationDataQueryBuilder], None] | None = None,
        locale: str | None = None,
    ) -> dict[str, Any]:
        """Query ``locationData``."""
        return _call(self._c, _location_data_request(latitude, longitude, configure, locale))

    def query_raw(self, query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._c._execute("reverse-geocoding", query, variables)


class VerificationGraphQL:
    """GraphQL queries for the Phone and Email package."""

    def __init__(self, client: GraphQLClient) -> None:
        self._c = client

    def email_verification(self, email_address: str) -> dict[str, Any]:
        """Query ``emailVerification``."""
        return _call(self._c, _email_verification_request(email_address))

    def phone_number(
        self,
        phone_number: str,
        country_code: str | None = None,
        ip: str | None = None,
        locale: str | None = None,
    ) -> dict[str, Any]:
        """Query ``phoneNumber``. Pass ``ip`` or ``country_code`` when you have them."""
        return _call(self._c, _phone_number_request(phone_number, country_code, ip, locale))

    def query_raw(self, query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._c._execute("phone-email", query, variables)


class NetworkEngineeringGraphQL:
    """GraphQL queries for the Network Engineering package."""

    def __init__(self, client: GraphQLClient) -> None:
        self._c = client

    def asn_info_full(
        self,
        asn: str,
        configure: Callable[[AsnInfoFullQueryBuilder], None] | None = None,
        locale: str | None = None,
    ) -> dict[str, Any]:
        """Query ``asnInfoFull``."""
        return _call(self._c, _asn_info_full_request(asn, configure, locale))

    def network_by_ip(self, ip: str, locale: str | None = None) -> dict[str, Any]:
        """Query ``network`` for an IP address."""
        return _call(self._c, _network_by_ip_request(ip, locale))

    def ipv4(self, selection: str = "totalAddresses totalAnnounced totalBogon") -> dict[str, Any]:
        """Query ``ipV4``, the GraphQL twin of address-space-stats-ipv4.

        The default selection uses the REST field names. Pass ``selection`` if you
        need a different set, or use :meth:`query_raw`.
        """
        return _call(self._c, _ipv4_request(selection))

    def inetnum(self, ip: str | None = None, selection: str = "__typename") -> dict[str, Any]:
        """Query ``inetnum``.

        The public field list for this root is not in the REST manifest, so the
        default selection is ``__typename``. Pass ``selection`` for the fields
        you need.
        """
        return _call(self._c, _inetnum_request(ip, selection))

    def query_raw(self, query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._c._execute("network-engineering", query, variables)


async def _acall(client: AsyncGraphQLClient, request: _Request) -> Any:
    schema, document, variables, key = request
    data = await client._execute(schema, document, variables)
    return _pick(data, key)


class AsyncGraphQLClient:
    """Asynchronous GraphQL client.

    Methods are ``async def`` and return the same objects as :class:`GraphQLClient`.
    Argument values are GraphQL variables. A raw document passed to ``query`` is
    sent unchanged.
    """

    def __init__(self, transport: AsyncTransport) -> None:
        self._transport = transport
        self.ip_geolocation = AsyncIpGeolocationGraphQL(self)
        self.reverse_geocoding = AsyncReverseGeocodingGraphQL(self)
        self.verification = AsyncVerificationGraphQL(self)
        self.network_engineering = AsyncNetworkEngineeringGraphQL(self)

    async def query(
        self,
        schema: str,
        query: str,
        variables: dict[str, Any] | None = None,
        operation_name: str | None = None,
    ) -> dict[str, Any]:
        """Generic escape hatch: ``await graphql(schema, query, variables)``."""
        return await self._execute(schema, query, variables, operation_name)

    async def __call__(
        self,
        schema: str,
        query: str,
        variables: dict[str, Any] | None = None,
        operation_name: str | None = None,
    ) -> dict[str, Any]:
        return await self.query(schema, query, variables, operation_name)

    async def _execute(
        self,
        schema: str,
        query: str,
        variables: dict[str, Any] | None = None,
        operation_name: str | None = None,
    ) -> dict[str, Any]:
        path, body = _body(schema, query, variables, operation_name)
        status, text = await self._transport.request_text("POST", path, json_body=body, retry=False)
        return _finish(path, status, text, self._transport._api_key)


class AsyncIpGeolocationGraphQL:
    """Async GraphQL queries for the IP Geolocation package."""

    def __init__(self, client: AsyncGraphQLClient) -> None:
        self._c = client

    async def ip_data(
        self,
        ip: str | None = None,
        configure: Callable[[IpDataQueryBuilder], None] | None = None,
        locale: str | None = None,
    ) -> dict[str, Any]:
        """Query ``ipData``. Omit ``ip`` to use the caller's address."""
        return await _acall(self._c, _ip_data_request(ip, configure, locale))

    async def country_info(self, country_code: str, locale: str | None = None) -> dict[str, Any]:
        """Query ``countryInfo`` for an ISO country code."""
        return await _acall(self._c, _country_info_request(country_code, locale))

    async def user_agent(self, user_agent_string: str) -> dict[str, Any]:
        """Query ``userAgent``."""
        return await _acall(self._c, _user_agent_request(user_agent_string))

    async def asn_info(self, asn: str, locale: str | None = None) -> dict[str, Any]:
        """Query ``asnInfo``."""
        return await _acall(self._c, _asn_info_request(asn, locale))

    async def timezone_info(self, iana_time_zone_id: str) -> dict[str, Any]:
        """Query ``timezoneInfo`` for an IANA time zone id."""
        return await _acall(self._c, _timezone_info_request(iana_time_zone_id))

    async def query_raw(
        self, query: str, variables: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Send a raw document to the IP Geolocation schema."""
        return await self._c._execute("ip-geolocation", query, variables)


class AsyncReverseGeocodingGraphQL:
    """Async GraphQL queries for the Reverse Geocoding package."""

    def __init__(self, client: AsyncGraphQLClient) -> None:
        self._c = client

    async def location_data(
        self,
        latitude: float,
        longitude: float,
        configure: Callable[[LocationDataQueryBuilder], None] | None = None,
        locale: str | None = None,
    ) -> dict[str, Any]:
        """Query ``locationData``."""
        return await _acall(self._c, _location_data_request(latitude, longitude, configure, locale))

    async def query_raw(
        self, query: str, variables: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        return await self._c._execute("reverse-geocoding", query, variables)


class AsyncVerificationGraphQL:
    """Async GraphQL queries for the Phone and Email package."""

    def __init__(self, client: AsyncGraphQLClient) -> None:
        self._c = client

    async def email_verification(self, email_address: str) -> dict[str, Any]:
        """Query ``emailVerification``."""
        return await _acall(self._c, _email_verification_request(email_address))

    async def phone_number(
        self,
        phone_number: str,
        country_code: str | None = None,
        ip: str | None = None,
        locale: str | None = None,
    ) -> dict[str, Any]:
        """Query ``phoneNumber``. Pass ``ip`` or ``country_code`` when you have them."""
        return await _acall(self._c, _phone_number_request(phone_number, country_code, ip, locale))

    async def query_raw(
        self, query: str, variables: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        return await self._c._execute("phone-email", query, variables)


class AsyncNetworkEngineeringGraphQL:
    """Async GraphQL queries for the Network Engineering package."""

    def __init__(self, client: AsyncGraphQLClient) -> None:
        self._c = client

    async def asn_info_full(
        self,
        asn: str,
        configure: Callable[[AsnInfoFullQueryBuilder], None] | None = None,
        locale: str | None = None,
    ) -> dict[str, Any]:
        """Query ``asnInfoFull``."""
        return await _acall(self._c, _asn_info_full_request(asn, configure, locale))

    async def network_by_ip(self, ip: str, locale: str | None = None) -> dict[str, Any]:
        """Query ``network`` for an IP address."""
        return await _acall(self._c, _network_by_ip_request(ip, locale))

    async def ipv4(
        self, selection: str = "totalAddresses totalAnnounced totalBogon"
    ) -> dict[str, Any]:
        """Query ``ipV4``, the GraphQL twin of address-space-stats-ipv4."""
        return await _acall(self._c, _ipv4_request(selection))

    async def inetnum(self, ip: str | None = None, selection: str = "__typename") -> dict[str, Any]:
        """Query ``inetnum``. The default selection is ``__typename``."""
        return await _acall(self._c, _inetnum_request(ip, selection))

    async def query_raw(
        self, query: str, variables: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        return await self._c._execute("network-engineering", query, variables)
