#!/usr/bin/env python3
"""BigDataCloud — IP Geolocation Sample
Run: python samples/ip_geolocation.py
Requires: BIGDATACLOUD_API_KEY environment variable
"""
from bigdatacloud import BigDataCloudClient, split_into_polygons

client = BigDataCloudClient.from_environment()

# 1. IP Geolocation
print("=== IP Geolocation ===")
geo = client.ip_geolocation.get("1.1.1.1")
print(f"IP:           {geo.ip}")
print(f"City:         {geo.location.city}")
print(f"Subdivision:  {geo.location.principal_subdivision}")
print(f"Country:      {geo.country.name} ({geo.country.iso_alpha2})")
print(f"Organisation: {geo.network.organisation}")
print(f"BGP Prefix:   {geo.network.bgp_prefix}")
print(f"Last Updated: {geo.last_updated}")

# 2. IP Geolocation with Confidence Area
print("\n=== IP Geolocation with Confidence Area ===")
geo_area = client.ip_geolocation.get_with_confidence_area("1.1.1.1")
print(f"City:         {geo_area.location.city}, {geo_area.country.name}")
print(f"Confidence:   {geo_area.confidence}")
polygons = split_into_polygons(geo_area.confidence_area)
print(f"Total points: {len(geo_area.confidence_area)}")
print(f"Polygons:     {len(polygons)} (each is a separate closed ring)")
for i, ring in enumerate(polygons):
    print(f"  Ring {i+1}: {len(ring)} points")

# 3. Full Geolocation with Hazard Report
print("\n=== Full Geolocation + Hazard Report ===")
geo_full = client.ip_geolocation.get_full("185.220.101.1")
print(f"IP:             {geo_full.ip}")
print(f"City:           {geo_full.location.city}, {geo_full.country.name}")
print(f"Security:       {geo_full.security_threat}")
print(f"Is Tor:         {geo_full.hazard_report.is_known_as_tor_server}")
print(f"Is VPN:         {geo_full.hazard_report.is_known_as_vpn}")
print(f"Hosting Score:  {geo_full.hazard_report.hosting_likelihood}/10")

# 4. Country by IP
print("\n=== Country by IP ===")
country = client.ip_geolocation.get_country_by_ip("8.8.8.8")
print(f"Country:  {country.country.name} ({country.country.iso_alpha2})")
print(f"Currency: {country.country.currency.code} — {country.country.currency.name}")
print(f"Calling:  +{country.country.calling_code}")

# 5. Network by IP
print("\n=== Network by IP ===")
net = client.ip_geolocation.get_network_by_ip("8.8.8.8")
print(f"BGP Prefix:   {net.bgp_prefix}")
print(f"Organisation: {net.organisation}")
print(f"Registry:     {net.registry}")
print(f"Country:      {net.registered_country_name}")
print(f"Carriers:     {len(net.carriers)}")

# 6. ASN Info (short)
print("\n=== ASN Info (short) ===")
asn = client.ip_geolocation.get_asn_info("AS13335")
print(f"ASN:          {asn.asn} ({asn.asn_numeric})")
print(f"Organisation: {asn.organisation}")
print(f"Registry:     {asn.registry}")
print(f"IPv4 Addresses: {asn.total_ipv4_addresses:,}")
print(f"Rank:         {asn.rank_text}")

# 7. Hazard Report
print("\n=== Hazard Report ===")
hazard = client.ip_geolocation.get_hazard_report("185.220.101.1")
print(f"Is Tor:        {hazard.is_known_as_tor_server}")
print(f"Is VPN:        {hazard.is_known_as_vpn}")
print(f"Hosting Score: {hazard.hosting_likelihood}/10")
print(f"Spamhaus DROP: {hazard.is_spamhaus_drop}")

# 8. User Risk
print("\n=== User Risk ===")
risk = client.ip_geolocation.get_user_risk("1.1.1.1")
print(f"Risk:        {risk.risk}")
print(f"Description: {risk.description}")

# 9. Country Info
print("\n=== Country Info (AU) ===")
info = client.ip_geolocation.get_country_info("AU")
print(f"Name:      {info.name} ({info.iso_alpha2})")
print(f"Full name: {info.iso_name_full}")
print(f"Region:    {info.un_region}")
print(f"WB Income: {info.wb_income_level.value}")
print(f"Flag:      {info.country_flag_emoji}")

# 10. Timezone by IP
print("\n=== Timezone by IP ===")
tz = client.ip_geolocation.get_timezone_by_ip("203.10.76.1")
print(f"IANA ID:    {tz.iana_time_id}")
print(f"Offset:     {tz.utc_offset}")
print(f"DST:        {tz.is_daylight_saving_time}")
print(f"Local Time: {tz.local_time}")

# 11. User Agent
print("\n=== User Agent ===")
ua = client.ip_geolocation.parse_user_agent(
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1"
)
print(f"Device:  {ua.device}")
print(f"OS:      {ua.os}")
print(f"Browser: {ua.user_agent}")
print(f"Mobile:  {ua.is_mobile}")
print(f"Spider:  {ua.is_spider}")

# 12. All Countries
print("\n=== All Countries (first 3) ===")
countries = client.ip_geolocation.get_all_countries()
print(f"Total countries: {len(countries)}")
for c in countries[:3]:
    print(f"  {c.iso_alpha2} — {c.name} ({c.currency.code})")

# 13. Timezone by IANA ID
print("\n=== Timezone by IANA ID ===")
tz_id = client.ip_geolocation.get_timezone_by_iana_id("Australia/Adelaide")
print(f"IANA ID:    {tz_id.iana_time_id}")
print(f"Display:    {tz_id.display_name}")
print(f"UTC Offset: {tz_id.utc_offset}")
print(f"Local Time: {tz_id.local_time}")
