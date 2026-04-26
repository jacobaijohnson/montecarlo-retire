#!/usr/bin/env python3
"""Pre-commit hook: reject substring-based enum checks in Python files.

Catches patterns like ``'married' in ...`` or ``'single' in ...`` which
indicate that code is comparing against raw string values instead of using
the proper Enum members (e.g. FilingStatus.MARRIED_FILING_JOINTLY.value).
"""

import re
import sys
from pathlib import Path

# Matches 'married' in or "single" in (with optional surrounding whitespace)
PATTERN = re.compile(r"""['"](?:married|single)['"]\s+in\s+""")


def check_file(path: Path) -> list[str]:
    violations: list[str] = []
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        return [f"ERROR reading {path}: {exc}"]

    for lineno, line in enumerate(lines, start=1):
        if PATTERN.search(line):
            violations.append(f"{path}:{lineno}: substring enum check: {line.rstrip()}")
    return violations


def main() -> int:
    if len(sys.argv) < 2:
        return 0

    all_violations: list[str] = []
    for arg in sys.argv[1:]:
        path = Path(arg)
        if not path.exists():
            print(f"WARNING: {path} does not exist, skipping", file=sys.stderr)
            continue
        all_violations.extend(check_file(path))

    if all_violations:
        print("Substring enum-check violations found:")
        for v in all_violations:
            print(f"  {v}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
