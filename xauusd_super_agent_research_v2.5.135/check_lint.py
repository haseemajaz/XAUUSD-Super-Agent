"""Run the ruff E9,F gate (see ruff.toml). Exit code mirrors ruff's."""
import subprocess
import sys

if __name__ == "__main__":
    raise SystemExit(
        subprocess.call([sys.executable, "-m", "ruff", "check", "."]))
