#!/usr/bin/env python3
"""Pre-commit hook: reject trivial assertions in test files.

Catches bare ``assert True`` and ``assert False`` statements which provide
no useful test coverage and are almost always copy-paste errors.

pre-commit passes filenames as arguments when ``pass_filenames: true``.
When ``pass_filenames: false`` the script is called with no arguments and
scans the ``tests/`` directory directly (legacy behaviour, kept for compat).
"""

import re
import sys
from pathlib import Path

# Matches lines that are ONLY "assert True" or "assert False" (with optional
# leading whitespace and trailing whitespace/comment).
PATTERN = re.compile(r"^\s*assert\s+(True|False)\s*(?:#.*)?$")


def check_file(path: Path) -> list[str]:
    violations: list[str] = []
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        return [f"ERROR reading {path}: {exc}"]

    for lineno, line in enumerate(lines, start=1):
        if PATTERN.match(line):
            violations.append(f"{path}:{lineno}: trivial assertion: {line.rstrip()}")
    return violations


def iter_test_files(root: Path):
    """Yield all test_*.py files under *root*."""
    yield from root.rglob("test_*.py")


def main() -> int:
    paths: list[Path] = []

    if len(sys.argv) >= 2:
        for arg in sys.argv[1:]:
            p = Path(arg)
            if not p.exists():
                print(f"WARNING: {p} does not exist, skipping", file=sys.stderr)
                continue
            paths.append(p)
    else:
        # Fallback: scan tests/ directory (used when pass_filenames=false)
        tests_dir = Path("tests")
        if not tests_dir.is_dir():
            return 0
        paths = list(iter_test_files(tests_dir))

    all_violations: list[str] = []
    for path in paths:
        all_violations.extend(check_file(path))

    if all_violations:
        print("Trivial assertion violations found:")
        for v in all_violations:
            print(f"  {v}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
