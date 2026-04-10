#!/usr/bin/env python3
"""BigDataCloud — GraphQL Sample
Run: python samples/graphql_sample.py
Requires: BIGDATACLOUD_API_KEY environment variable
"""
from bigdatacloud import BigDataCloudClient

client = BigDataCloudClient.from_environment()

# 1. IP Geolocation — typed builder
print("=== IP Geolocation GraphQL ===")
result = client.graphql.ip_geolocation.ip_data(
    "1.1.1.1",
    lambda q: q.locality().country(lambda c: c.flag_emoji()).confidence()
)
print(f"City:       {result['locality']['city']}")
print(f"Country:    {result['locality']['principalSubdivision']}, {result['country']['name']} {result['country']['countryFlagEmoji']}")
print(f"Confidence: {result['confidence']['description']}")

# 2. IP Geolocation — full with hazard
print("\n=== IP Geolocation — Full ===")
full = client.graphql.ip_geolocation.ip_data(
    "185.220.101.1",
    lambda q: q.locality().country().hazard_report().timezone()
)
print(f"City:     {full['locality']['city']}, {full['country']['name']}")
print(f"Threat:   {full['hazardReport']['securityThreat']}")
print(f"Is Tor:   {full['hazardReport']['isKnownAsTorServer']}")
print(f"Timezone: {full['timezone']['ianaTimeId']}")

# 3. Reverse Geocoding
print("\n=== Reverse Geocoding GraphQL ===")
loc = client.graphql.reverse_geocoding.location_data(
    -33.8688, 151.2093,
    lambda q: q.locality(lambda l: l.iso_subdivision()).country(lambda c: c.flag_emoji().currency()).timezone()
)
print(f"City:     {loc['locality']['city']}")
print(f"Country:  {loc['country']['name']} {loc['country']['countryFlagEmoji']}")
print(f"Currency: {loc['country']['currency']['code']} — {loc['country']['currency']['isoName']}")
print(f"Timezone: {loc['timezone']['ianaTimeId']}")

# 4. Email Verification
print("\n=== Email Verification GraphQL ===")
email = client.graphql.verification.email_verification("user@bigdatacloud.com")
print(f"Valid:       {email['isValid']}")
print(f"Mail Server: {email['isMailServerDefined']}")
print(f"Disposable:  {email['isDisposable']}")

# 5. Phone Number
print("\n=== Phone Number GraphQL ===")
phone = client.graphql.verification.phone_number("+61412345678")
print(f"Valid:     {phone['isValid']}")
print(f"E.164:     {phone['e164Format']}")
print(f"Line Type: {phone['lineType']}")
print(f"Country:   {phone['country']['name']}")

# 6. ASN Info (Network Engineering)
print("\n=== ASN Info GraphQL ===")
asn = client.graphql.network_engineering.asn_info_full(
    "AS13335",
    lambda q: q.basic_info().receiving_from()
)
print(f"ASN:            {asn['asn']}")
print(f"Organisation:   {asn['organisation']}")
print(f"IPv4 Addresses: {asn['totalIpv4Addresses']:,}")
print(f"Rank:           {asn['rankText']}")
print(f"Upstream peers: {asn['totalReceivingFrom']}")

# 7. Raw query (escape hatch)
print("\n=== Raw GraphQL Query ===")
raw = client.graphql.ip_geolocation.query_raw("""
{
    ipData(ip: "8.8.8.8") {
        locality { city }
        country { name }
    }
}
""")
print(f"City:    {raw['ipData']['locality']['city']}")
print(f"Country: {raw['ipData']['country']['name']}")
