"""Regression tests for Cycle 57 clan_games and village fixes."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from farmbot.clangamesparts import memory as cg_mem, rewards as cg_rewards
from farmbot.clangamesparts.board import Tile
from farmbot.config import ClanGamesConfig, WallsConfig
from farmbot.device import GameNotInstalled
from farmbot.game import Stopped, T
from farmbot.tasks import clan_games, village
from farmbot.tasks.search import Loot


def test_clan_games_empty_tile_art_does_not_crash_or_match():
    empty = np.zeros((0, 0, 3), np.uint8)
    assert cg_mem._signature(empty).shape == (16, 16)
    assert cg_mem._same_picture(empty, empty) is False
    mem = cg_mem.Memory()
    tile = Tile((10, 10), 200, empty, name="Test", text="Do stuff", kind="stars")
    mem.keep(tile)
    assert mem.known == []
    assert mem.recall(tile) is False
    mem.forget(tile)


def test_clan_games_rewards_save_propagates_fatal_exceptions():
    class _Game:
        def __init__(self, exc):
            self._exc = exc

        def refresh(self):
            raise self._exc

    with pytest.raises(Stopped):
        cg_rewards._save(_Game(Stopped()), "rewards")
    with pytest.raises(GameNotInstalled):
        cg_rewards._save(_Game(GameNotInstalled("pkg", "ser")), "rewards")


def test_clan_games_while_going_preserves_memory_when_read_going_fails(monkeypatch):
    mem = cg_mem.Memory(going=("Destroy 5 Air Defenses", "stars"), sure=False)
    monkeypatch.setattr(clan_games, "read_going", lambda g: None)
    visit = clan_games._while_going(SimpleNamespace(), ClanGamesConfig(), mem, None, None)
    assert mem.going == ("Destroy 5 Air Defenses", "stars")
    assert mem.sure is False
    assert visit.going is True and visit.name == "Destroy 5 Air Defenses" and visit.kind == "stars"


def test_clan_games_from_board_failed_trash_tracks_active_swap_and_does_not_fall_through(monkeypatch):
    started_names: list[str] = []
    chosen_tile = Tile((100, 100), 500, np.full((20, 20, 3), 120, np.uint8), name="Good", text="Win", kind="stars")
    bad_tile = Tile((200, 100), 600, np.full((20, 20, 3), 80, np.uint8), name="Bad", text="Bad", kind=None)
    monkeypatch.setattr(clan_games, "read_board", lambda g: [chosen_tile, bad_tile])
    monkeypatch.setattr(clan_games, "_unit_pictures", lambda g: {})
    monkeypatch.setattr(clan_games, "unit_on", lambda a, p: None)
    monkeypatch.setattr(clan_games, "_choose", lambda *a, **k: chosen_tile)
    monkeypatch.setattr(clan_games, "open_board", lambda g: True)
    monkeypatch.setattr(clan_games, "start", lambda g, t, m=None: started_names.append(t.name) or True)
    monkeypatch.setattr(clan_games, "trash", lambda g: False)
    monkeypatch.setattr(clan_games, "_close_popup", lambda g: None)

    mem = cg_mem.Memory()
    cfg = ClanGamesConfig(trade_in=True, clear_out=True)
    visit = clan_games._from_board(SimpleNamespace(), cfg, False, mem, None, finished=True, visit=clan_games.Visit())
    assert started_names == ["Bad"]  # never fell through to start "Good"
    assert visit.going is True and visit.wait == clan_games.UNSURE_WAIT and visit.name == "Bad"
    assert mem.going == ("Bad", None)


def test_clan_games_play_checks_goal_even_when_post_completion_read_score_is_none(monkeypatch):
    mem = cg_mem.Memory(going=("Win 1", "stars"), going_points=300, score=3800)
    monkeypatch.setattr(clan_games, "ready", lambda g: True)
    monkeypatch.setattr(clan_games, "open_board", lambda g: True)
    monkeypatch.setattr(clan_games, "close_board", lambda g: None)
    scores = iter([(3800, 4000), None])
    monkeypatch.setattr(clan_games, "read_score", lambda g: next(scores))
    monkeypatch.setattr(clan_games, "going", lambda g: True)
    monkeypatch.setattr(clan_games, "read_progress", lambda g: (1, 1))
    game = SimpleNamespace(wait=lambda s: None, find_all=lambda n: [], stop_event=SimpleNamespace(is_set=lambda: False))
    cfg = ClanGamesConfig(goal=4000)
    visit = clan_games.play(game, cfg, False, mem)
    assert visit.capped is True and mem.score == 4100


def test_clan_games_note_says_runs_raw_ocr_once(monkeypatch):
    part = np.full((24, 80, 3), 100, np.uint8)
    raw_calls: list[int] = []

    def fake_ocr(img, zoom):
        if img is part:
            raw_calls.append(1)
        return []

    monkeypatch.setattr(clan_games, "_glyph_fraction", lambda p, v: None)
    monkeypatch.setattr(clan_games, "_ocr", fake_ocr)
    assert clan_games.note_says(part) == ""
    assert len(raw_calls) == 1


def test_village_fatal_guards_wall_sort_tracking_and_clear_popups_chest_fallthrough(monkeypatch):
    closed: list[int] = []
    monkeypatch.setattr(village, "close_all_windows", lambda g: closed.append(1))
    monkeypatch.setattr(village, "deselect", lambda g: closed.append(2))
    monkeypatch.setattr(village, "_castle_spots", lambda g: [(100, 100, 10, [(0, 0)])])
    game = SimpleNamespace(
        tap=lambda x, y: (_ for _ in ()).throw(GameNotInstalled("pkg", "ser")),
        stop_event=SimpleNamespace(is_set=lambda: False),
    )
    with pytest.raises(GameNotInstalled):
        village.collect_treasury(game)
    assert closed == []

    # _on_water handles out-of-bounds coordinates safely
    assert village._on_water(np.zeros((50, 50, 3), np.uint8), -100, -100) is False
    assert village._on_water(np.zeros((50, 50, 3), np.uint8), 500, 500) is False

    # Pass 2 of _upgrade_walls must not call first_wall when Pass 1 failed sorting
    called: list[str] = []
    g2 = SimpleNamespace(
        _walls_sorted=False,
        has=lambda n: n == T.SORT_COST_MIN,
        refresh=lambda: np.zeros((10, 10, 3), np.uint8),
    )
    monkeypatch.setattr(village, "set_filter", lambda *a, **k: False)
    monkeypatch.setattr(village, "first_wall", lambda g: called.append("first") or None)
    monkeypatch.setattr(village, "find_wall_entry", lambda g: called.append("find") or None)
    village._upgrade_walls(g2, WallsConfig(), Loot(1_000_000, 1_000_000, 0), ["elixir"],
                           {"gold": 0, "elixir": 0}, {}, in_list=True)
    assert called == ["find"]

    # clear_popups falls through to POPUP_BUTTONS when open_event_chests returns 0
    clicked: list[str] = []
    g3 = SimpleNamespace(
        screen=np.zeros((100, 100, 3), np.uint8),
        size=(100, 100),
        refresh=lambda: np.zeros((100, 100, 3), np.uint8),
        has=lambda n: n == T.OKAY,
        click=lambda n, **k: clicked.append(n) or (len(clicked) == 1),
        wait=lambda s: None,
    )
    monkeypatch.setattr(village, "close_ad", lambda g: False)
    monkeypatch.setattr(village, "pick_reward", lambda g: False)
    monkeypatch.setattr(village, "close_rate_dialog", lambda g: False)
    monkeypatch.setattr(village, "in_chest_room", lambda g: True)
    monkeypatch.setattr(village, "disconnected", lambda g: False)
    monkeypatch.setattr(village, "open_event_chests", lambda g: 0)
    monkeypatch.setattr(village, "other_device_reload", lambda g: None)
    from farmbot.tasks import search

    monkeypatch.setattr(search, "refresh_for_new_content", lambda g: False)
    assert village.clear_popups(g3, rounds=2) == 1
    assert clicked[:1] == [T.OKAY]
