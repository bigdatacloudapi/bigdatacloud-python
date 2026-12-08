"""JSON to dataclass decoding that never drops unknown fields.

Missing booleans stay ``None``. Missing numbers stay ``None``. ``False`` and ``0``
are preserved. Unknown keys land on ``extra`` of the object they appeared in,
and ``raw`` keeps that object's parsed JSON.
"""

from __future__ import annotations

import dataclasses
import functools
import re
import types
import typing
from collections.abc import Callable
from typing import Any, TypeVar, cast

T = TypeVar("T")

_SKIP = frozenset({"raw", "extra"})


def to_camel(snake: str) -> str:
    parts = snake.split("_")
    head = parts[0]
    tail = "".join(part[:1].upper() + part[1:] for part in parts[1:] if part)
    return head + tail


def to_snake(name: str) -> str:
    spaced = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", name)
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", spaced).lower()


@functools.cache
def _hints(cls: type) -> dict[str, Any]:
    try:
        return typing.get_type_hints(cls)
    except Exception:
        return {}


def from_dict(cls: type[T], data: Any) -> T | None:
    """Decode ``data`` into ``cls``. Non-dicts and ``None`` return ``None``."""
    if data is None or not isinstance(data, dict):
        return None
    if not isinstance(cls, type) or not dataclasses.is_dataclass(cls):
        return cast(T, data)

    hints = _hints(cls)
    kwargs: dict[str, Any] = {}
    consumed: set[str] = set()
    for field in dataclasses.fields(cls):
        if field.name in _SKIP:
            continue
        key = None
        for candidate in (to_camel(field.name), field.name):
            if candidate in data:
                key = candidate
                break
        if key is None:
            continue
        consumed.add(key)
        kwargs[field.name] = _convert(data[key], hints.get(field.name))

    factory = cast(Callable[..., T], cls)
    obj = factory(**kwargs)
    extra = {key: value for key, value in data.items() if key not in consumed}
    obj.raw = data  # type: ignore[attr-defined]
    obj.extra = extra  # type: ignore[attr-defined]
    return obj


def _unwrap(tp: Any) -> Any:
    origin = typing.get_origin(tp)
    if origin in (typing.Union, types.UnionType):
        args = [arg for arg in typing.get_args(tp) if arg is not type(None)]
        if len(args) == 1:
            return args[0]
    return tp


def _convert(value: Any, tp: Any) -> Any:
    if value is None or tp is None or tp is Any:
        return value
    tp = _unwrap(tp)
    origin = typing.get_origin(tp)
    if origin is list:
        if not isinstance(value, list):
            return value
        item_type = typing.get_args(tp)[0] if typing.get_args(tp) else Any
        return [_convert(item, item_type) for item in value]
    if isinstance(tp, type) and dataclasses.is_dataclass(tp) and isinstance(value, dict):
        return from_dict(cast(type[Any], tp), value)
    if tp is bool:
        return value
    if tp is int and isinstance(value, int) and not isinstance(value, bool):
        return value
    if tp is float and isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    if tp is str and isinstance(value, str):
        return value
    return value
