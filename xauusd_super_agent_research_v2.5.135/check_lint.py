"""Run the ruff E9,F gate (see ruff.toml). Exit code mirrors ruff's.

v2.5.137: the gate also covers the browser edition (../browser_edition,
its own ruff.toml) when that sibling directory is present.
"""
import subprocess
import sys
from pathlib import Path

if __name__ == "__main__":
    code = subprocess.call([sys.executable, "-m", "ruff", "check", "."])
    browser = Path(__file__).resolve().parent.parent / "browser_edition"
    if code == 0 and browser.is_dir():
        code = subprocess.call(
            [sys.executable, "-m", "ruff", "check", "."], cwd=browser)
    raise SystemExit(code)
