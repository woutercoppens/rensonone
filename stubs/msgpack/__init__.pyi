"""Minimal type stubs for msgpack (the package ships no stubs)."""

from typing import Any

from . import exceptions as exceptions

def packb(obj: Any, **kwargs: Any) -> bytes: ...
def unpackb(packed: bytes, **kwargs: Any) -> Any: ...
