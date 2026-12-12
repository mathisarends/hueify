"""What every resource has in common: identity, lookup, events and checked calls."""

from hueify.handles.calls import results, single, write
from hueify.handles.collection import (
    Collection,
    Handle,
    NativeCollection,
    Reference,
    Selection,
    exact_match,
)

__all__ = [
    "Collection",
    "Handle",
    "NativeCollection",
    "Reference",
    "Selection",
    "exact_match",
    "results",
    "single",
    "write",
]
