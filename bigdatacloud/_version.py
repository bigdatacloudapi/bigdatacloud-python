"""Single version source: ``pyproject.toml``, read back at runtime."""

from __future__ import annotations

import platform
import re
from pathlib import Path


def package_version() -> str:
    """Return the installed distribution version, or the checkout's pyproject value."""
    try:
        from importlib.metadata import version

        return version("bigdatacloud")
    except Exception:
        pass
    pyproject = Path(__file__).resolve().parents[1] / "pyproject.toml"
    try:
        text = pyproject.read_text(encoding="utf-8")
    except OSError:
        return "0.0.0"
    match = re.search(r'(?m)^version\s*=\s*"([^"]+)"', text)
    return match.group(1) if match else "0.0.0"


def user_agent() -> str:
    return f"bigdatacloud-python/{package_version()} (Python {platform.python_version()})"
