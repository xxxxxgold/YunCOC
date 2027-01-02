"""Regression tests for Cycle 59 tasks and core infrastructure fixes."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from farmbot import commander, text, trace, update
from farmbot.config import Config
from farmbot.device import GameNotInstalled
from farmbot.game import Stopped, T
from farmbot.geometry import Rect
from farmbot.tasks import donate, equipment, helpers, recipes, shop, super_troops, switch_account
from farmbot.vision import Match


def test_recipes_open_tab_propagates_fatal_and_x_peaks_uses_clamped_origin(monkeypatch):
    class _Game:
        def __init__(self, exc):
            self._exc = exc

        def refresh(self):
            raise self._exc

    with pytest.raises(Stopped):
        recipes._open_tab(_Game(Stopped()))
    with pytest.raises(GameNotInstalled):
        recipes._open_tab(_Game(GameNotInstalled("pkg", "ser")))

    glyph = np.zeros((10, 10), np.float32)
    glyph[2:8, 2:8] = 255.0
    screen = np.zeros((40, 60, 3), np.uint8)
    screen[12:18, 22:28] = 255
    monkeypatch.setattr(recipes, "_glyphs", lambda root: [("x", glyph)])
    peaks = recipes._x_peaks(screen, Rect(-10, -5, 70, 45), None)
    assert peaks == [(20, 10)]  # mapped via clamped (x0=0, y0=0), not (-10, -5)


def test_commander_refreshes_none_screen_and_finish_avoids_size_capture(monkeypatch, tmp_path):
    refreshed = []

    class _Game:
        screen = None
        vision = SimpleNamespace(library=object())
        deploy_outline = []
        deploy_origins = {}

        def clock(self):
            return 0.0

        def refresh(self):
            refreshed.append(1)
            self.screen = np.zeros((20, 20, 3), np.uint8)
            return self.screen

        @property
        def size(self):
            raise AssertionError("finish() must not call game.size when screen is None")

    head = commander.Commander(_Game(), Config(), commander.FARMING, by=None, live=False)
    head.plan = commander.Plan()
    monkeypatch.setattr(head, "_hero_names", lambda: {})
    monkeypatch.setattr(commander, "tell_troops", lambda lib, scr, troops: {})
    monkeypatch.setattr(commander, "split_waves", lambda *a, **k: [])
    field_ = commander.Field(troops=[], singles=[], spells=[], counts={}, found={}, view=lambda: ())
    head.command(field_)
    assert refreshed == [1]

    written = []
    monkeypatch.setattr(commander, "write", lambda cfg, row: written.append(row))
    commander.finish(_Game(), Config(), commander.FARMING, None, None, None)
    assert len(written) == 1 and written[0]["base"]["footprint"] == ""


def test_text_crop_clamps_negative_end_indices_without_wraparound():
    screen = np.zeros((100, 200, 3), np.uint8)
    assert text.crop(screen, Rect(-100, -100, 50, 50)).size == 0
    assert text.crop(screen, Rect(-20, 10, 50, 30)).shape == (30, 30, 3)


def test_super_troops_close_catches_upper_gem_modal_and_reuses_frame(monkeypatch):
    refreshes = [0]
    taps = []
    checked_y = []

    class _Game:
        screen = np.zeros((920, 1177, 3), np.uint8)

        def has(self, name):
            return name == T.GEM

        def refresh(self):
            refreshes[0] += 1
            return self.screen

        def find(self, name):
            return None

        def find_all(self, name):
            return [Match(T.CLOSE, 600, 300, 0.99, 30, 30)]

        def tap_match(self, m):
            taps.append(m.x)

        def wait(self, s):
            pass

    monkeypatch.setattr(super_troops, "asks_for_gems", lambda g, y: checked_y.append(y) or (len(taps) == 0 and y == 500))
    super_troops._close(_Game(), pay_y=500)
    assert checked_y == [500, 500]
    assert taps == [600]
    assert refreshes[0] == 1  # iter 0 reused game.screen; iter 1 refreshed after tap


def test_update_malformed_200_and_cancelled_download_and_installer_backup(tmp_path):
    state = tmp_path / "update.json"
    ans = update.check(current="1.18.0", repo="o/r", state_path=state, now=lambda: 1000.0,
                       get=lambda u, h: (200, {"ETag": '"bad"'}, b"<html>proxy</html>"))
    assert "didn't answer properly" in ans.note
    saved = json.loads(state.read_text(encoding="utf-8")) if state.exists() else {}
    assert "checked" not in saved and "etag" not in saved

    cancel = threading.Event()
    cancel.set()
    with pytest.raises(update.UpdateError, match="Download cancelled"):
        update._download("https://github.com/o/r/releases/download/v1/a.zip", 10, "0" * 64,
                         tmp_path / "a.zip", None, cancel, lambda u, h: (_ for _ in ()).throw(OSError("net")))

    assert 'if (Test-Path $oldTpl) { Remove-Item $oldTpl -Recurse -Force }' in update.INSTALLER


def test_trace_close_and_snapshot_race_never_hangs(tmp_path):
    cfg = Config()
    cfg.trace.mode = "blackbox"
    cfg.trace.annotate_on_close = False
    rec = trace.TraceRecorder(cfg, tmp_path, farm=1)
    t0 = time.monotonic()
    rec.close()
    got = rec.trigger_snapshot("after_close", wait=True)
    assert time.monotonic() - t0 < 1.0
    assert got == (rec.last_dump or rec.session_dir)


def test_donate_name_card_caches_resize_and_give_reuses_opening_cards(monkeypatch):
    resizes = [0]
    real_resize = cv2.resize

    def count_resize(img, dsize, *a, **k):
        resizes[0] += 1
        return real_resize(img, dsize, *a, **k)

    monkeypatch.setattr(cv2, "resize", count_resize)
    card = np.full((80, 60, 3), 120, np.uint8)
    pics = [(f"Unit{i}", np.full((40, 30), 100 + i, np.uint8)) for i in range(10)]
    donate.name_card(card, pics)
    assert resizes[0] == 1

    read_calls = [0]
    c = SimpleNamespace(name="Giant", available=True, housing=5, x=10, y=10, center=(10, 10))
    game = SimpleNamespace(screen="s0", tap=lambda x, y: None, wait=lambda *a, **k: None, refresh=lambda: "s1")
    monkeypatch.setattr(donate, "_title_on", lambda g, s, w=None: 0 if s == "s0" else None)
    monkeypatch.setattr(donate, "_uncovered", lambda g, s, w=None: s)
    monkeypatch.setattr(donate, "read_cards", lambda *a, **k: read_calls.__setitem__(0, read_calls[0] + 1) or [c])
    assert donate._give(game, donate.TROOP_ROWS, ["Giant"], False, None, 1) == 1
    assert read_calls[0] == 1


def test_helpers_shop_switch_account_and_equipment_skip_redundant_refreshes(monkeypatch):
    refreshes = [0]

    class _Base:
        screen = np.zeros((100, 100, 3), np.uint8)
        size = (100, 100)

        def refresh(self):
            refreshes[0] += 1
            return self.screen

        def click(self, *a, **k):
            return False

    shop._leave(_Base())
    switch_account.close_list(_Base())
    assert refreshes[0] == 0

    # helpers.assign_helper skips first finally refresh when window had no assign rows
    h_ref = [0]

    class _HGame(_Base):
        stop_event = SimpleNamespace(is_set=lambda: False)

        def has(self, n):
            return True

        def tap_match(self, m):
            pass

        def wait_for(self, n, t):
            return Match(n, 50, 50, 0.99, 20, 20)

        def find_all(self, n):
            return []

        def refresh(self):
            h_ref[0] += 1
            return self.screen

    monkeypatch.setattr(helpers, "idle_bubble", lambda g, h: Match(T.HELPER_AVAILABLE, 20, 20, 0.99, 20, 20))
    assert helpers.assign_helper(_HGame(), helpers.APPRENTICE, refresh=False) is False
    assert h_ref[0] == 0

    # equipment._upgrade falls back to LIST_TOP when list_close is None
    closed_y = []
    t = [0.0]
    eq_game = SimpleNamespace(
        screen=np.zeros((920, 1177, 3), np.uint8),
        size=(1177, 920),
        clock=lambda: t[0],
        tap=lambda *a: None,
        find=lambda *a, **k: None,
        find_all=lambda *a, **k: [],
        prefetch=lambda looks: None,
        refresh=lambda: np.zeros((920, 1177, 3), np.uint8),
        wait=lambda s: t.__setitem__(0, t[0] + s),
    )
    monkeypatch.setattr(equipment, "close_windows", lambda g, y: closed_y.append(y))
    monkeypatch.setattr(equipment, "green_confirm", lambda *a, **k: None)
    assert equipment._upgrade(eq_game, "Giant Gauntlet", 300, equipment.HOME) == "failed"
    assert closed_y == [equipment.LIST_TOP]
