"""The coverage check rejects a path slug that is not in the public manifest."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / "scripts" / "sdk_coverage_check.py"
UNKNOWN_SLUG = "not-a-public-endpoint"


def _run(*docs: str) -> subprocess.CompletedProcess[str]:
    cmd = [
        sys.executable,
        str(CHECK),
        "--manifest",
        str(ROOT / "endpoints.json"),
        "--src",
        str(ROOT / "bigdatacloud"),
        "--docs",
        str(ROOT / "README.md"),
        "--docs",
        str(ROOT / "samples"),
        "--docs",
        str(ROOT / "tests"),
    ]
    for doc in docs:
        cmd.extend(["--docs", doc])
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)


def test_real_tree_has_no_coverage_failures():
    result = _run()
    assert result.returncode == 0, result.stdout + result.stderr
    assert "26 endpoints checked, 0 failure(s), 0 warning(s)" in result.stdout


def test_unknown_data_path_fails_the_check(tmp_path: Path):
    bad_path = "/data/" + UNKNOWN_SLUG
    sample = tmp_path / "not_public.py"
    sample.write_text(f"url = {bad_path!r}\n", encoding="utf-8")
    result = _run(str(sample))
    assert result.returncode == 1
    assert bad_path in result.stdout
    assert "26 endpoints checked" in result.stdout
