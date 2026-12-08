"""Typed errors for the BigDataCloud API.

Every error has a stable ``kind``. The API key is never included in the message
or the stored body. At most the first four characters may remain after redaction.
"""

from __future__ import annotations

import json


def redact(secret: str, text: str) -> str:
    """Remove an API key from text, leaving at most the first four characters."""
    if not secret or not text or secret not in text:
        return text
    if len(secret) > 4:
        replacement = secret[:4] + "…"
    else:
        replacement = "…"
    return text.replace(secret, replacement)


class BigDataCloudError(Exception):
    """Base error. ``kind`` is one of the stable names in the README."""

    def __init__(
        self,
        message: str,
        *,
        kind: str,
        status_code: int | None = None,
        description: str | None = None,
        endpoint: str | None = None,
        body: str | None = None,
    ) -> None:
        super().__init__(message)
        self.kind = kind
        self.status_code = status_code
        self.description = description
        #: Alias kept for callers of the 1.x ``api_description`` attribute.
        self.api_description = description
        self.endpoint = endpoint
        self.response_body = body or ""
        self.body = body or ""


class ConfigurationError(BigDataCloudError, ValueError, OSError):
    """Missing API key, or an argument rejected before any request was sent.

    Subclasses ``ValueError`` and ``OSError`` (and therefore ``EnvironmentError``)
    so existing callers that catch those types still work.
    """

    def __init__(self, message: str) -> None:
        BigDataCloudError.__init__(self, message, kind="Configuration")


class _StatusError(BigDataCloudError):
    kind_name = "Server"

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None,
        description: str | None,
        endpoint: str | None,
        body: str | None,
    ) -> None:
        BigDataCloudError.__init__(
            self,
            message,
            kind=self.kind_name,
            status_code=status_code,
            description=description,
            endpoint=endpoint,
            body=body,
        )


class InvalidKeyError(_StatusError):
    """403 whose description is the generic access-denied sentence.

    That sentence is what the API returns for a missing, invalid, blacklisted,
    or not-entitled key. GraphQL can return the same sentence with HTTP 500.
    """

    kind_name = "InvalidKey"


class QuotaExceededError(_StatusError):
    """403 whose description says the monthly request amount has been reached."""

    kind_name = "QuotaExceeded"


class AccessDeniedError(_StatusError):
    """403 that is neither the monthly-quota sentence nor the generic key sentence."""

    kind_name = "AccessDenied"


class NotFoundError(_StatusError):
    """404."""

    kind_name = "NotFound"


class InvalidRequestError(_StatusError):
    """400, 401, 405, 406, and other 4xx responses, including an invalid IP address.

    The API does not send HTTP 401. A 401, 405, or 406 appears in the body's
    ``status`` field, or as the HTTP status of a rejected request that is not
    an authentication failure.
    """

    kind_name = "InvalidRequest"


class ServerError(_StatusError):
    """5xx after retries are exhausted."""

    kind_name = "Server"


class NetworkError(BigDataCloudError):
    """Connection failure or timeout after retries are exhausted."""

    def __init__(self, message: str, *, endpoint: str | None = None) -> None:
        BigDataCloudError.__init__(self, message, kind="Network", endpoint=endpoint)


#: Compatibility name for the 1.x exception type.
BigDataCloudException = BigDataCloudError


def _description_from_body(body: str) -> str | None:
    if not body:
        return None
    try:
        parsed = json.loads(body)
    except ValueError:
        return None
    if isinstance(parsed, dict):
        value = parsed.get("description")
        if isinstance(value, str) and value:
            return value
    return None


# The API uses this sentence for a missing, invalid, blacklisted, or not-entitled key.
_GENERIC_KEY_DENIAL = "access denied or your quota limit has been exceeded"


def classify_status(status_code: int, description: str | None) -> type[_StatusError]:
    """Map an HTTP status and description to a typed error class.

    On 403, monthly quota is the description that contains both "monthly" and
    "reached". The generic access-denied sentence is an invalid key. Any other
    403 is access denied. The word "quota" on its own is not enough. HTTP 401
    is an invalid request: the API does not use 401 for authentication.
    """
    text = (description or "").lower()
    if status_code == 403:
        if "monthly" in text and "reached" in text:
            return QuotaExceededError
        if _GENERIC_KEY_DENIAL in text:
            return InvalidKeyError
        return AccessDeniedError
    if status_code == 404:
        return NotFoundError
    if status_code >= 500:
        return ServerError
    return InvalidRequestError


def error_from_response(
    status_code: int,
    endpoint: str,
    body: str,
    secret: str = "",
) -> BigDataCloudError:
    """Build the typed error for an HTTP response."""
    description = _description_from_body(body)
    cls = classify_status(status_code, description)

    if description:
        message = f"BigDataCloud API error {status_code} on '{endpoint}': {description}"
    else:
        message = f"BigDataCloud API error {status_code} on '{endpoint}'."
    return cls(
        redact(secret, message),
        status_code=status_code,
        description=redact(secret, description) if description else None,
        endpoint=endpoint,
        body=redact(secret, body),
    )
