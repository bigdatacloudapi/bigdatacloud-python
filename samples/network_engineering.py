#!/usr/bin/env python3
"""Network Engineering sample. Covers every method in the group.

Run: python samples/network_engineering.py
Requires: BIGDATACLOUD_API_KEY
"""

from bigdatacloud import EXAMPLE_ASN, EXAMPLE_CIDR, BigDataCloudClient

client = BigDataCloudClient.from_environment()

print("=== ASN info full ===")
asn = client.network_engineering.get_asn_info_full(EXAMPLE_ASN, peers_cap=5)
print(asn.asn, asn.organisation, asn.total_receiving_from, asn.total_transit_to)
for peer in (asn.receiving_from or [])[:3]:
    print(f"  upstream {peer.asn} {peer.organisation}")

print("\n=== Receiving from ===")
receiving = client.network_engineering.get_receiving_from(EXAMPLE_ASN, batch_size=5, offset=0)
print(receiving.total_receiving_from, len(receiving.receiving_from or []))

print("\n=== Transit to ===")
transit = client.network_engineering.get_transit_to(EXAMPLE_ASN, batch_size=5, offset=0)
print(transit.total_transit_to, len(transit.transit_to or []))

print("\n=== BGP prefixes ===")
prefixes = client.network_engineering.get_bgp_prefixes(EXAMPLE_ASN, ipv4=True, batch_size=5)
print(prefixes.total)
for prefix in (prefixes.prefixes or [])[:5]:
    print(f"  {prefix.bgp_prefix}")

print("\n=== ASN rank list ===")
ranks = client.network_engineering.get_asn_rank_list(
    batch_size=5, offset=0, sort="rank", order="asc"
)
for row in ranks.asns or []:
    print(f"  {row.rank} {row.asn} {row.organisation}")

print("\n=== IPv4 address space ===")
stats = client.network_engineering.get_address_space_stats_ipv4()
print(stats.total_addresses, stats.total_announced, stats.total_bogon, stats.updated)

print("\n=== Networks by CIDR ===")
networks = client.network_engineering.get_networks_by_cidr(EXAMPLE_CIDR, depth_limit=1)
print(networks.cidr, networks.parent)
if networks.network:
    print(networks.network.organisation, networks.network.total_subnets)

print("\n=== Tor exit nodes ===")
nodes = client.network_engineering.get_tor_exit_nodes(
    batch_size=5, offset=0, sort="ip", order="asc"
)
print(nodes.total)
for node in (nodes.nodes or [])[:5]:
    print(f"  {node.ip} {node.country_name}")

client.close()
