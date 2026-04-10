# Changelog

All notable changes to the `bigdatacloud` Python SDK will be documented here.

This project follows [Semantic Versioning](https://semver.org/).

---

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

---

## [1.0.0] - 2026-04-10

### Initial Release
- Full typed client with 4 API groups: IP Geolocation, Reverse Geocoding, Verification, Network Engineering
- GraphQL interface with typed query builders for all 4 packages
- `split_into_polygons()` helper for multi-polygon confidence areas
- `BigDataCloudClient.from_environment()` factory reading `BIGDATACLOUD_API_KEY`
- Context manager support
- 5 sample scripts verified against live API
