"""Typed views of untyped JSON: every place that reads an update's body goes through these, so the rest of the
code sees `dict[str, object]` and `list[object]` instead of unknowns."""

from typing import cast


def as_object(value: object) -> dict[str, object] | None:
    """A JSON object, keyed by strings, or None."""
    if not isinstance(value, dict):
        return None
    return {str(key): item for key, item in cast(dict[object, object], value).items()}


def as_list(value: object) -> list[object] | None:
    """A JSON array, or None."""
    return list(cast(list[object], value)) if isinstance(value, list) else None


def as_objects(value: object) -> list[dict[str, object]]:
    """The objects in a JSON array; anything else in it is skipped."""
    return [item for item in (as_object(v) for v in as_list(value) or []) if item is not None]
