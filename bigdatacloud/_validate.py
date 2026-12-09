"""Cheap client-side checks. Anything else is left to the server."""

from __future__ import annotations

import math

from .errors import ConfigurationError


def require_text(label: str, value: str | None) -> str:
    if not isinstance(value, str):
        raise ConfigurationError(f"{label} must be text.")
    if not value.strip():
        raise ConfigurationError(f"{label} must not be empty.")
    return value


def optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    return value


def check_int(
    label: str,
    value: int,
    *,
    maximum: int | None = None,
    minimum: int | None = None,
) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigurationError(f"{label} must be an integer.")
    if minimum is not None and value < minimum:
        raise ConfigurationError(f"{label} must be at least {minimum}.")
    if maximum is not None and value > maximum:
        raise ConfigurationError(f"{label} must be at most {maximum}.")
    return value


def optional_int(
    label: str,
    value: int | None,
    *,
    maximum: int | None = None,
    minimum: int | None = None,
) -> int | None:
    if value is None:
        return None
    return check_int(label, value, maximum=maximum, minimum=minimum)


def check_coords(latitude: float, longitude: float) -> None:
    for label, value, low, high in (
        ("latitude", latitude, -90, 90),
        ("longitude", longitude, -180, 180),
    ):
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            raise ConfigurationError(f"{label} must be a finite number.")
        if not low <= value <= high:
            raise ConfigurationError(f"{label} must be between {low} and {high}.")
