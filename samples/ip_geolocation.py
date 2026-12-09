#!/usr/bin/env python3
"""IP Geolocation sample. Covers every method in the group.

Run: python samples/ip_geolocation.py
Requires: BIGDATACLOUD_API_KEY
"""

from bigdatacloud import (
    EXAMPLE_ASN,
    EXAMPLE_COUNTRY_CODE,
    EXAMPLE_IP,
    EXAMPLE_TIME_ZONE,
    EXAMPLE_USER_AGENT,
    BigDataCloudClient,
    split_into_polygons,
)

client = BigDataCloudClient.from_environment()

print("=== IP Geolocation ===")
geo = client.ip_geolocation.get(EXAMPLE_IP)
print(f"IP:           {geo.ip}")
print(f"City:         {geo.location.city if geo.location else None}")
print(f"Country:      {geo.country.name if geo.country else None}")
print(f"Organisation: {geo.network.organisation if geo.network else None}")

print("\n=== With confidence area ===")
area = client.ip_geolocation.get_with_confidence_area(EXAMPLE_IP)
print(f"Confidence: {area.confidence}")
print(f"Extent km:  {area.deployment_extent_km}")
for index, ring in enumerate(split_into_polygons(area.confidence_area), start=1):
    print(f"  Ring {index}: {len(ring)} points")

print("\n=== Full geolocation ===")
full = client.ip_geolocation.get_full(EXAMPLE_IP)
print(f"Security: {full.security_threat}")
if full.hazard_report:
    print(f"Anycast:  {full.hazard_report.is_anycast}")
    print(f"Tor:      {full.hazard_report.is_known_as_tor_server}")

print("\n=== Country by IP ===")
country = client.ip_geolocation.get_country_by_ip(EXAMPLE_IP)
print(country.country.name if country.country else None)

print("\n=== Country info ===")
info = client.ip_geolocation.get_country_info(EXAMPLE_COUNTRY_CODE)
print(info.name, info.iso_alpha2)

print("\n=== Network by IP ===")
network = client.ip_geolocation.get_network_by_ip(EXAMPLE_IP)
print(network.bgp_prefix, network.organisation)

print("\n=== ASN info ===")
asn = client.ip_geolocation.get_asn_info(EXAMPLE_ASN)
print(asn.asn, asn.organisation, asn.rank_text)

print("\n=== Hazard report ===")
hazard = client.ip_geolocation.get_hazard_report(EXAMPLE_IP)
print(hazard.is_anycast, hazard.hosting_likelihood, hazard.mail_server_domain)

print("\n=== User risk ===")
risk = client.ip_geolocation.get_user_risk(EXAMPLE_IP)
print(risk.risk, risk.description)

print("\n=== Time zone by IP ===")
zone = client.ip_geolocation.get_timezone_by_ip(EXAMPLE_IP)
print(zone.iana_time_id, zone.utc_offset, zone.utc_time)

print("\n=== Time zone by IANA id ===")
named = client.ip_geolocation.get_timezone_by_iana_id(EXAMPLE_TIME_ZONE)
print(named.display_name, named.local_time)

print("\n=== User agent ===")
agent = client.ip_geolocation.parse_user_agent(EXAMPLE_USER_AGENT)
print(agent.device, agent.os, agent.version_major, agent.is_mobile)

client.close()
