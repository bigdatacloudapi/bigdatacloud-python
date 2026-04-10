#!/usr/bin/env python3
"""BigDataCloud — Reverse Geocoding Sample
Run: python samples/reverse_geocoding.py
Requires: BIGDATACLOUD_API_KEY environment variable
"""
from bigdatacloud import BigDataCloudClient

client = BigDataCloudClient.from_environment()

# 1. Reverse Geocode
print("=== Reverse Geocode ===")
r = client.reverse_geocoding.reverse_geocode(-33.8688, 151.2093)
print(f"City:        {r.city}")
print(f"Locality:    {r.locality}")
print(f"Subdivision: {r.principal_subdivision} ({r.principal_subdivision_code})")
print(f"Country:     {r.country_name} ({r.country_code})")
print(f"Postcode:    {r.postcode}")
print(f"Plus Code:   {r.plus_code}")
print(f"Continent:   {r.continent} ({r.continent_code})")
if r.locality_info and r.locality_info.administrative:
    print("Administrative hierarchy:")
    for item in r.locality_info.administrative:
        print(f"  Level {item.admin_level}: {item.name} ({item.iso_code})")

# 2. Reverse Geocode with Timezone
print("\n=== Reverse Geocode with Timezone ===")
r_tz = client.reverse_geocoding.reverse_geocode_with_timezone(35.6762, 139.6503)
print(f"City:       {r_tz.city}")
print(f"Country:    {r_tz.country_name}")
print(f"Timezone:   {r_tz.time_zone.iana_time_id}")
print(f"UTC Offset: {r_tz.time_zone.utc_offset}")
print(f"DST:        {r_tz.time_zone.is_daylight_saving_time}")
print(f"Local Time: {r_tz.time_zone.local_time}")

# 3. Different language
print("\n=== Reverse Geocode in Japanese ===")
ja = client.reverse_geocoding.reverse_geocode(35.6762, 139.6503, locality_language="ja")
print(f"City:        {ja.city}")
print(f"Subdivision: {ja.principal_subdivision}")
print(f"Country:     {ja.country_name}")

# 4. Timezone by location
print("\n=== Timezone by Location ===")
tz = client.reverse_geocoding.get_timezone_by_location(-33.8688, 151.2093)
print(f"IANA ID:    {tz.iana_time_id}")
print(f"Display:    {tz.display_name}")
print(f"UTC Offset: {tz.utc_offset}")
print(f"Local Time: {tz.local_time}")
