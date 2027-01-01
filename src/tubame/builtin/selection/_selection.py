"""Stateless policies for model-owned selections over unique, non-None keys."""

from collections.abc import Sequence


def move_selection[K](keys: Sequence[K], selected: K | None, delta: int, *, wrap: bool = False) -> K | None:
    """Move by signed rows, clamping by default. Missing keys start at the first row.

    An empty sequence returns None. On a missing selection the first row is
    returned without applying delta. The caller owns focus and scrolling.
    """
    if not keys:
        return None
    if selected is None:
        return keys[0]
    try:
        target = keys.index(selected) + delta
    except ValueError:
        return keys[0]
    return keys[target % len(keys) if wrap else max(0, min(target, len(keys) - 1))]


def reconcile_selection[K](old: Sequence[K], new: Sequence[K], selected: K | None) -> K | None:
    """Keep the key, then its former position (clamped), then the first key, or None."""
    if not new:
        return None
    if selected is None:
        return new[0]
    if selected in new:
        return selected
    try:
        index = old.index(selected)
    except ValueError:
        return new[0]
    return new[min(index, len(new) - 1)]
