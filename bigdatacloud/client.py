"""Synchronous and asynchronous clients for the BigDataCloud APIs.

The API key is sent on the ``x-bdc-key`` header. It is never placed in the
query string, a log line, or an exception message.
"""

from __future__ import annotations

import os
import warnings
from collections.abc import Coroutine
from typing import Any, TypeVar

import httpx

from ._deserialise import from_dict
from ._transport import USER_AGENT, AsyncTransport, SyncTransport, clean_params
from ._validate import (
    check_coords,
    check_int,
    optional_int,
    optional_text,
    require_text,
    validate_data_path,
)
from .errors import ConfigurationError, ServerError
from .graphql.client import AsyncGraphQLClient, GraphQLClient
from .models.ip_geolocation import (
    HazardReport,
    IpGeolocationFullResponse,
    IpGeolocationResponse,
    IpGeolocationWithConfidenceAreaResponse,
)
from .models.network import (
    AddressSpaceStatsIpv4Response,
    AsnInfoResponse,
    AsnInfoShortResponse,
    AsnPeersResponse,
    AsnRankListResponse,
    AsnTransitResponse,
    CountryByIpResponse,
    NetworkByCidrResponse,
    NetworkByIpResponse,
    PrefixesListResponse,
    TorExitNodesResponse,
    UserRiskResponse,
)
from .models.reverse_geocoding import ReverseGeocodeResponse, ReverseGeocodeWithTimezoneResponse
from .models.time_and_location import CountryInfoResponse, TimezoneResponse
from .models.user_agent import UserAgentResponse
from .models.verification import (
    EmailVerificationResponse,
    PhoneValidationByIpResponse,
    PhoneValidationResponse,
)

T = TypeVar("T")

DEFAULT_BASE_URL = "https://api-bdc.net"
_MAX_PEER_BATCH = 50
_MAX_LIST_BATCH = 1000
_MAX_PEERS_CAP = 50
_MAX_SUBNETS_BATCH = 20

__all__ = [
    "DEFAULT_BASE_URL",
    "USER_AGENT",
    "AsyncBigDataCloudClient",
    "BigDataCloudClient",
]


def _check_key(api_key: str) -> str:
    if not isinstance(api_key, str) or not api_key.strip():
        raise ConfigurationError("API key must not be empty.")
    return api_key


def _check_timeout(timeout: float) -> float:
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
        raise ConfigurationError("timeout must be a positive number of seconds.")
    return float(timeout)


def _check_retries(max_retries: int) -> int:
    if isinstance(max_retries, bool) or not isinstance(max_retries, int) or max_retries < 0:
        raise ConfigurationError("max_retries must be a non-negative integer.")
    return max_retries


def _env_key() -> str:
    key = os.environ.get("BIGDATACLOUD_API_KEY")
    if not isinstance(key, str) or not key.strip():
        raise ConfigurationError(
            "BIGDATACLOUD_API_KEY environment variable is not set. "
            "Set it with: export BIGDATACLOUD_API_KEY=your-key-here"
        )
    return key


def _as_model(model: type[T], data: Any, endpoint: str) -> T:
    if not isinstance(data, dict):
        raise ServerError(
            f"BigDataCloud API returned a response that was not a JSON object on '{endpoint}'.",
            status_code=200,
            description=None,
            endpoint=endpoint,
            body="" if data is None else str(data),
        )
    decoded = from_dict(model, data)
    if decoded is None:
        raise ServerError(
            f"BigDataCloud API returned an empty object on '{endpoint}'.",
            status_code=200,
            description=None,
            endpoint=endpoint,
            body="",
        )
    return decoded


def _utc(utc_reference: int | None, legacy: int | None) -> int | None:
    if legacy is not None:
        warnings.warn(
            "utc_reference_seconds is deprecated; use utc_reference",
            DeprecationWarning,
            stacklevel=3,
        )
        if utc_reference is None:
            utc_reference = legacy
    return optional_int("utcReference", utc_reference)


def _required_page(batch_size: int | None, offset: int | None) -> tuple[int, int]:
    if batch_size is None:
        batch_size = 10
    if offset is None:
        offset = 0
    return (
        check_int("batchSize", batch_size, maximum=_MAX_PEER_BATCH),
        check_int("offset", offset),
    )


class BigDataCloudClient:
    """Synchronous client. Create one and reuse it.

    The key is read from the environment with :meth:`from_environment`, or
    passed to the constructor. Requests send it on ``x-bdc-key``.
    """

    def __init__(
        self,
        api_key: str,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 30.0,
        max_retries: int = 2,
        http_client: httpx.Client | None = None,
    ) -> None:
        if http_client is not None and not isinstance(http_client, httpx.Client):
            raise ConfigurationError("http_client must be an httpx.Client.")
        self._transport = SyncTransport(
            api_key=_check_key(api_key),
            base_url=base_url,
            timeout=_check_timeout(timeout),
            max_retries=_check_retries(max_retries),
            http=http_client,
        )
        self.ip_geolocation = IpGeolocationApi(self)
        self.reverse_geocoding = ReverseGeocodingApi(self)
        self.verification = VerificationApi(self)
        self.network_engineering = NetworkEngineeringApi(self)
        self.graphql = GraphQLClient(self._transport)

    @classmethod
    def from_environment(cls, **kwargs: Any) -> BigDataCloudClient:
        """Build a client from ``BIGDATACLOUD_API_KEY``."""
        return cls(_env_key(), **kwargs)

    def _get(self, endpoint: str, params: dict[str, Any], model: type[T]) -> T:
        path = f"/data/{endpoint}"
        data = self._transport.get_json(path, clean_params(params))
        return _as_model(model, data, path)

    def request(self, path: str, params: dict[str, Any] | None = None) -> Any:
        """GET a path under ``/data/`` and return the parsed JSON, unmodelled."""
        target = validate_data_path(path)
        return self._transport.get_json(target, clean_params(params))

    def close(self) -> None:
        """Close the underlying HTTP connections when this client owns them."""
        self._transport.close()

    def __enter__(self) -> BigDataCloudClient:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def __repr__(self) -> str:
        return f"BigDataCloudClient(base_url={self._transport._base_url!r})"


class AsyncBigDataCloudClient:
    """Asynchronous client with the same groups and method names.

    Every API method returns an awaitable. Use ``async with`` to close it.
    """

    def __init__(
        self,
        api_key: str,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 30.0,
        max_retries: int = 2,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        if http_client is not None and not isinstance(http_client, httpx.AsyncClient):
            raise ConfigurationError("http_client must be an httpx.AsyncClient.")
        self._transport = AsyncTransport(
            api_key=_check_key(api_key),
            base_url=base_url,
            timeout=_check_timeout(timeout),
            max_retries=_check_retries(max_retries),
            http=http_client,
        )
        self.ip_geolocation = AsyncIpGeolocationApi(self)
        self.reverse_geocoding = AsyncReverseGeocodingApi(self)
        self.verification = AsyncVerificationApi(self)
        self.network_engineering = AsyncNetworkEngineeringApi(self)
        self.graphql = AsyncGraphQLClient(self._transport)

    @classmethod
    def from_environment(cls, **kwargs: Any) -> AsyncBigDataCloudClient:
        """Build a client from ``BIGDATACLOUD_API_KEY``."""
        return cls(_env_key(), **kwargs)

    async def _get(self, endpoint: str, params: dict[str, Any], model: type[T]) -> T:
        path = f"/data/{endpoint}"
        data = await self._transport.get_json(path, clean_params(params))
        return _as_model(model, data, path)

    async def request(self, path: str, params: dict[str, Any] | None = None) -> Any:
        """GET a path under ``/data/`` and return the parsed JSON, unmodelled."""
        target = validate_data_path(path)
        return await self._transport.get_json(target, clean_params(params))

    async def aclose(self) -> None:
        """Close the underlying HTTP connections when this client owns them."""
        await self._transport.aclose()

    async def __aenter__(self) -> AsyncBigDataCloudClient:
        return self

    async def __aexit__(self, *args: object) -> None:
        await self.aclose()

    def __repr__(self) -> str:
        return f"AsyncBigDataCloudClient(base_url={self._transport._base_url!r})"


class IpGeolocationApi:
    """IP Geolocation package. Twelve endpoints."""

    def __init__(self, client: BigDataCloudClient | AsyncBigDataCloudClient):
        self._c = client

    def get(
        self, ip: str | None = None, locality_language: str | None = None
    ) -> IpGeolocationResponse:
        """Geolocation for an IP address. Omit ``ip`` to use the caller's address."""
        return self._c._get(
            "ip-geolocation",
            {"ip": optional_text(ip), "localityLanguage": optional_text(locality_language)},
            IpGeolocationResponse,
        )

    def get_with_confidence_area(
        self, ip: str | None = None, locality_language: str | None = None
    ) -> IpGeolocationWithConfidenceAreaResponse:
        """Geolocation including the confidence-area polygon."""
        return self._c._get(
            "ip-geolocation-with-confidence",
            {"ip": optional_text(ip), "localityLanguage": optional_text(locality_language)},
            IpGeolocationWithConfidenceAreaResponse,
        )

    def get_full(
        self, ip: str | None = None, locality_language: str | None = None
    ) -> IpGeolocationFullResponse:
        """Geolocation including the confidence area and hazard report."""
        return self._c._get(
            "ip-geolocation-full",
            {"ip": optional_text(ip), "localityLanguage": optional_text(locality_language)},
            IpGeolocationFullResponse,
        )

    def get_country_by_ip(
        self, ip: str | None = None, locality_language: str | None = None
    ) -> CountryByIpResponse:
        """Country for an IP address."""
        return self._c._get(
            "country-by-ip",
            {"ip": optional_text(ip), "localityLanguage": optional_text(locality_language)},
            CountryByIpResponse,
        )

    def get_country_info(
        self, country_code: str, locality_language: str | None = None
    ) -> CountryInfoResponse:
        """Country information for an ISO code."""
        return self._c._get(
            "country-info",
            {
                "code": require_text("code", country_code),
                "localityLanguage": optional_text(locality_language),
            },
            CountryInfoResponse,
        )

    def get_hazard_report(self, ip: str | None = None) -> HazardReport:
        """Hazard report for an IP address."""
        return self._c._get("hazard-report", {"ip": optional_text(ip)}, HazardReport)

    def get_user_risk(self, ip: str | None = None) -> UserRiskResponse:
        """Risk assessment for an IP address."""
        return self._c._get("user-risk", {"ip": optional_text(ip)}, UserRiskResponse)

    def get_asn_info(self, asn: str, locality_language: str | None = None) -> AsnInfoShortResponse:
        """Short ASN information."""
        return self._c._get(
            "asn-info",
            {"asn": require_text("asn", asn), "localityLanguage": optional_text(locality_language)},
            AsnInfoShortResponse,
        )

    def get_network_by_ip(
        self, ip: str | None = None, locality_language: str | None = None
    ) -> NetworkByIpResponse:
        """Network information for an IP address."""
        return self._c._get(
            "network-by-ip",
            {"ip": optional_text(ip), "localityLanguage": optional_text(locality_language)},
            NetworkByIpResponse,
        )

    def get_timezone_by_iana_id(
        self,
        iana_time_zone_id: str,
        utc_reference: int | None = None,
        *,
        utc_reference_seconds: int | None = None,
    ) -> TimezoneResponse:
        """Time zone for an IANA id such as ``Australia/Sydney``."""
        return self._c._get(
            "timezone-info",
            {
                "timeZoneId": require_text("timeZoneId", iana_time_zone_id),
                "utcReference": _utc(utc_reference, utc_reference_seconds),
            },
            TimezoneResponse,
        )

    def get_timezone_by_ip(
        self, ip: str | None = None, utc_reference: int | None = None
    ) -> TimezoneResponse:
        """Time zone for an IP address."""
        return self._c._get(
            "timezone-by-ip",
            {"ip": optional_text(ip), "utcReference": optional_int("utcReference", utc_reference)},
            TimezoneResponse,
        )

    def parse_user_agent(self, user_agent_string: str) -> UserAgentResponse:
        """Parse a user-agent string."""
        return self._c._get(
            "user-agent-info",
            {"userAgentRaw": require_text("userAgentRaw", user_agent_string)},
            UserAgentResponse,
        )


class ReverseGeocodingApi:
    """Reverse Geocoding package. Three endpoints."""

    def __init__(self, client: BigDataCloudClient | AsyncBigDataCloudClient):
        self._c = client

    def reverse_geocode(
        self, latitude: float, longitude: float, locality_language: str | None = None
    ) -> ReverseGeocodeResponse:
        """Locality for a latitude and longitude."""
        check_coords(latitude, longitude)
        return self._c._get(
            "reverse-geocode",
            {
                "latitude": latitude,
                "longitude": longitude,
                "localityLanguage": optional_text(locality_language),
            },
            ReverseGeocodeResponse,
        )

    def reverse_geocode_with_timezone(
        self, latitude: float, longitude: float, locality_language: str | None = None
    ) -> ReverseGeocodeWithTimezoneResponse:
        """Locality and time zone for a latitude and longitude."""
        check_coords(latitude, longitude)
        return self._c._get(
            "reverse-geocode-with-timezone",
            {
                "latitude": latitude,
                "longitude": longitude,
                "localityLanguage": optional_text(locality_language),
            },
            ReverseGeocodeWithTimezoneResponse,
        )

    def get_timezone_by_location(
        self, latitude: float, longitude: float, utc_reference: int | None = None
    ) -> TimezoneResponse:
        """Time zone for a latitude and longitude."""
        check_coords(latitude, longitude)
        return self._c._get(
            "timezone-by-location",
            {
                "latitude": latitude,
                "longitude": longitude,
                "utcReference": optional_int("utcReference", utc_reference),
            },
            TimezoneResponse,
        )


class VerificationApi:
    """Phone and email verification. Three endpoints."""

    def __init__(self, client: BigDataCloudClient | AsyncBigDataCloudClient):
        self._c = client

    def validate_phone(
        self, phone_number: str, country_code: str, locality_language: str | None = None
    ) -> PhoneValidationResponse:
        """Validate a phone number. ``country_code`` is required, for example ``us``."""
        return self._c._get(
            "phone-number-validate",
            {
                "number": require_text("number", phone_number),
                "countryCode": require_text("countryCode", country_code),
                "localityLanguage": optional_text(locality_language),
            },
            PhoneValidationResponse,
        )

    def validate_phone_by_ip(
        self,
        phone_number: str,
        ip: str | None = None,
        locality_language: str | None = None,
    ) -> PhoneValidationByIpResponse:
        """Validate a phone number. Omit ``ip`` to use the caller's address."""
        return self._c._get(
            "phone-number-validate-by-ip",
            {
                "number": require_text("number", phone_number),
                "ip": optional_text(ip),
                "localityLanguage": optional_text(locality_language),
            },
            PhoneValidationByIpResponse,
        )

    def verify_email(self, email_address: str) -> EmailVerificationResponse:
        """Verify an email address."""
        return self._c._get(
            "email-verify",
            {"emailAddress": require_text("emailAddress", email_address)},
            EmailVerificationResponse,
        )


class NetworkEngineeringApi:
    """Network Engineering package. Eight endpoints."""

    def __init__(self, client: BigDataCloudClient | AsyncBigDataCloudClient):
        self._c = client

    def get_asn_info_full(
        self,
        asn: str,
        locality_language: str | None = None,
        peers_cap: int | None = None,
    ) -> AsnInfoResponse:
        """Extended ASN information, including peers and transit."""
        return self._c._get(
            "asn-info-full",
            {
                "asn": require_text("asn", asn),
                "localityLanguage": optional_text(locality_language),
                "peersCap": optional_int("peersCap", peers_cap, maximum=_MAX_PEERS_CAP),
            },
            AsnInfoResponse,
        )

    def get_asn_info_extended(
        self,
        asn: str,
        locality_language: str | None = None,
        peers_cap: int | None = None,
    ) -> AsnInfoResponse:
        """Deprecated alias of :meth:`get_asn_info_full`."""
        warnings.warn(
            "get_asn_info_extended is deprecated; use get_asn_info_full",
            DeprecationWarning,
            stacklevel=2,
        )
        return self.get_asn_info_full(asn, locality_language, peers_cap)

    def get_receiving_from(
        self,
        asn: str,
        batch_size: int = 10,
        offset: int = 0,
        locality_language: str | None = None,
    ) -> AsnPeersResponse:
        """One page of upstream providers. ``batch_size`` and ``offset`` are required by the API."""
        batch, skip = _required_page(batch_size, offset)
        return self._c._get(
            "asn-info-receiving-from",
            {
                "asn": require_text("asn", asn),
                "batchSize": batch,
                "offset": skip,
                "localityLanguage": optional_text(locality_language),
            },
            AsnPeersResponse,
        )

    def get_transit_to(
        self,
        asn: str,
        batch_size: int = 10,
        offset: int = 0,
        locality_language: str | None = None,
    ) -> AsnTransitResponse:
        """One page of downstream peers. ``batch_size`` and ``offset`` are required by the API."""
        batch, skip = _required_page(batch_size, offset)
        return self._c._get(
            "asn-info-transit-to",
            {
                "asn": require_text("asn", asn),
                "batchSize": batch,
                "offset": skip,
                "localityLanguage": optional_text(locality_language),
            },
            AsnTransitResponse,
        )

    def get_asn_rank_list(
        self,
        batch_size: int | None = None,
        offset: int | None = None,
        *,
        sort: str | None = None,
        order: str | None = None,
        locality_language: str | None = None,
    ) -> AsnRankListResponse:
        """One page of ASNs ranked by announced IPv4 space."""
        return self._c._get(
            "asn-rank-list",
            {
                "batchSize": optional_int("batchSize", batch_size, maximum=_MAX_LIST_BATCH),
                "offset": optional_int("offset", offset),
                "sort": optional_text(sort),
                "order": optional_text(order),
                "localityLanguage": optional_text(locality_language),
            },
            AsnRankListResponse,
        )

    def get_bgp_prefixes(
        self,
        asn: str | None = None,
        ipv4: bool | None = None,
        batch_size: int | None = None,
        offset: int | None = None,
        *,
        bogons_only: bool | None = None,
        sort: str | None = None,
        order: str | None = None,
        locality_language: str | None = None,
    ) -> PrefixesListResponse:
        """One page of active BGP prefixes."""
        return self._c._get(
            "prefixes-list",
            {
                "asn": optional_text(asn),
                "isv4": ipv4,
                "bogonsOnly": bogons_only,
                "batchSize": optional_int("batchSize", batch_size, maximum=_MAX_LIST_BATCH),
                "offset": optional_int("offset", offset),
                "sort": optional_text(sort),
                "order": optional_text(order),
                "localityLanguage": optional_text(locality_language),
            },
            PrefixesListResponse,
        )

    def get_address_space_stats_ipv4(self) -> AddressSpaceStatsIpv4Response:
        """IPv4 address-space totals. This endpoint takes no parameters."""
        return self._c._get("address-space-stats-ipv4", {}, AddressSpaceStatsIpv4Response)

    def get_networks_by_cidr(
        self,
        cidr: str,
        locality_language: str | None = None,
        *,
        depth_limit: int | None = None,
        subnets_batch_size: int | None = None,
        subnets_offset: int | None = None,
    ) -> NetworkByCidrResponse:
        """Networks announced inside a CIDR range."""
        return self._c._get(
            "network-by-cidr",
            {
                "cidr": require_text("cidr", cidr),
                "depthLimit": optional_int("depthLimit", depth_limit),
                "localityLanguage": optional_text(locality_language),
                "subnetsBatchSize": optional_int(
                    "subnetsBatchSize", subnets_batch_size, maximum=_MAX_SUBNETS_BATCH
                ),
                "subnetsOffset": optional_int("subnetsOffset", subnets_offset),
            },
            NetworkByCidrResponse,
        )

    def get_tor_exit_nodes(
        self,
        batch_size: int | None = None,
        offset: int | None = None,
        *,
        sort: str | None = None,
        order: str | None = None,
        locality_language: str | None = None,
    ) -> TorExitNodesResponse:
        """One page of geolocated Tor exit nodes."""
        return self._c._get(
            "tor-exit-nodes-list",
            {
                "batchSize": optional_int("batchSize", batch_size, maximum=_MAX_LIST_BATCH),
                "offset": optional_int("offset", offset),
                "sort": optional_text(sort),
                "order": optional_text(order),
                "localityLanguage": optional_text(locality_language),
            },
            TorExitNodesResponse,
        )


def _coro(value: Any) -> Any:
    """The async client's ``_get`` returns a coroutine. The annotation says so."""
    return value


class AsyncIpGeolocationApi:
    """IP Geolocation methods for :class:`AsyncBigDataCloudClient`.

    Each method returns a coroutine. Validation still runs when the method is
    called, before the caller awaits.
    """

    def __init__(self, client: AsyncBigDataCloudClient) -> None:
        self._api = IpGeolocationApi(client)

    def get(
        self, ip: str | None = None, locality_language: str | None = None
    ) -> Coroutine[Any, Any, IpGeolocationResponse]:
        return _coro(self._api.get(ip, locality_language))

    def get_with_confidence_area(
        self, ip: str | None = None, locality_language: str | None = None
    ) -> Coroutine[Any, Any, IpGeolocationWithConfidenceAreaResponse]:
        return _coro(self._api.get_with_confidence_area(ip, locality_language))

    def get_full(
        self, ip: str | None = None, locality_language: str | None = None
    ) -> Coroutine[Any, Any, IpGeolocationFullResponse]:
        return _coro(self._api.get_full(ip, locality_language))

    def get_country_by_ip(
        self, ip: str | None = None, locality_language: str | None = None
    ) -> Coroutine[Any, Any, CountryByIpResponse]:
        return _coro(self._api.get_country_by_ip(ip, locality_language))

    def get_country_info(
        self, country_code: str, locality_language: str | None = None
    ) -> Coroutine[Any, Any, CountryInfoResponse]:
        return _coro(self._api.get_country_info(country_code, locality_language))

    def get_hazard_report(self, ip: str | None = None) -> Coroutine[Any, Any, HazardReport]:
        return _coro(self._api.get_hazard_report(ip))

    def get_user_risk(self, ip: str | None = None) -> Coroutine[Any, Any, UserRiskResponse]:
        return _coro(self._api.get_user_risk(ip))

    def get_asn_info(
        self, asn: str, locality_language: str | None = None
    ) -> Coroutine[Any, Any, AsnInfoShortResponse]:
        return _coro(self._api.get_asn_info(asn, locality_language))

    def get_network_by_ip(
        self, ip: str | None = None, locality_language: str | None = None
    ) -> Coroutine[Any, Any, NetworkByIpResponse]:
        return _coro(self._api.get_network_by_ip(ip, locality_language))

    def get_timezone_by_iana_id(
        self,
        iana_time_zone_id: str,
        utc_reference: int | None = None,
        *,
        utc_reference_seconds: int | None = None,
    ) -> Coroutine[Any, Any, TimezoneResponse]:
        if utc_reference_seconds is not None:
            warnings.warn(
                "utc_reference_seconds is deprecated; use utc_reference",
                DeprecationWarning,
                stacklevel=2,
            )
            if utc_reference is None:
                utc_reference = utc_reference_seconds
        return _coro(self._api.get_timezone_by_iana_id(iana_time_zone_id, utc_reference))

    def get_timezone_by_ip(
        self, ip: str | None = None, utc_reference: int | None = None
    ) -> Coroutine[Any, Any, TimezoneResponse]:
        return _coro(self._api.get_timezone_by_ip(ip, utc_reference))

    def parse_user_agent(self, user_agent_string: str) -> Coroutine[Any, Any, UserAgentResponse]:
        return _coro(self._api.parse_user_agent(user_agent_string))


class AsyncReverseGeocodingApi:
    """Reverse geocoding methods for :class:`AsyncBigDataCloudClient`."""

    def __init__(self, client: AsyncBigDataCloudClient) -> None:
        self._api = ReverseGeocodingApi(client)

    def reverse_geocode(
        self, latitude: float, longitude: float, locality_language: str | None = None
    ) -> Coroutine[Any, Any, ReverseGeocodeResponse]:
        return _coro(self._api.reverse_geocode(latitude, longitude, locality_language))

    def reverse_geocode_with_timezone(
        self, latitude: float, longitude: float, locality_language: str | None = None
    ) -> Coroutine[Any, Any, ReverseGeocodeWithTimezoneResponse]:
        return _coro(
            self._api.reverse_geocode_with_timezone(latitude, longitude, locality_language)
        )

    def get_timezone_by_location(
        self, latitude: float, longitude: float, utc_reference: int | None = None
    ) -> Coroutine[Any, Any, TimezoneResponse]:
        return _coro(self._api.get_timezone_by_location(latitude, longitude, utc_reference))


class AsyncVerificationApi:
    """Phone and email methods for :class:`AsyncBigDataCloudClient`."""

    def __init__(self, client: AsyncBigDataCloudClient) -> None:
        self._api = VerificationApi(client)

    def validate_phone(
        self, phone_number: str, country_code: str, locality_language: str | None = None
    ) -> Coroutine[Any, Any, PhoneValidationResponse]:
        return _coro(self._api.validate_phone(phone_number, country_code, locality_language))

    def validate_phone_by_ip(
        self,
        phone_number: str,
        ip: str | None = None,
        locality_language: str | None = None,
    ) -> Coroutine[Any, Any, PhoneValidationByIpResponse]:
        return _coro(self._api.validate_phone_by_ip(phone_number, ip, locality_language))

    def verify_email(self, email_address: str) -> Coroutine[Any, Any, EmailVerificationResponse]:
        return _coro(self._api.verify_email(email_address))


class AsyncNetworkEngineeringApi:
    """Network engineering methods for :class:`AsyncBigDataCloudClient`."""

    def __init__(self, client: AsyncBigDataCloudClient) -> None:
        self._api = NetworkEngineeringApi(client)

    def get_asn_info_full(
        self,
        asn: str,
        locality_language: str | None = None,
        peers_cap: int | None = None,
    ) -> Coroutine[Any, Any, AsnInfoResponse]:
        return _coro(self._api.get_asn_info_full(asn, locality_language, peers_cap))

    def get_asn_info_extended(
        self,
        asn: str,
        locality_language: str | None = None,
        peers_cap: int | None = None,
    ) -> Coroutine[Any, Any, AsnInfoResponse]:
        warnings.warn(
            "get_asn_info_extended is deprecated; use get_asn_info_full",
            DeprecationWarning,
            stacklevel=2,
        )
        return _coro(self._api.get_asn_info_full(asn, locality_language, peers_cap))

    def get_receiving_from(
        self,
        asn: str,
        batch_size: int = 10,
        offset: int = 0,
        locality_language: str | None = None,
    ) -> Coroutine[Any, Any, AsnPeersResponse]:
        return _coro(self._api.get_receiving_from(asn, batch_size, offset, locality_language))

    def get_transit_to(
        self,
        asn: str,
        batch_size: int = 10,
        offset: int = 0,
        locality_language: str | None = None,
    ) -> Coroutine[Any, Any, AsnTransitResponse]:
        return _coro(self._api.get_transit_to(asn, batch_size, offset, locality_language))

    def get_asn_rank_list(
        self,
        batch_size: int | None = None,
        offset: int | None = None,
        *,
        sort: str | None = None,
        order: str | None = None,
        locality_language: str | None = None,
    ) -> Coroutine[Any, Any, AsnRankListResponse]:
        return _coro(
            self._api.get_asn_rank_list(
                batch_size,
                offset,
                sort=sort,
                order=order,
                locality_language=locality_language,
            )
        )

    def get_bgp_prefixes(
        self,
        asn: str | None = None,
        ipv4: bool | None = None,
        batch_size: int | None = None,
        offset: int | None = None,
        *,
        bogons_only: bool | None = None,
        sort: str | None = None,
        order: str | None = None,
        locality_language: str | None = None,
    ) -> Coroutine[Any, Any, PrefixesListResponse]:
        return _coro(
            self._api.get_bgp_prefixes(
                asn,
                ipv4,
                batch_size,
                offset,
                bogons_only=bogons_only,
                sort=sort,
                order=order,
                locality_language=locality_language,
            )
        )

    def get_address_space_stats_ipv4(
        self,
    ) -> Coroutine[Any, Any, AddressSpaceStatsIpv4Response]:
        return _coro(self._api.get_address_space_stats_ipv4())

    def get_networks_by_cidr(
        self,
        cidr: str,
        locality_language: str | None = None,
        *,
        depth_limit: int | None = None,
        subnets_batch_size: int | None = None,
        subnets_offset: int | None = None,
    ) -> Coroutine[Any, Any, NetworkByCidrResponse]:
        return _coro(
            self._api.get_networks_by_cidr(
                cidr,
                locality_language,
                depth_limit=depth_limit,
                subnets_batch_size=subnets_batch_size,
                subnets_offset=subnets_offset,
            )
        )

    def get_tor_exit_nodes(
        self,
        batch_size: int | None = None,
        offset: int | None = None,
        *,
        sort: str | None = None,
        order: str | None = None,
        locality_language: str | None = None,
    ) -> Coroutine[Any, Any, TorExitNodesResponse]:
        return _coro(
            self._api.get_tor_exit_nodes(
                batch_size,
                offset,
                sort=sort,
                order=order,
                locality_language=locality_language,
            )
        )
