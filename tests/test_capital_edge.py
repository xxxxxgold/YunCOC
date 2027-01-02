"""Regression tests for Cycle 56 Clan Capital fixes and CV optimizations."""

from __future__ import annotations

import warnings
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from farmbot.config import CapitalConfig
from farmbot.device import GameNotInstalled
from farmbot.game import GameNotInFront, T
from farmbot.tasks import capital


def _counted_screen(count: int, card_x: int = 100) -> np.ndarray:
    img = np.zeros((920, 1177, 3), np.uint8)
    # Lit saturated card slot when count > 0, grey when 0
    if count > 0:
        img[capital.BAR_Y - 40:capital.BAR_Y + 40, card_x - 35:card_x + 35] = (20, 200, 230)
        cv2.putText(img, f"x{count}", (card_x + 4, capital.BAR_Y - 44),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)
    else:
        img[capital.BAR_Y - 40:capital.BAR_Y + 40, card_x - 35:card_x + 35] = (80, 80, 80)
    return img


def test_drop_recovers_all_missed_quick_taps_when_emptying_ocr_counted_card():
    capital._counts.clear()
    left = {"n": 10}
    card_x = 100

    class _Game:
        def __init__(self):
            self.screen = _counted_screen(left["n"], card_x)

        def _current(self):
            return self.screen

        def refresh(self):
            self.screen = _counted_screen(left["n"], card_x)
            return self.screen

        def wait(self, s, exact=False):
            pass

        def tap(self, x, y):
            if y != capital.BAR_Y and left["n"] > 0:
                left["n"] -= 1

        def tap_many(self, pts, pause=0.0):
            # Simulate 3 dropped taps out of 9 quick taps -> only 6 land (4 remain!)
            landed = max(0, len(pts) - 3)
            left["n"] = max(0, left["n"] - landed)

    game = _Game()
    capital._drop(game, card_x, (500, 500), 10, have=10)
    assert left["n"] == 0  # all 4 remaining units were deployed one-by-one


def test_raid_capital_skips_go_home_on_game_not_installed(monkeypatch):
    went_home: list[int] = []
    monkeypatch.setattr(capital, "_find_badge", lambda g: SimpleNamespace(x=100, y=200))
    monkeypatch.setattr(capital, "_open_raid_map", lambda g: (_ for _ in ()).throw(GameNotInstalled("pkg", "ser")))
    monkeypatch.setattr(capital, "_go_home", lambda g: went_home.append(1))
    game = SimpleNamespace(
        has=lambda _: True,
        tap=lambda x, y: None,
        zoom_out=lambda: True,
        stop_event=SimpleNamespace(is_set=lambda: False),
    )
    with pytest.raises(GameNotInstalled):
        capital.raid_capital(game, CapitalConfig())
    assert went_home == []


def test_wait_for_result_map_checks_front_and_taps_reconnect():
    clicked: list[str] = []
    step = {"n": 0}

    class _Game:
        screen = None
        now = 0.0

        def clock(self):
            return self.now

        def wait(self, s, exact=False):
            self.now += s

        def check_in_front(self):
            if step["n"] == 99:
                raise GameNotInFront("closed")

        def refresh(self):
            step["n"] += 1
            self.screen = np.zeros((10, 10, 3), np.uint8)
            return self.screen

        def has(self, name):
            return name == T.TRY_AGAIN

        def find(self, name):
            return object() if (name == T.CAPITAL_RESULT_MAP and step["n"] >= 2) else None

        def click(self, name):
            if name == T.TRY_AGAIN and step["n"] == 1:
                clicked.append(name)
                return True
            return False

    assert capital._wait_for_result_map(_Game(), timeout=20.0) is True
    assert clicked == [T.TRY_AGAIN]


def test_timed_stops_scheduling_spent_unread_frost_and_pan_handles_empty_corner(monkeypatch):
    waits: list[float] = []
    lit = {"ok": True}

    class _Game:
        now = 0.0
        screen = np.zeros((20, 20, 3), np.uint8)

        def clock(self):
            return self.now

        def wait(self, s, exact=False):
            waits.append(s)
            self.now += s

        def refresh(self):
            return self.screen

        def _current(self):
            return self.screen

        def find(self, name):
            return None

        def swipe(self, *a):
            pass

    monkeypatch.setattr(capital, "slot_ready", lambda scr, x: lit["ok"])
    monkeypatch.setattr(capital, "frost_spot", lambda scr, drop: (400, 400))

    def spend_one(g, x, spot, n):
        lit["ok"] = False
        return 1

    monkeypatch.setattr(capital, "_drop", spend_one)
    army = capital.Army(troops=[], spells=[("frost", capital.ALL)], xs=[100])
    capital._timed(_Game(), army, [], (300, 300), (500, 500), 0.0)
    # Only the initial FROST_AFTER wait ran; no phantom FROST_GAP wait after card emptied
    assert len(waits) == 1

    # _pan on tiny screen (empty _corner slice) emits zero RuntimeWarning
    tiny = _Game()
    tiny.screen = np.zeros((50, 50, 3), np.uint8)
    monkeypatch.setattr(capital, "slot_ready", lambda scr, x: True)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        capital._pan(tiny, (10.0, 10.0), tiny.screen, [100])
    assert not any(issubclass(w.category, RuntimeWarning) for w in caught)


def test_lightning_spots_fallback_all_computes_buildings_once_and_heal_ahead_cropped(monkeypatch):
    # Synthetic screen with green base grass + red building cluster near (500, 400)
    screen = np.zeros((920, 1177, 3), np.uint8)
    # Base grass (HSV ~ (50, 180, 145) -> BGR)
    grass_bgr = cv2.cvtColor(np.uint8([[[50, 180, 145]]]), cv2.COLOR_HSV2BGR)[0, 0].tolist()
    screen[180:680, 220:920] = grass_bgr
    # Standing building patch (bright red, non-green/water/wall/grey)
    screen[360:440, 480:560] = (30, 30, 220)

    calls = {"n": 0}
    real_buildings = capital.buildings

    def spy_buildings(scr):
        calls["n"] += 1
        return real_buildings(scr)

    monkeypatch.setattr(capital, "buildings", spy_buildings)
    spots = capital.lightning_spots(screen, 1, by=(100, 100), within=50, fallback_all=True)
    assert len(spots) == 1 and calls["n"] == 1

    # heal_ahead finds the building near (520, 400) when miners are at (450, 400)
    spot = capital.heal_ahead(screen, (450.0, 400.0), heading=(10.0, 0.0))
    assert 450 <= spot[0] <= 560 and 350 <= spot[1] <= 450
