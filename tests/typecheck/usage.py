"""Typed usage checked by mypy. This file is not collected as a pytest module."""

from typing import Any, assert_type

from bigdatacloud import AsyncBigDataCloudClient, BigDataCloudClient
from bigdatacloud.models.ip_geolocation import IpGeolocationResponse

IP = "54.91.86.70"
DOCUMENT = "query ($ip: String) { ipData(ip: $ip) { ipAddress } }"


def use_sync(client: BigDataCloudClient) -> None:
    geo = client.ip_geolocation.get(IP)
    assert_type(geo, IpGeolocationResponse)
    data = client.graphql.ip_geolocation.ip_data(IP)
    assert_type(data, dict[str, Any])
    listed = client.graphql.query("ip-geolocation", DOCUMENT, {"ip": IP})
    assert_type(listed, dict[str, Any])


async def use_async(client: AsyncBigDataCloudClient) -> None:
    geo = await client.ip_geolocation.get(IP)
    assert_type(geo, IpGeolocationResponse)
    data = await client.graphql.ip_geolocation.ip_data(IP)
    assert_type(data, dict[str, Any])
    listed = await client.graphql.query("ip-geolocation", DOCUMENT, {"ip": IP})
    assert_type(listed, dict[str, Any])
