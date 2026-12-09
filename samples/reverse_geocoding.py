#!/usr/bin/env python3
"""Reverse geocoding sample. Covers every method in the group.

Run: python samples/reverse_geocoding.py
Requires: BIGDATACLOUD_API_KEY
"""

from bigdatacloud import EXAMPLE_LATITUDE, EXAMPLE_LONGITUDE, BigDataCloudClient

client = BigDataCloudClient.from_environment()

print("=== Reverse geocode ===")
place = client.reverse_geocoding.reverse_geocode(EXAMPLE_LATITUDE, EXAMPLE_LONGITUDE)
print(place.city, place.locality, place.principal_subdivision, place.country_name)
print(place.csd_code, place.fips.state if place.fips else None)

print("\n=== Reverse geocode with time zone ===")
with_zone = client.reverse_geocoding.reverse_geocode_with_timezone(
    EXAMPLE_LATITUDE, EXAMPLE_LONGITUDE
)
print(with_zone.country_name)
if with_zone.time_zone:
    print(
        with_zone.time_zone.iana_time_id,
        with_zone.time_zone.utc_offset,
        with_zone.time_zone.utc_time,
    )

print("\n=== Time zone by location ===")
zone = client.reverse_geocoding.get_timezone_by_location(EXAMPLE_LATITUDE, EXAMPLE_LONGITUDE)
print(zone.iana_time_id, zone.display_name, zone.local_time)

client.close()
