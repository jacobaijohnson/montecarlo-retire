"""Back-compat shim: retire.engine → retire.domain.

This package was renamed to ``retire.domain`` as part of the hexagonal
layout migration (Phase 4.1a).  Importing from ``retire.engine`` still
works but emits a ``DeprecationWarning``.
"""

import importlib
import warnings

warnings.warn(
    "retire.engine has been renamed to retire.domain. "
    "Update your imports to use 'from retire.domain import ...' instead.",
    DeprecationWarning,
    stacklevel=2,
)


def __getattr__(name: str):
    return getattr(importlib.import_module("retire.domain"), name)
