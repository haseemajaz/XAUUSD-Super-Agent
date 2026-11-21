"""Per-file suite timing report (v2.5.138, T6).

Runs every test module in its own subprocess and prints a slowest-first
table, so consolidation work can target the files that dominate suite
wall-clock. Usage: python tests/timing_report.py [--top N]
"""
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main():
    top = 25
    if "--top" in sys.argv:
        top = int(sys.argv[sys.argv.index("--top") + 1])
    rows = []
    for path in sorted(HERE.glob("test_*.py")):
        started = time.time()
        proc = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", str(HERE),
             "-p", path.name],
            capture_output=True, text=True)
        elapsed = time.time() - started
        verdict = "OK" if proc.returncode == 0 else "FAIL"
        rows.append((elapsed, path.name, verdict))
    rows.sort(reverse=True)
    total = sum(r[0] for r in rows)
    print(f"{'seconds':>8}  {'verdict':<5}  module")
    for elapsed, name, verdict in rows[:top]:
        print(f"{elapsed:8.1f}  {verdict:<5}  {name}")
    print(f"... {len(rows)} modules, {total:.0f}s summed subprocess wall-clock "
          f"(serial-run total differs; modules overlap on shared fixtures)")


if __name__ == "__main__":
    main()
