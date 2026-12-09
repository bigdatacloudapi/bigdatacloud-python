# Changelog

All notable changes to the `bigdatacloud` Python SDK are documented here.

This project follows [Semantic Versioning](https://semver.org/).

## [2.0.0] - 2026-12-08

### Added

- `AsyncBigDataCloudClient` with the same groups and methods as the synchronous client, including `async with`.
- `get_address_space_stats_ipv4` for IPv4 address-space monitoring.
- Optional parameters that the public API already accepts: `peers_cap`, `sort`, `order`, `bogons_only`, `depth_limit`, `subnets_batch_size`, `subnets_offset`, `utc_reference`, and `locality_language` on the endpoints that document them.
- Every documented response field, including `is_anycast`, `mail_server_domain`, `deployment_extent_km`, user-agent version parts, and the nested locality, FIPS, carrier, and CIDR fields.
- `raw` and `extra` on every typed object, so a field the SDK does not model yet is still reachable. Missing booleans and numbers stay `None`.
- Typed errors with a stable `kind`: `Configuration`, `InvalidKey`, `QuotaExceeded`, `AccessDenied`, `NotFound`, `InvalidRequest`, `Server`, and `Network`.
- GraphQL roots `asn_info`, `ipv4`, and `inetnum`, plus `client.graphql(schema, query, variables)`.
- `AsyncGraphQLClient`, used by `AsyncBigDataCloudClient`. Its methods return coroutines and check arguments before the caller awaits.
- CI type-checks a sync and async usage snippet with mypy.
- Retries for idempotent GETs on network errors and any 5xx response. The default is three attempts in total.
- GitHub Actions CI, Dependabot, and a release workflow. The release job is gated by the `release` environment and does not publish on its own.

### Changed

- The API key is sent on the `x-bdc-key` header. Python 3.11 is the minimum supported version.
- The default base URL is `https://api-bdc.net`. A `base_url` that still ends in `/data` continues to work.
- Optional query parameters are omitted unless the caller sets them. The server applies its documented defaults.
- `get_receiving_from` and `get_transit_to` default `batch_size` to 10 and `offset` to 0, which the API requires.
- `validate_phone_by_ip` and `get_network_by_ip` take an optional `ip`. Omitting it means the caller's address.
- `get_timezone_by_iana_id` names its second argument `utc_reference`. The old keyword `utc_reference_seconds` still works and warns.
- The `User-Agent` version is read from the installed distribution, which comes from `pyproject.toml`.
- HTTP 401, 405, and 406 are `InvalidRequest`. The API does not use HTTP 401 for a bad key.
- A 403 whose description contains both "monthly" and "reached" is `QuotaExceeded`. The sentence "access denied or your quota limit has been exceeded" is `InvalidKey`. Any other 403 is `AccessDenied`.
- GraphQL failures are `BigDataCloudError` values with a `kind`. The hazard-report selection includes `securityThreat` and `userRisk`, and does not request `isAnycast`.
- GraphQL helpers send argument values as variables. Selection sets are unchanged.
- `AsyncBigDataCloudClient` REST group methods are annotated as coroutines. Its GraphQL methods return coroutines and check arguments before the caller awaits.
- Development extras require pytest 9.2.0 or newer and mypy 2.4.1 or newer.
- The documented phone example is `+61491570006` with country code `au`. Validation by IP uses the same international number.

### Deprecated

- `network_engineering.get_asn_info_extended` is a deprecated alias of `get_asn_info_full`.

### Breaking

- Page sizes: version 1.x sent `batchSize=25` (15 for the rank list). This version omits the parameter unless you set it, so the server default of 10 applies. Callers that step `offset` by 25 skip rows.
- `from bigdatacloud.client import BigDataCloudException` and `from bigdatacloud.models.network import HazardReportResponse` raise `ImportError`.
- `BigDataCloudException`'s constructor signature has changed.
- Removed `client.request()`. The package covers exactly the 26 public endpoints.
- Requires httpx 0.29 or newer. Earlier httpx releases are no longer accepted.

### Removed

- `get_all_countries`, which called the undocumented countries list. There is no alias.
- Undocumented `Location.country_name`, `Location.country_code`, `Network.type`, and `Network.hosting_likelihood`. If a response still includes them, they remain on `extra`.

### Fixed

- GraphQL selections now use fields that exist on the live schema. `countryInfo` asks for currency `code`, `isoName`, `numericCode` and `minorUnits`. `timezoneInfo` includes `effectiveTimeZoneFull` and `effectiveTimeZoneShort` and no longer asks for `utcTime`. `ipV4` selects `total`, `announced` and `bogon`.
- `False` and `0` are no longer treated as missing while decoding.
- Hazard flags no longer default to `False`, and counts no longer default to `0`.

### Security

- The API key is no longer placed in the query string, including GraphQL. Exception text and stored response bodies are redacted so the full key cannot appear.

## [1.1.1] - 2026-04-11

### Fixed

- Error responses surface the API `description` field.
- GraphQL responses with an empty `errors` array, a missing `message`, or a non-JSON body raise a typed exception instead of an `IndexError` or `ValueError`.

## [1.1.0] - 2026-04-11

### Breaking Changes

- `validate_phone(number, country_code)` — `country_code` is now a required positional argument (was optional). Callers that omitted it will now get a `ValueError` with a clear message instead of a 400 from the API.
- `validate_phone_by_ip(number, ip)` — `ip` is now a required positional argument (was optional). Passing the server's IP silently was a footgun in cloud environments.

### Added

- `samples/ip_geolocation.py` now covers all 13 IP Geolocation endpoints (previously covered 11).
  - Added: `get_all_countries()` (endpoint: `countries`)
  - Added: `get_timezone_by_iana_id()` (endpoint: `timezone-info`)

### Fixed

- `validate_phone` without `country_code` no longer silently falls back to the server's IP for country detection, which returned wrong results in cloud/server environments.

## [1.0.0] - 2026-04-10

### Initial Release

- Full typed client with 4 API groups: IP Geolocation, Reverse Geocoding, Verification, Network Engineering
- GraphQL interface with typed query builders for all 4 packages
- `split_into_polygons()` helper for multi-polygon confidence areas
- `BigDataCloudClient.from_environment()` factory reading `BIGDATACLOUD_API_KEY`
- Context manager support
- 5 sample scripts verified against live API
