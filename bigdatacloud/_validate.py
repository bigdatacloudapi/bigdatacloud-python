"""Cheap client-side checks. Anything else is left to the server."""

from __future__ import annotations

from .errors import ConfigurationError


def require_text(label: str, value: str | None) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigurationError(f"{label} must not be empty.")
    return value


def optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    return value


def check_int(label: str, value: int, *, maximum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigurationError(f"{label} must be an integer.")
    if maximum is not None and value > maximum:
        raise ConfigurationError(f"{label} must be at most {maximum}.")
    return value


def optional_int(label: str, value: int | None, *, maximum: int | None = None) -> int | None:
    if value is None:
        return None
    return check_int(label, value, maximum=maximum)


def check_coords(latitude: float, longitude: float) -> None:
    for label, value, low, high in (
        ("latitude", latitude, -90, 90),
        ("longitude", longitude, -180, 180),
    ):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ConfigurationError(f"{label} must be a number.")
        if not low <= value <= high:
            raise ConfigurationError(f"{label} must be between {low} and {high}.")


def validate_data_path(path: str) -> str:
    """Accept only a relative path under ``/data/``."""
    if not isinstance(path, str) or not path.startswith("/data/") or path.startswith("//"):
        raise ConfigurationError("request() only accepts paths under /data/.")
    if "?" in path or "#" in path or "\\" in path or ".." in path.split("/"):
        raise ConfigurationError("request() path is not valid.")
    return path
