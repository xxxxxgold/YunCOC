"""Regression tests for Cycle 55 builder, search, war, ranked, and clan fixes."""

from __future__ import annotations

from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from farmbot.builderparts.heroes import hero_charges
from farmbot.config import BuilderConfig, Config, SearchConfig
from farmbot.device import GameNotInstalled
from farmbot.game import Stopped, T
from farmbot.tasks import builder, clan, ranked, search, war
from farmbot.tasks.search import Loot


def test_go_to_home_village_skips_zoom_out_when_boat_already_visible(monkeypatch):
    zoomed: list[int] = []
    taps: list[tuple[int, int]] = []
    screen = np.zeros((920, 1177, 3), np.uint8)

    class _Game:
        def __init__(self):
            self.screen = screen

        def zoom_out(self):
            zoomed.append(1)
            return True

        def tap(self, x, y):
            taps.append((x, y))

        def has(self, _):
            return True

        def find(self, name):
            return SimpleNamespace(point=(700, 150), x=700, y=150, h=40)

    game = _Game()
    monkeypatch.setattr(builder, "in_builder_base", lambda g: True)
    monkeypatch.setattr(builder, "_home_loaded", lambda g, n: True)
    monkeypatch.setattr(builder, "_REAL_FIND_SCALED", builder._find_scaled)
    assert builder.go_to_home_village(game) is True
    assert zoomed == [] and taps == [(700, 150)]


def test_builder_upgrade_walls_propagates_game_not_installed_and_no_refresh_deselect(monkeypatch):
    closed: list[int] = []
    deselect_calls: list[bool] = []

    from farmbot.game import Game

    class _Game(Game):
        def __init__(self):
            pass

        def has(self, _):
            return True

        def deselect(self, refresh=True):
            deselect_calls.append(refresh)
            return False

    monkeypatch.setattr(builder, "free_builders", lambda g: 0)
    cfg = BuilderConfig(walls=True)
    assert builder.upgrade_walls(_Game(), cfg, lambda: Loot(500_000, 500_000, 0), {"gold": 0, "elixir": 0}) == 0
    assert deselect_calls == [False]

    monkeypatch.setattr(builder, "free_builders", lambda g: 1)
    monkeypatch.setattr(builder, "_upgrade_walls", lambda *a, **k: (_ for _ in ()).throw(GameNotInstalled("pkg", "ser")))
    monkeypatch.setattr(builder.village, "close_all_windows", lambda g: closed.append(1))
    with pytest.raises(GameNotInstalled):
        builder.upgrade_walls(_Game(), cfg, lambda: Loot(500_000, 500_000, 0), {"gold": 0, "elixir": 0},
                              known={"gold": {"price": 1000}, "elixir": {"price": 1000}})
    assert closed == []


def test_builder_cut_off_detects_home_village_reload_and_hero_charges_clamps():
    class _Game:
        def __init__(self):
            self.now = 0.0

        def check_in_front(self):
            pass

        def has(self, name):
            return name in (T.BATTLE, T.BUILD)

        def click(self, name):
            return False

        def find(self, name, **kw):
            return name in (T.BATTLE, T.BUILD)

        def wait(self, s, exact=False):
            self.now += s

        def refresh(self):
            return np.zeros((100, 100, 3), np.uint8)

    assert builder._cut_off(_Game()) is True

    # Negative x/y near top-left edge must not wrap around in numpy slice
    purple_edge = np.zeros((60, 60, 3), np.uint8)
    purple_edge[:, -25:] = (255, 0, 255)  # bright purple on RIGHT edge only
    cfg = BuilderConfig(hero_x=5, card_y=5)
    assert hero_charges(purple_edge, cfg) == 0


def test_search_obstructed_handled_in_wait_for_base_and_too_deep_reraises(monkeypatch):
    with pytest.raises(GameNotInstalled):
        search.too_deep(lambda l: (_ for _ in ()).throw(GameNotInstalled("pkg", "ser")),
                        Loot(100, 100, 0), SearchConfig(min_loot_reach=0.5))
    with pytest.raises(Stopped):
        search.too_deep(lambda l: (_ for _ in ()).throw(Stopped()),
                        Loot(100, 100, 0), SearchConfig(min_loot_reach=0.5))

    # _wait_for_base dismisses obstructed-layout popup even after wait begins
    step = {"n": 0}
    obstructed_calls: list[int] = []

    class _Game:
        screen = np.zeros((920, 1177, 3), np.uint8)
        size = (1177, 920)
        ui_scale = 1.0
        now = 0.0

        def clock(self):
            return self.now

        def wait(self, s, exact=False):
            self.now += s

        def refresh(self):
            step["n"] += 1
            return self.screen

        def has(self, name):
            return name == T.LAYOUT_OBSTRUCTED

        def find(self, name, **kw):
            return name == T.NEXT and step["n"] >= 2

        def prefetch(self, looks):
            pass

    from farmbot.tasks import village

    monkeypatch.setattr(village, "attack_despite_obstructed_layout",
                        lambda g: obstructed_calls.append(1) or (step["n"] == 1))
    assert search._wait_for_base(_Game(), timeout=5.0) is True
    assert obstructed_calls == [1]


def test_war_greyed_out_scaled_and_none_screen_and_attacks_skips_leave_when_unentered(monkeypatch):
    assert war.greyed_out(SimpleNamespace(screen=None, has=lambda _: True)) is False

    # Scaled greyed Attack! button at 0.94x inside panel
    tpl = np.full((30, 80, 3), 128, np.uint8)
    cv2.putText(tpl, "ATK", (10, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (220, 220, 220), 2)
    scaled = cv2.resize(tpl, None, fx=0.94, fy=0.94, interpolation=cv2.INTER_LINEAR)
    screen = np.zeros((920, 1177, 3), np.uint8)
    sh, sw = scaled.shape[:2]
    screen[760:760 + sh, 500:500 + sw] = scaled
    game = SimpleNamespace(
        screen=screen,
        has=lambda n: n == T.WAR_ATTACK,
        vision=SimpleNamespace(
            library=SimpleNamespace(get=lambda n: [(T.WAR_ATTACK, tpl)]),
            scales={},
            window_scale=0.94,
        ),
    )
    assert war.greyed_out(game) is True

    # attacks() skips leave() when open_war returned None, and skips leave() on GameNotInstalled
    left: list[int] = []
    monkeypatch.setattr(war, "leave", lambda g: left.append(1))
    monkeypatch.setattr(war, "_late", lambda g: False)
    monkeypatch.setattr(war, "open_war", lambda g: None)
    assert war.attacks(SimpleNamespace(), Config()) == 0
    assert left == []

    monkeypatch.setattr(war, "open_war", lambda g: (_ for _ in ()).throw(GameNotInstalled("pkg", "ser")))
    with pytest.raises(GameNotInstalled):
        war.attacks(SimpleNamespace(), Config())
    assert left == []


def test_ranked_open_menu_accepts_cooldown_and_clan_close_chat_reuses_frame():
    clicks: list[str] = []

    class _RankedGame:
        screen = np.zeros((100, 100, 3), np.uint8)

        def refresh(self):
            return self.screen

        def has(self, name):
            return name == T.ATTACK_COOLDOWN

        def find(self, name):
            return name == T.ATTACK_COOLDOWN

        def click(self, name):
            clicks.append(name)
            return False

    assert ranked.open_menu(_RankedGame()) is True
    assert clicks == []

    refreshes: list[int] = []

    class _ClanGame:
        screen = np.zeros((100, 100, 3), np.uint8)

        def has(self, name):
            return name == T.CLOSE_CHAT

        def refresh(self):
            refreshes.append(1)
            return self.screen

        def click(self, name):
            return name == T.CLOSE_CHAT

        def wait(self, s):
            pass

    clan.close_chat(_ClanGame())
    assert refreshes == []


def test_go_to_builder_base_skips_zoom_out_when_home_boat_already_clear(monkeypatch):
    from farmbot.vision import Match

    zooms: list[int] = []
    taps: list[tuple[int, int]] = []
    event_bar = [False]

    class _SailGame:
        screen = np.zeros((920, 1177, 3), np.uint8)
        size = (1177, 920)
        vision = SimpleNamespace(library=SimpleNamespace(get=lambda n: []))

        def has(self, name):
            return name in (T.BB_HOME_BOAT, T.CAPITAL_COLLAPSE)

        def find(self, name, region=None):
            if name == T.CAPITAL_COLLAPSE:
                return Match(name, 555, 868, 0.95, 20, 20) if event_bar[0] else None
            if name == T.BB_HOME_BOAT:
                return Match(name, 341, 699, 0.95, 40, 40)
            return None

        def zoom_out(self):
            zooms.append(1)

        def refresh(self):
            return self.screen

        def wait(self, s):
            pass

        def tap(self, x, y):
            taps.append((x, y))

        def tap_match(self, m):
            event_bar[0] = False

        def wait_for(self, name, timeout=0, region=None):
            return True

    monkeypatch.setattr(builder, "in_builder_base", lambda g: False)
    monkeypatch.setattr(builder, "_behind_battle", lambda g, pt: False)
    assert builder.go_to_builder_base(_SailGame()) is True
    assert zooms == [] and taps == [(341, 699)]

    # When the event bar is open, go_to_builder_base folds it first and STILL skips zoom_out when the boat is clear.
    event_bar[0] = True
    taps.clear()
    assert builder.go_to_builder_base(_SailGame()) is True
    assert zooms == [] and taps == [(341, 699)] and event_bar[0] is False

    # When the boat is behind the Battle button, go_to_builder_base falls back to zoom_out + _home_boat.
    behind = [True]
    monkeypatch.setattr(builder, "_behind_battle", lambda g, pt: behind[0])

    class _BlockedSailGame(_SailGame):
        def zoom_out(self):
            zooms.append(1)
            behind[0] = False

    taps.clear()
    assert builder.go_to_builder_base(_BlockedSailGame()) is True
    assert len(zooms) == 1 and taps == [(341, 699)]
