"""Run mypy on a small snippet of sync and async usage."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SNIPPET = Path(__file__).resolve().parent / "typecheck" / "usage.py"


def test_mypy_accepts_sync_and_async_usage():
    # silent: check this snippet against the public annotations. The shared REST
    # classes are typed for the synchronous client and are wrapped for async.
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "mypy",
            "--follow-imports=silent",
            str(SNIPPET),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
