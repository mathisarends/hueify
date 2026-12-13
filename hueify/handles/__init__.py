"""What every resource has in common: identity, lookup, events and checked calls."""

from hueify.handles.calls import results, single, write
from hueify.handles.collection import (
    Collection,
    ModelCollection,
    Selection,
    exact_match,
)
from hueify.handles.handle import Handle, ModelHandle
from hueify.handles.observable import Observable

__all__ = [
    "Collection",
    "Handle",
    "ModelCollection",
    "ModelHandle",
    "Observable",
    "Selection",
    "exact_match",
    "results",
    "single",
    "write",
]
