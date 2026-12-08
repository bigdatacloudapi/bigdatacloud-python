"""User-agent parser response."""

from __future__ import annotations

from dataclasses import dataclass

from .common import Model


@dataclass
class UserAgentResponse(Model):
    """Parsed user-agent string."""

    device: str | None = None
    os: str | None = None
    user_agent: str | None = None
    family: str | None = None
    version_major: str | None = None
    version_minor: str | None = None
    version_patch: str | None = None
    is_spider: bool | None = None
    is_mobile: bool | None = None
    user_agent_display: str | None = None
