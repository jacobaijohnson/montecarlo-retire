#!/usr/bin/env python3
"""Pre-commit hook to detect str(exception) usage in API code."""

import ast
import sys
from pathlib import Path


class ErrorExposureVisitor(ast.NodeVisitor):
    """AST visitor that finds exception variable usage in string contexts."""

    def __init__(self, filepath: Path):
        self.filepath = filepath
        self.violations: list[tuple[int, str]] = []
        self._except_vars: set[str] = set()

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        if node.name:
            self._except_vars.add(node.name)
            self.generic_visit(node)
            self._except_vars.discard(node.name)
        else:
            self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        if not self._except_vars:
            self.generic_visit(node)
            return

        if isinstance(node.func, ast.Name) and node.func.id in {"str", "repr"}:
            if node.args and isinstance(node.args[0], ast.Name):
                if node.args[0].id in self._except_vars:
                    self.violations.append((
                        node.lineno,
                        f"{node.func.id}({node.args[0].id})"
                    ))

        self.generic_visit(node)

    def visit_JoinedStr(self, node: ast.JoinedStr) -> None:
        if not self._except_vars:
            self.generic_visit(node)
            return

        for value in node.values:
            if isinstance(value, ast.FormattedValue):
                if isinstance(value.value, ast.Name):
                    if value.value.id in self._except_vars:
                        self.violations.append((
                            node.lineno,
                            f'f-string with {{{value.value.id}}}'
                        ))

        self.generic_visit(node)


def check_file(filepath: Path) -> list[str]:
    try:
        content = filepath.read_text()
        tree = ast.parse(content, filename=str(filepath))
    except SyntaxError as e:
        return [f"{filepath}:{e.lineno}: Syntax error: {e.msg}"]

    visitor = ErrorExposureVisitor(filepath)
    visitor.visit(tree)

    return [
        f"{filepath}:{line}: {pattern} - may expose internal error details"
        for line, pattern in visitor.violations
    ]


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: check_error_exposure.py <files...>")
        return 0

    all_violations = []

    for filepath in sys.argv[1:]:
        path = Path(filepath)
        if path.exists() and path.suffix == ".py":
            violations = check_file(path)
            all_violations.extend(violations)

    if all_violations:
        print("Error exposure violations found:")
        for v in all_violations:
            print(f"  {v}")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
