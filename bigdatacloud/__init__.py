"""Official Python client for the BigDataCloud APIs.

Quick start::

    from bigdatacloud import BigDataCloudClient

    client = BigDataCloudClient.from_environment()
    geo = client.ip_geolocation.get("54.91.86.70")
    print(geo.country.name, geo.location.city)
"""

from ._example import (
    EXAMPLE_ASN,
    EXAMPLE_CIDR,
    EXAMPLE_COUNTRY_CODE,
    EXAMPLE_EMAIL,
    EXAMPLE_IP,
    EXAMPLE_LATITUDE,
    EXAMPLE_LONGITUDE,
    EXAMPLE_PHONE,
    EXAMPLE_PHONE_BY_IP,
    EXAMPLE_PHONE_COUNTRY,
    EXAMPLE_TIME_ZONE,
    EXAMPLE_USER_AGENT,
)
from ._version import package_version
from .client import AsyncBigDataCloudClient, BigDataCloudClient
from .confidence_area import is_multi_polygon, split_into_polygons
from .errors import (
    AccessDeniedError,
    BigDataCloudError,
    BigDataCloudException,
    ConfigurationError,
    InvalidKeyError,
    InvalidRequestError,
    NetworkError,
    NotFoundError,
    QuotaExceededError,
    ServerError,
)
from .graphql.client import BigDataCloudGraphQLException

__version__ = package_version()

__all__ = [
    "EXAMPLE_ASN",
    "EXAMPLE_CIDR",
    "EXAMPLE_COUNTRY_CODE",
    "EXAMPLE_EMAIL",
    "EXAMPLE_IP",
    "EXAMPLE_LATITUDE",
    "EXAMPLE_LONGITUDE",
    "EXAMPLE_PHONE",
    "EXAMPLE_PHONE_BY_IP",
    "EXAMPLE_PHONE_COUNTRY",
    "EXAMPLE_TIME_ZONE",
    "EXAMPLE_USER_AGENT",
    "AccessDeniedError",
    "AsyncBigDataCloudClient",
    "BigDataCloudClient",
    "BigDataCloudError",
    "BigDataCloudException",
    "BigDataCloudGraphQLException",
    "ConfigurationError",
    "InvalidKeyError",
    "InvalidRequestError",
    "NetworkError",
    "NotFoundError",
    "QuotaExceededError",
    "ServerError",
    "is_multi_polygon",
    "split_into_polygons",
]
