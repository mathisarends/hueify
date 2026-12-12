"""What every resource has in common: identity, lookup, events and checked calls."""

from hueify.handles.calls import results, single, write
from hueify.handles.collection import (
    Collection,
    ModelCollection,
    Selection,
    exact_match,
)
from hueify.handles.handle import Handle, ModelHandle

__all__ = [
    "Collection",
    "Handle",
    "ModelCollection",
    "ModelHandle",
    "Selection",
    "exact_match",
    "results",
    "single",
    "write",
]
