#!/usr/bin/env python3
"""Pre-commit hook: reject hardcoded user home-directory paths in Python files.

Catches /Users/<name>, /home/<name>, and C:\\Users\\ patterns that indicate
developer-machine paths accidentally committed to source.
"""

import re
import sys
from pathlib import Path

PATTERN = re.compile(r"/Users/[a-zA-Z]|/home/[a-zA-Z]|C:\\Users\\")


def check_file(path: Path) -> list[str]:
    violations: list[str] = []
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        return [f"ERROR reading {path}: {exc}"]

    for lineno, line in enumerate(lines, start=1):
        if PATTERN.search(line):
            violations.append(f"{path}:{lineno}: hardcoded path: {line.rstrip()}")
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
        print("Hardcoded path violations found:")
        for v in all_violations:
            print(f"  {v}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
