"""Scripted release builder (v2.5.136, Step 1).

One command produces:
  * a slim release zip (code + current docs only, target < 8 MB),
  * SHA256SUMS.txt at the package root (every file in the zip),
  * COMPLETE_PACKAGE_SHA256SUMS.txt inside the main project folder
    (every file in that folder except itself),
  * RELEASE_MANIFEST_v<version>.sha256 inside the main project folder,
  * release_info.json with the GENERATED test count (never hand-written),
    zip size and zip SHA-256.

Usage:
    python build_release.py [--output PATH] [--skip-tests] [--skip-lint]

The full Python suite runs by default and the build fails if it fails.
Exclusions follow ARCHIVE_POLICY.md: archive/, HELPING_DOCS/, docs/,
logs/, validation_previews/, runtime data and caches never ship.
The browser edition's Chart.js is copied from the single canonical
vendor file (static/vendor/chart.umd.js) at build time (Step 4).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys
import time
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
WRAPPER = HERE.parent
VERSION_MODULE = HERE / "build_info.py"

# Cache/tooling directories never ship, from any walk (v2.5.149 P1:
# the browser walk once excluded only __pycache__, so .ruff_cache
# strays shipped in the public v2.5.147 zip).
CACHE_EXCLUDE_DIRS = {"__pycache__", ".ruff_cache", ".pytest_cache",
                      ".mypy_cache", ".venv", "node_modules"}
MAIN_EXCLUDE_DIRS = {"archive", "HELPING_DOCS", "docs", "logs"} | CACHE_EXCLUDE_DIRS
MAIN_EXCLUDE_FILES = {"COMPLETE_PACKAGE_SHA256SUMS.txt"}
BROWSER_EXCLUDE_DIRS = set(CACHE_EXCLUDE_DIRS)
WRAPPER_INCLUDE_FILES = {"START_HERE.md"}
WRAPPER_EXCLUDE_DIRS = {"archive", "validation_previews"} | CACHE_EXCLUDE_DIRS
# Runtime/tooling files never ship: coverage data (embeds local paths),
# lock files, bytecode, databases.
EXCLUDE_SUFFIXES = (".pyc", ".pyo", ".db", ".lock")


def read_version() -> str:
    for line in VERSION_MODULE.read_text(encoding="utf-8").splitlines():
        if line.startswith("VERSION"):
            return line.split("=", 1)[1].strip().strip('"')
    raise RuntimeError("VERSION not found in build_info.py")


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def iter_files(base: pathlib.Path, exclude_dirs, exclude_files=frozenset()):
    for path in sorted(base.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(base)
        if any(part in exclude_dirs for part in rel.parts):
            continue
        if rel.name in exclude_files or rel.suffix in EXCLUDE_SUFFIXES:
            continue
        if rel.name == ".coverage" or rel.name.startswith(".coverage."):
            continue
        yield path, rel


def run_lint() -> int:
    import subprocess
    proc = subprocess.run(
        [sys.executable, "check_lint.py"], cwd=HERE, capture_output=True, text=True)
    if proc.returncode != 0:
        print(proc.stdout)
        print(proc.stderr)
        raise SystemExit("ruff gate failed (E9,F must be 0) — see ruff.toml")
    print("ruff gate: 0 errors (E9,F)")
    return 0


def run_tests() -> int:
    """Run the full suite and return the generated test count."""
    import io
    import unittest
    loader = unittest.TestLoader()
    suite = loader.discover(str(HERE / "tests"))
    count = suite.countTestCases()
    runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0)
    result = runner.run(suite)
    if not result.wasSuccessful():
        raise SystemExit(
            f"Test suite FAILED: {len(result.failures)} failures, "
            f"{len(result.errors)} errors out of {count}")
    return count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=pathlib.Path, default=None)
    parser.add_argument("--skip-lint", action="store_true",
                        help="skip the ruff E9,F gate (not recommended)")
    parser.add_argument("--skip-tests", action="store_true",
                        help="skip the test smoke (count recorded as null)")
    args = parser.parse_args()

    version = read_version()
    started = time.time()
    if not args.skip_lint:
        run_lint()
    test_count = None if args.skip_tests else run_tests()
    print(f"[build] version {version}; tests: "
          f"{'skipped' if test_count is None else str(test_count) + ' passed'}")

    main_name = f"xauusd_super_agent_research_v{version}"
    pkg_root = f"XAUUSD_Research_Complete_Browser_v{version}"
    output = args.output or (WRAPPER.parent / f"XAUUSD-v{version}-slim.zip")
    output = output.resolve()

    # Collect (source path, arcname) pairs.
    items: list[tuple[pathlib.Path, str]] = []
    for path, rel in iter_files(HERE, MAIN_EXCLUDE_DIRS, MAIN_EXCLUDE_FILES):
        if rel.name == f"RELEASE_MANIFEST_v{version}.sha256":
            continue  # regenerated below from the exact shipped bytes
        # Only current + previous manifests sit in the root (older ones
        # were moved to archive/ by the archive policy), so all ship.
        items.append((path, f"{pkg_root}/{main_name}/{rel.as_posix()}"))
    # Browser edition (Chart.js injected from the canonical vendor copy).
    browser = WRAPPER / "browser_edition"
    canonical_chart = HERE / "static" / "vendor" / "chart.umd.js"
    for path, rel in iter_files(browser, BROWSER_EXCLUDE_DIRS):
        if rel.name == "chart.umd.js":
            continue  # replaced by the canonical copy below
        items.append((path, f"{pkg_root}/browser_edition/{rel.as_posix()}"))
    chart_arc = f"{pkg_root}/browser_edition/chart.umd.js"
    for name in WRAPPER_INCLUDE_FILES:
        src = WRAPPER / name
        if src.exists():
            items.append((src, f"{pkg_root}/{name}"))

    # Manifests are generated from the exact bytes that will ship.
    def manifest_lines(prefix_filter: str) -> list[str]:
        lines = []
        for src, arc in items:
            if arc.startswith(prefix_filter):
                rel = arc[len(prefix_filter):]
                data = src.read_bytes()
                lines.append(f"{hashlib.sha256(data).hexdigest()}  {rel}")
        return sorted(lines)

    main_prefix = f"{pkg_root}/{main_name}/"
    complete = manifest_lines(main_prefix)
    release_manifest = list(complete)

    info = {
        "version": version,
        "python_tests_passed": test_count,
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "build_seconds": round(time.time() - started, 1),
    }

    # Generated payloads, computed before writing so the root manifest
    # can cover them without reading back from a write-mode archive.
    generated = {
        f"{pkg_root}/{main_name}/COMPLETE_PACKAGE_SHA256SUMS.txt":
            ("\n".join(complete) + "\n").encode(),
        f"{pkg_root}/{main_name}/RELEASE_MANIFEST_v{version}.sha256":
            ("\n".join(release_manifest) + "\n").encode(),
        f"{pkg_root}/release_info.json":
            (json.dumps(info, indent=2) + "\n").encode(),
    }
    root_lines = []
    for src, arc in items:
        rel = arc[len(pkg_root) + 1:]
        root_lines.append(f"{sha256(src)}  {rel}")
    root_lines.append(
        f"{hashlib.sha256(canonical_chart.read_bytes()).hexdigest()}"
        f"  browser_edition/chart.umd.js")
    for arc, data in generated.items():
        rel = arc[len(pkg_root) + 1:]
        root_lines.append(f"{hashlib.sha256(data).hexdigest()}  {rel}")

    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED,
                         compresslevel=9) as zf:
        for src, arc in items:
            zf.write(src, arc)
        zf.write(canonical_chart, chart_arc)
        for arc, data in generated.items():
            zf.writestr(arc, data)
        zf.writestr(f"{pkg_root}/SHA256SUMS.txt",
                    "\n".join(sorted(root_lines)) + "\n")

    size = output.stat().st_size
    info["zip_file"] = output.name
    info["zip_bytes"] = size
    info["zip_sha256"] = sha256(output)
    print(f"[build] wrote {output} ({size} bytes, sha256 {info['zip_sha256']})")
    if size >= 8 * 1024 * 1024:
        print("[build] WARNING: zip is at/over the 8 MB slim target")
    return 0


if __name__ == "__main__":
    sys.exit(main())
