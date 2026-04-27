"""Back-compat shim: retire.db → retire.adapters.outbound.postgres.

This package was renamed as part of the hexagonal layout migration (Phase 4.1b).
Importing from ``retire.db`` still works but emits a ``DeprecationWarning``.
"""
import importlib
import warnings

warnings.warn(
    "retire.db has been renamed to retire.adapters.outbound.postgres. "
    "Update your imports accordingly.",
    DeprecationWarning,
    stacklevel=2,
)

def __getattr__(name: str):
    return getattr(importlib.import_module("retire.adapters.outbound.postgres"), name)
