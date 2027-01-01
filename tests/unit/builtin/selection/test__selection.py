from typing import assert_type

from tubame.builtin.selection import move_selection, reconcile_selection


def test_movement_and_wrap() -> None:
    rows = ("one", "two", "three")
    assert_type(move_selection(rows, "two", 1), str | None)
    assert move_selection(rows, "one", -1) == "one"
    assert move_selection(rows, "one", -4, wrap=True) == "three"
    assert move_selection(rows, "unknown", 1) == "one"
    assert move_selection(rows, None, 1) == "one"
    assert move_selection((), "one", 2) is None


def test_update_keeps_identity_then_clamps_former_position() -> None:
    rows = (1, 2, 3)
    assert_type(reconcile_selection(rows, (3, 2), 3), int | None)
    assert reconcile_selection(rows, (3, 2), 3) == 3
    assert reconcile_selection(rows, (1, 4, 3), 2) == 4
    assert reconcile_selection(rows, (1,), 3) == 1
    assert reconcile_selection(rows, (), 3) is None
