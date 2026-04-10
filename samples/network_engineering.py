#!/usr/bin/env python3
"""BigDataCloud — Network Engineering Sample
Run: python samples/network_engineering.py
Requires: BIGDATACLOUD_API_KEY environment variable
"""
from bigdatacloud import BigDataCloudClient

client = BigDataCloudClient.from_environment()

print("=== ASN Info Extended (AS13335) ===")
asn = client.network_engineering.get_asn_info_extended("AS13335")
print(f"ASN:              {asn.asn}")
print(f"Organisation:     {asn.organisation}")
print(f"Total Receiving:  {asn.total_receiving_from}")
print(f"Total Transit To: {asn.total_transit_to}")
print(f"IPv4 Addresses:   {asn.total_ipv4_addresses:,}")
print(f"Rank:             {asn.rank_text}")
if asn.receiving_from:
    print("Upstream providers (top 3):")
    for peer in asn.receiving_from[:3]:
        print(f"  {peer.asn} — {peer.organisation} ({peer.registered_country})")

print("\n=== ASN Receiving From (page 1) ===")
rf = client.network_engineering.get_receiving_from("AS13335", batch_size=5)
print(f"Total: {rf.total_receiving_from}")
for peer in rf.receiving_from:
    print(f"  {peer.asn} — {peer.organisation}")

print("\n=== BGP Prefixes (AS13335, first 5) ===")
prefixes = client.network_engineering.get_bgp_prefixes("AS13335", ipv4=True, batch_size=5)
print(f"Total: {prefixes.total}")
for p in prefixes.prefixes:
    print(f"  {p.bgp_prefix}  {p.bgp_prefix_network_address} — {p.bgp_prefix_last_address}")

print("\n=== Networks by CIDR ===")
net = client.network_engineering.get_networks_by_cidr("1.1.1.0/24")
print(f"CIDR:         {net.cidr}")
print(f"Parent:       {net.parent}")
if net.network:
    print(f"Organisation: {net.network.organisation}")
    print(f"Registry:     {net.network.registry}")
    print(f"Status:       {net.network.registry_status}")
    print(f"Country:      {net.network.registered_country_name}")

print("\n=== Top 5 ASNs by IPv4 Space ===")
ranks = client.network_engineering.get_asn_rank_list(batch_size=5)
print(f"Total ASNs: {ranks.total:,}")
for a in ranks.asns:
    print(f"  #{a.rank} {a.asn} — {a.organisation} ({a.registered_country}) — {a.total_ipv4_addresses:,} IPs")

print("\n=== Tor Exit Nodes (first 5) ===")
tor = client.network_engineering.get_tor_exit_nodes(batch_size=5)
print(f"Total active nodes: {tor.total}")
for node in tor.nodes:
    print(f"  {node.ip} — {node.country_name} ({node.country_code})")
