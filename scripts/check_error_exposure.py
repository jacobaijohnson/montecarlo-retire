#!/usr/bin/env python3
"""Pre-commit hook to detect exception-detail exposure in API code.

Catches patterns that may leak internal error details to API responses:

  - str(e), repr(e)                          — direct conversion
  - f"...{e}...", f"...{exc}..."             — f-string interpolation
  - "msg" + str(e), "msg" + repr(e)          — concatenation
  - logger.error(e), logger.warning(str(e))  — log calls with raw exception
"""

import ast
import logging
import sys
from pathlib import Path

logging.basicConfig(format="%(levelname)s: %(message)s", level=logging.WARNING)
log = logging.getLogger(__name__)

_LOG_METHODS = {"debug", "info", "warning", "error", "critical", "exception", "log"}


class ErrorExposureVisitor(ast.NodeVisitor):
    """AST visitor that finds exception-variable usage in string/log contexts."""

    def __init__(self, filepath: Path) -> None:
        self.filepath = filepath
        self.violations: list[tuple[int, str]] = []
        self._except_vars: set[str] = set()

    # ------------------------------------------------------------------
    # Scope tracking: enter/leave ExceptHandler to know bound names
    # ------------------------------------------------------------------

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        if node.name:
            self._except_vars.add(node.name)
            self.generic_visit(node)
            self._except_vars.discard(node.name)
        else:
            self.generic_visit(node)

    # ------------------------------------------------------------------
    # Helpers — return typed data so callers avoid type: ignore
    # ------------------------------------------------------------------

    def _exc_name(self, node: ast.expr) -> str | None:
        """Return the exception variable name if *node* is one, else None."""
        if isinstance(node, ast.Name) and node.id in self._except_vars:
            return node.id
        return None

    def _str_repr_of_exc(self, node: ast.expr) -> tuple[str, str] | None:
        """Return (func_name, arg_name) if node is str(<exc>) / repr(<exc>)."""
        if not isinstance(node, ast.Call):
            return None
        if not isinstance(node.func, ast.Name):
            return None
        if node.func.id not in {"str", "repr"}:
            return None
        if not node.args:
            return None
        exc_var = self._exc_name(node.args[0])
        if exc_var is None:
            return None
        return node.func.id, exc_var

    def _record(self, lineno: int, pattern: str) -> None:
        self.violations.append((lineno, pattern))

    # ------------------------------------------------------------------
    # Pattern 1: str(e) / repr(e)  — direct Call to builtins
    # ------------------------------------------------------------------

    def visit_Call(self, node: ast.Call) -> None:
        if self._except_vars:
            # str(e) / repr(e)
            sr = self._str_repr_of_exc(node)
            if sr is not None:
                func_name, arg_name = sr
                self._record(node.lineno, f"{func_name}({arg_name})")

            # logger.*(e), logger.*(str(e)), logger.*(repr(e))
            elif (
                isinstance(node.func, ast.Attribute)
                and node.func.attr in _LOG_METHODS
                and node.args
            ):
                first_arg = node.args[0]
                exc_var = self._exc_name(first_arg)
                if exc_var is not None:
                    attr = node.func.attr
                    self._record(node.lineno, f"logger.{attr}({exc_var})")
                else:
                    sr2 = self._str_repr_of_exc(first_arg)
                    if sr2 is not None:
                        func_name, arg_name = sr2
                        attr = node.func.attr
                        self._record(
                            node.lineno,
                            f"logger.{attr}({func_name}({arg_name}))",
                        )

        self.generic_visit(node)

    # ------------------------------------------------------------------
    # Pattern 2: f-strings — f"...{e}..." or f"...{str(e)}..."
    # ------------------------------------------------------------------

    def visit_JoinedStr(self, node: ast.JoinedStr) -> None:
        if not self._except_vars:
            self.generic_visit(node)
            return

        for value in node.values:
            if not isinstance(value, ast.FormattedValue):
                continue
            inner = value.value
            exc_var = self._exc_name(inner)
            if exc_var is not None:
                self._record(node.lineno, f"f-string with {{{exc_var}}}")
            else:
                sr = self._str_repr_of_exc(inner)
                if sr is not None:
                    func_name, arg_name = sr
                    self._record(
                        node.lineno,
                        f"f-string with {{{func_name}({arg_name})}}",
                    )

        self.generic_visit(node)

    # ------------------------------------------------------------------
    # Pattern 3: "..." + str(e) / "..." + repr(e) (BinOp concatenation)
    # ------------------------------------------------------------------

    def visit_BinOp(self, node: ast.BinOp) -> None:
        if self._except_vars and isinstance(node.op, ast.Add):
            for operand in (node.left, node.right):
                sr = self._str_repr_of_exc(operand)
                if sr is not None:
                    func_name, arg_name = sr
                    self._record(
                        node.lineno,
                        f"string concatenation with {func_name}({arg_name})",
                    )
                    break  # report once per BinOp node

        self.generic_visit(node)


def check_file(filepath: Path) -> list[str]:
    try:
        content = filepath.read_text(encoding="utf-8", errors="replace")
        tree = ast.parse(content, filename=str(filepath))
    except SyntaxError as exc:
        # Log and continue — a SyntaxError in source is not our problem to fix
        log.warning("%s:%s: SyntaxError skipped: %s", filepath, exc.lineno, exc.msg)
        return []

    visitor = ErrorExposureVisitor(filepath)
    visitor.visit(tree)

    return [
        f"{filepath}:{line}: {pattern} — may expose internal error details"
        for line, pattern in visitor.violations
    ]


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: check_error_exposure.py <files...>")
        return 0

    all_violations: list[str] = []

    for filepath in sys.argv[1:]:
        path = Path(filepath)
        if not path.exists():
            log.warning("%s does not exist, skipping", path)
            continue
        if path.suffix != ".py":
            continue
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
