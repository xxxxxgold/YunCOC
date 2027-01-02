"""The Build list's parts (farmbot/buildlistparts), moved out of
farmbot/tasks/build_list.py: what tests and live test scripts replace on
farmbot.tasks.build_list still reaches the code that reads it."""

import ast
from pathlib import Path

import pytest

from farmbot.tasks import build_list

PARTS = sorted(p for p in (Path(__file__).parent.parent / "farmbot" / "buildlistparts").glob("*.py")
               if p.stem != "__init__")
# Replaced on farmbot.tasks.build_list itself: code reading one stays in build_list.py (add to these when a test replaces
# another).
REPLACED = {
    "LIST_SCREENS", "_set_filter", "list_ends_here", "list_still", "price_affordable", "priced", "rows",
    "set_filter", "settle_list"}


@pytest.mark.parametrize("path", PARTS, ids=lambda p: p.stem)
def test_a_part_reads_no_name_replaced_on_the_build_list_module(path):
    read = {n.id for n in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    assert not read & REPLACED, f"build_list.{read & REPLACED} replaced in a test wouldn't reach {path.name}"


def test_every_name_replaced_is_still_on_the_build_list_module():
    assert not [name for name in REPLACED if not hasattr(build_list, name)]


def test_buildlist_clamps_negative_and_empty_slices_and_skips_missing_place_ok():
    import numpy as np
    from types import SimpleNamespace
    from farmbot.buildlistparts import looks, reading, windows
    from farmbot.vision import Match

    red = np.full((100, 400, 3), (0, 0, 255), np.uint8)
    assert reading._median_hsv(red, 10, -10, 50, -2) is None
    assert reading.price_affordable(red, Match("c", 5, 50, 1.0, 20, 20)) is None
    assert reading.price_affordable(red, Match("c", 300, 200, 1.0, 20, 20)) is None
    assert reading.list_still(red, red) is False
    assert looks.row_look(red, 200, 20) == ()
    assert windows.pay_button(SimpleNamespace(screen=None), "gold") is None
    assert windows.shows_gems(red, 10, -5, np.zeros((10, 10, 3), np.uint8)) is False

    calls = []
    fake_game = SimpleNamespace(
        has=lambda _n: True,
        find_all=lambda name, **_k: calls.append(name) or [],
        size=(860, 672),
    )
    assert windows.placing(fake_game) is None
    assert calls == ["buttons/place_cancel"]  # PLACE_OK skipped when no cross found
