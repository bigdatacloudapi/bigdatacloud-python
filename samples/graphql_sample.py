#!/usr/bin/env python3
"""GraphQL sample for the public roots.

Run: python samples/graphql_sample.py
Requires: BIGDATACLOUD_API_KEY
"""

from bigdatacloud import (
    EXAMPLE_ASN,
    EXAMPLE_COUNTRY_CODE,
    EXAMPLE_EMAIL,
    EXAMPLE_IP,
    EXAMPLE_LATITUDE,
    EXAMPLE_LONGITUDE,
    EXAMPLE_PHONE,
    EXAMPLE_PHONE_COUNTRY,
    EXAMPLE_TIME_ZONE,
    EXAMPLE_USER_AGENT,
    BigDataCloudClient,
)

client = BigDataCloudClient.from_environment()

ip_data = client.graphql.ip_geolocation.ip_data(
    EXAMPLE_IP,
    lambda query: query.locality().country(lambda country: country.flag_emoji()).confidence(),
)
print("ipData", ip_data.get("locality"))

print("countryInfo", client.graphql.ip_geolocation.country_info(EXAMPLE_COUNTRY_CODE))
print("userAgent", client.graphql.ip_geolocation.user_agent(EXAMPLE_USER_AGENT))
print("asnInfo", client.graphql.ip_geolocation.asn_info(EXAMPLE_ASN))
print("timezoneInfo", client.graphql.ip_geolocation.timezone_info(EXAMPLE_TIME_ZONE))

place = client.graphql.reverse_geocoding.location_data(
    EXAMPLE_LATITUDE,
    EXAMPLE_LONGITUDE,
    lambda query: query.locality().country().timezone(),
)
print("locationData", place.get("locality"))

print("email", client.graphql.verification.email_verification(EXAMPLE_EMAIL))
print(
    "phone",
    client.graphql.verification.phone_number(EXAMPLE_PHONE, country_code=EXAMPLE_PHONE_COUNTRY),
)

print("ipV4", client.graphql.network_engineering.ipv4())
print(
    "asnInfoFull",
    client.graphql.network_engineering.asn_info_full(
        EXAMPLE_ASN, lambda query: query.basic_info().receiving_from()
    ),
)
print("inetnum", client.graphql.network_engineering.inetnum(EXAMPLE_IP))
print("network", client.graphql.network_engineering.network_by_ip(EXAMPLE_IP))

raw = client.graphql(
    "ip-geolocation",
    "query ($ip: String) { ipData(ip: $ip) { locality { city } country { name } } }",
    {"ip": EXAMPLE_IP},
)
print("raw", raw)

client.close()
