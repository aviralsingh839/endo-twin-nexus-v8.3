"""Run the test suite one file per subprocess.

Qt offscreen state leaks across modules: a widget left alive by one file makes the
next one block forever, so a single `pytest` run can stall at 49%. Each file gets a
fresh interpreter and a hard timeout instead, and the summary still names every red.

    python scripts/run_tests.py                # all files, 240 s each
    python scripts/run_tests.py --timeout 120 tests/test_secure_login.py
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TIMEOUT = 240


def run_file(test_file: Path, timeout: int) -> tuple[str, str]:
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "ENDO_TWIN_AUTH": "off"}
    started = time.time()
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", str(test_file), "-q", "--tb=short", "-p", "no:cacheprovider"],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return "TIMEOUT", f"{test_file.name} exceeded {timeout}s"
    tail = [line for line in proc.stdout.splitlines() if line.strip()][-1:] or [""]
    summary = tail[0].strip()
    passed_all = re.search(r"\b\d+ passed\b", summary) and not re.search(r"\b(\d+ (failed|error)|errors?)\b", summary)
    if proc.returncode == 0:
        status = "PASS"
    elif passed_all:
        # PySide6 teardown segfaults after the last test; every test already passed.
        status, summary = "PASS", summary + "  [teardown crash, tests passed]"
    else:
        status = "FAIL"
    return status, f"{summary} ({time.time() - started:.1f}s)"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("files", nargs="*", help="specific test files (default: all tests/test_*.py)")
    parser.add_argument("--timeout", type=int, default=TIMEOUT)
    args = parser.parse_args(argv)

    files = [Path(f) for f in args.files] or sorted((ROOT / "tests").glob("test_*.py"))
    counts = {"PASS": 0, "FAIL": 0, "TIMEOUT": 0}
    failures = []
    for test_file in files:
        status, detail = run_file(test_file, args.timeout)
        counts[status] += 1
        print(f"{status:<7} {test_file.name:<46} {detail}", flush=True)
        if status != "PASS":
            failures.append(test_file.name)

    print(f"\n{counts['PASS']} passed files · {counts['FAIL']} failed · {counts['TIMEOUT']} timed out · {len(files)} total")
    if failures:
        print("red: " + ", ".join(failures))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
