# BigDataCloud Python SDK

Official Python client for the [BigDataCloud](https://www.bigdatacloud.com) APIs: IP geolocation, reverse geocoding, phone and email verification, and network engineering, including GraphQL.

[![PyPI](https://img.shields.io/pypi/v/bigdatacloud)](https://pypi.org/project/bigdatacloud/)
[![CI](https://github.com/bigdatacloudapi/bigdatacloud-python/actions/workflows/ci.yml/badge.svg)](https://github.com/bigdatacloudapi/bigdatacloud-python/actions/workflows/ci.yml)
[![Licence: MIT](https://img.shields.io/badge/Licence-MIT-yellow.svg)](LICENSE)

## Get an API key

Create a free key at [bigdatacloud.com/login](https://www.bigdatacloud.com/login). No credit card is required. The key is shown in the dashboard under Account, then Credentials.

## Install

```bash
pip install bigdatacloud
```

Requires Python 3.11 or newer, and httpx 0.29 or newer.

## Quick start

The client reads `BIGDATACLOUD_API_KEY` from the environment.

```python
from bigdatacloud import BigDataCloudClient
client = BigDataCloudClient.from_environment()
geo = client.ip_geolocation.get("54.91.86.70")
print(geo.country.name, geo.location.city)
```

The same methods exist on `AsyncBigDataCloudClient`. Await each call, and close the client with `async with`:

```python
import asyncio
from bigdatacloud import AsyncBigDataCloudClient

async def main():
    async with AsyncBigDataCloudClient.from_environment() as client:
        geo = await client.ip_geolocation.get("54.91.86.70")
        print(geo.country.name, geo.location.city)

asyncio.run(main())
```

## Authentication

Set the key in the environment, or pass it to the constructor. The SDK sends it on the `x-bdc-key` header and does not put it in the URL.

```bash
export BIGDATACLOUD_API_KEY=your-key-here
```

Do not put the key in browser or mobile-app code. The keyed API is for server-side use. For browsers and apps, use the keyless client libraries on the [SDK page](https://www.bigdatacloud.com/docs/sdks): JavaScript, React, Vue, React Native, Swift, Kotlin, and Flutter.

`BigDataCloudClient` also accepts `base_url` (default `https://api-bdc.net`), `timeout` (default 30 seconds for the whole attempt, including the response body), `max_retries` (default 2, so three attempts in total), and an `httpx` client. The base URL must be `https`, except `http` on `localhost`, `127.0.0.1`, or `[::1]`. Retries apply to idempotent GETs, and only after a network error or any 5xx response. A 429 or any other 4xx is not retried, and neither is GraphQL POST. Redirects are not followed. A client you supply is not closed by the SDK.

## All endpoints

Optional parameters are sent only when you set them. The server applies its own defaults. `batch_size` and `offset` on `get_receiving_from` and `get_transit_to` are required, and default to 10 and 0 here.

| Group | Method | Endpoint | Docs |
|---|---|---|---|
| ipGeolocation | `get_asn_info` | `/data/asn-info` | [docs](https://www.bigdatacloud.com/docs/ip-geolocation/asn-short-info-api) |
| ipGeolocation | `get_country_by_ip` | `/data/country-by-ip` | [docs](https://www.bigdatacloud.com/docs/ip-geolocation/country-by-ip-address-api) |
| ipGeolocation | `get_country_info` | `/data/country-info` | [docs](https://www.bigdatacloud.com/docs/ip-geolocation/country-info-api) |
| ipGeolocation | `get_hazard_report` | `/data/hazard-report` | [docs](https://www.bigdatacloud.com/docs/ip-geolocation/hazard-report-api) |
| ipGeolocation | `get` | `/data/ip-geolocation` | [docs](https://www.bigdatacloud.com/docs/ip-geolocation/ip-address-geolocation-api) |
| ipGeolocation | `get_full` | `/data/ip-geolocation-full` | [docs](https://www.bigdatacloud.com/docs/ip-geolocation/ip-address-geolocation-with-confidence-area-and-hazard-report-api) |
| ipGeolocation | `get_with_confidence_area` | `/data/ip-geolocation-with-confidence` | [docs](https://www.bigdatacloud.com/docs/ip-geolocation/ip-address-geolocation-with-confidence-area-api) |
| ipGeolocation | `get_network_by_ip` | `/data/network-by-ip` | [docs](https://www.bigdatacloud.com/docs/ip-geolocation/network-by-ip-address-api) |
| ipGeolocation | `get_timezone_by_ip` | `/data/timezone-by-ip` | [docs](https://www.bigdatacloud.com/docs/ip-geolocation/timezone-by-ip-address-api) |
| ipGeolocation | `get_timezone_by_iana_id` | `/data/timezone-info` | [docs](https://www.bigdatacloud.com/docs/ip-geolocation/timezone-info-api) |
| ipGeolocation | `parse_user_agent` | `/data/user-agent-info` | [docs](https://www.bigdatacloud.com/docs/ip-geolocation/user-agent-parser-api) |
| ipGeolocation | `get_user_risk` | `/data/user-risk` | [docs](https://www.bigdatacloud.com/docs/ip-geolocation/user-risk-api) |
| networkEngineering | `get_asn_info_full` | `/data/asn-info-full` | [docs](https://www.bigdatacloud.com/docs/network-engineering/asn-info-extended-api) |
| networkEngineering | `get_receiving_from` | `/data/asn-info-receiving-from` | [docs](https://www.bigdatacloud.com/docs/network-engineering/asn-info-receiving-from) |
| networkEngineering | `get_transit_to` | `/data/asn-info-transit-to` | [docs](https://www.bigdatacloud.com/docs/network-engineering/asn-info-transit-to) |
| networkEngineering | `get_asn_rank_list` | `/data/asn-rank-list` | [docs](https://www.bigdatacloud.com/docs/network-engineering/asn-rank-list) |
| networkEngineering | `get_bgp_prefixes` | `/data/prefixes-list` | [docs](https://www.bigdatacloud.com/docs/network-engineering/bgp-active-prefixes-api) |
| networkEngineering | `get_address_space_stats_ipv4` | `/data/address-space-stats-ipv4` | [docs](https://www.bigdatacloud.com/docs/network-engineering/ipv4-address-space-monitoring-api) |
| networkEngineering | `get_networks_by_cidr` | `/data/network-by-cidr` | [docs](https://www.bigdatacloud.com/docs/network-engineering/networks-by-cidr-api) |
| networkEngineering | `get_tor_exit_nodes` | `/data/tor-exit-nodes-list` | [docs](https://www.bigdatacloud.com/docs/network-engineering/tor-exit-nodes-geolocated-api) |
| verification | `verify_email` | `/data/email-verify` | [docs](https://www.bigdatacloud.com/docs/phone-email-verification/email-verify-api) |
| verification | `validate_phone` | `/data/phone-number-validate` | [docs](https://www.bigdatacloud.com/docs/phone-email-verification/phone-number-validation-api) |
| verification | `validate_phone_by_ip` | `/data/phone-number-validate-by-ip` | [docs](https://www.bigdatacloud.com/docs/phone-email-verification/phone-number-validation-by-ip-address-api) |
| reverseGeocoding | `reverse_geocode` | `/data/reverse-geocode` | [docs](https://www.bigdatacloud.com/docs/reverse-geocoding/reverse-geocode-to-city-api) |
| reverseGeocoding | `reverse_geocode_with_timezone` | `/data/reverse-geocode-with-timezone` | [docs](https://www.bigdatacloud.com/docs/reverse-geocoding/reverse-geocode-with-timezone) |
| reverseGeocoding | `get_timezone_by_location` | `/data/timezone-by-location` | [docs](https://www.bigdatacloud.com/docs/reverse-geocoding/timezone-by-location-api) |

Omit `ip` on an IP endpoint to look up the caller. Latitude must be between -90 and 90, and longitude between -180 and 180. `batch_size` is rejected above the documented maximum (50 for peer pages and `peers_cap`, 1000 for the list endpoints, 20 for `subnets_batch_size`).

## Common recipes

Confidence areas can contain several polygons in one flat list. Split them before drawing:

```python
from bigdatacloud import split_into_polygons
geo = client.ip_geolocation.get_with_confidence_area("54.91.86.70")
for ring in split_into_polygons(geo.confidence_area):
    print(len(ring), ring[0].latitude, ring[0].longitude)
```

Read up to three pages of the ASN rank list. `batch_size` can be as high as 1000:

```python
offset = 0
for _page in range(3):
    page = client.network_engineering.get_asn_rank_list(batch_size=100, offset=offset)
    if not page.asns:
        break
    for row in page.asns:
        print(row.rank, row.asn, row.organisation)
    offset += len(page.asns)
```

Hazard report, including anycast:

```python
hazard = client.ip_geolocation.get_hazard_report("54.91.86.70")
print(hazard.is_known_as_vpn, hazard.hosting_likelihood, hazard.is_anycast)
```

Reverse geocoding:

```python
place = client.reverse_geocoding.reverse_geocode(-34.93129, 138.59669)
print(place.city, place.principal_subdivision, place.country_name)
```

## Errors

| kind | When |
|---|---|
| `Configuration` | No API key, or an argument rejected before the request |
| `InvalidKey` | 403 whose description is "access denied or your quota limit has been exceeded" (missing, invalid, or not-entitled key). GraphQL can return that sentence with HTTP 500 |
| `QuotaExceeded` | 403 whose description contains both "monthly" and "reached" |
| `AccessDenied` | any other 403 |
| `NotFound` | 404 |
| `InvalidRequest` | 400, 401, 405, 406, and other 4xx responses |
| `Server` | 5xx after retries |
| `Network` | Connection failure or timeout |

```python
from bigdatacloud.errors import BigDataCloudError, QuotaExceededError
try:
    geo = client.ip_geolocation.get("54.91.86.70")
except QuotaExceededError as err:
    print(err.description)
except BigDataCloudError as err:
    print(err.kind, err.status_code)
```

The key is removed from exception text and replaced with `[redacted]`. No prefix of the key remains.

## Raw and extra fields

Each typed object keeps the parsed JSON on `raw` and any field the model does not know on `extra`. Nested objects do the same. Missing booleans and numbers stay `None`.

```python
geo = client.ip_geolocation.get("54.91.86.70")
print(geo.raw["ip"])
print(geo.extra.get("zzUnknownFutureField"))
print(geo.country.extra)
```

## GraphQL

GraphQL is available on `client.graphql`. It uses the same `x-bdc-key` header. Roots:

| Schema | Roots |
|---|---|
| `ip-geolocation` | `ip_data`, `country_info`, `user_agent`, `asn_info`, `timezone_info` |
| `reverse-geocoding` | `location_data` |
| `phone-email` | `email_verification`, `phone_number` |
| `network-engineering` | `ipv4`, `asn_info_full`, `inetnum`, `network_by_ip` |

```python
result = client.graphql.ip_geolocation.ip_data(
    "54.91.86.70",
    lambda q: q.locality().country(lambda c: c.flag_emoji()).confidence(),
)
print(result["locality"]["city"])
```

Typed helpers send argument values as GraphQL variables (`$ip: String` and the same name in `variables`). The selection set stays in the document. `client.graphql(schema, query, variables)` sends a document exactly as you wrote it. On `AsyncBigDataCloudClient`, the same methods return coroutines. They check arguments before the caller awaits. The hazard-report helper does not request `isAnycast`; read that flag from `get_hazard_report` or `get_full`. `inetnum` defaults to `__typename` because its field list is not in the REST manifest. Pass `selection=` when you know the fields you need.

## Versioning and changelog

This package follows [semantic versioning](https://semver.org/). See [CHANGELOG.md](CHANGELOG.md). The version string lives in `pyproject.toml` and is what the `User-Agent` header reports.

## Support and licence

Questions: [support@bigdatacloud.com](mailto:support@bigdatacloud.com).

API documentation: [bigdatacloud.com/docs](https://www.bigdatacloud.com/docs).

Released under the MIT licence. See [LICENSE](LICENSE).

## Contributing

```bash
python -m pip install -e ".[dev]" build twine ruff
python -m ruff check bigdatacloud tests samples
python -m ruff format --check bigdatacloud tests samples
python -m pytest -m "not live"
python3 scripts/sdk_coverage_check.py --manifest endpoints.json --src bigdatacloud --docs README.md --docs samples --docs tests
python -m build && twine check dist/*
```

Live tests run only when `BIGDATACLOUD_API_KEY` is set. They are skipped otherwise.
