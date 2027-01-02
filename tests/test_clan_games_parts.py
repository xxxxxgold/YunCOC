"""The Clan Games' parts (farmbot/clangamesparts), moved out of
farmbot/tasks/clan_games.py: what tests and live test scripts replace on
farmbot.tasks.clan_games still reaches the code that reads it."""

import dis
import types
from pathlib import Path

import pytest

from farmbot.tasks import clan_games

PARTS = sorted(p for p in (Path(__file__).parent.parent / "farmbot" / "clangamesparts").glob("*.py")
               if p.stem != "__init__")
# Replaced on farmbot.tasks.clan_games itself: code reading one stays in clan_games.py (add to these when a test
# replaces another).
REPLACED = {
    "_choose", "_close_popup", "_glyph_fraction", "_green", "_ocr", "_open_tile", "_show_page", "_title",
    "catch_note", "close_board", "collect_rewards", "going", "note_says", "open_board", "phase", "play",
    "read_board", "read_going", "read_popup", "read_progress", "read_score", "read_tiles", "ready", "stuck_after",
    "tell"}


def _read(code):
    """The module's names ``code`` reads (not a local of the same name: Memory.load has its own ``going``)."""
    for i in dis.get_instructions(code):
        if i.opname in ("LOAD_GLOBAL", "LOAD_NAME"):
            yield i.argval
    for part in code.co_consts:
        if isinstance(part, types.CodeType):
            yield from _read(part)


@pytest.mark.parametrize("path", PARTS, ids=lambda p: p.stem)
def test_a_part_reads_no_name_replaced_on_the_clan_games_module(path):
    read = set(_read(compile(path.read_text(encoding="utf-8"), str(path), "exec")))
    assert not read & REPLACED, f"clan_games.{read & REPLACED} replaced in a test wouldn't reach {path.name}"


def test_every_name_replaced_is_still_on_the_clan_games_module():
    assert not [name for name in REPLACED if not hasattr(clan_games, name)]


def test_memory_load_handles_short_going_and_rewards_clips_edges(tmp_path):
    import json
    import numpy as np
    from farmbot.clangamesparts import memory as cg_mem, rewards as cg_rewards, units as cg_units

    bad = tmp_path / "cg.json"
    bad.write_text(json.dumps({"ends": None, "going": ["only_one"], "known": []}), encoding="utf-8")
    loaded = cg_mem.Memory.load(bad, None)
    assert loaded.going is None
    loaded.save(bad, None)
    assert bad.is_file()

    # Edge reward at (5, 5) must clip to 0 without negative slice start wrap.
    green_screen = np.full((100, 100, 3), (0, 220, 0), np.uint8)
    picks = cg_rewards.reward_picks(green_screen, [], [[(5, 5)]])
    assert picks == [(5, 5)]

    # Cached _sized_unit returns same object for identical (picture, size).
    pic = np.full((24, 24, 3), 120, np.uint8)
    assert cg_units._sized_unit(pic, 1.5) is cg_units._sized_unit(pic, 1.5)


def test_cycle45_board_negative_slices_and_fraction_parsing():
    from types import SimpleNamespace
    import numpy as np

    from farmbot.clangamesparts import board, reading
    from farmbot.vision import Match

    # Top-edge medal near y=20 produces cy=-77; upper slice bounds must clamp to 0 without wrapping.
    screen = np.full((920, 1200, 3), (120, 140, 20), dtype=np.uint8)
    assert not board.is_builder_card(screen, (-80, -77))
    fake_font = SimpleNamespace(read_number=lambda *a: 100)
    fake_game = SimpleNamespace(
        screen=screen,
        vision=SimpleNamespace(font=lambda _n: fake_font),
        find_all=lambda _n: [Match("m", 10, 20, 1.0, 20, 20)],
    )
    tiles = board.read_tiles(fake_game)
    assert len(tiles) == 1 and tiles[0].art.size == 0 and tiles[0].points is None

    # _fraction handles multiple numbers on a line, invalid first match, and space-grouped thousands.
    assert reading._fraction(["Score 1200 300/4000"]) == (300, 4000)
    assert reading._fraction(["1/0 2/3"]) == (2, 3)
    assert reading._fraction(["2/3 50"]) == (2, 3)
    assert reading._fraction(["3 000 / 4 000"]) == (3000, 4000)
