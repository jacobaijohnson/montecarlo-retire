"""Back-compat shim: retire.api → retire.adapters.inbound.http.

This package was renamed as part of the hexagonal layout migration (Phase 4.1c).
Importing from ``retire.api`` still works but emits a ``DeprecationWarning``.
"""
import importlib
import warnings

warnings.warn(
    "retire.api has been renamed to retire.adapters.inbound.http. "
    "Update your imports accordingly.",
    DeprecationWarning,
    stacklevel=2,
)

def __getattr__(name: str):
    return getattr(importlib.import_module("retire.adapters.inbound.http"), name)
