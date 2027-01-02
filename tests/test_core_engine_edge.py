"""Regression tests for Cycle 54 core engine fixes (bot, game, device, vision)."""

from __future__ import annotations

import struct
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from conftest import FakeClock, FakeDevice, blank_screen
from farmbot import vision as V
from farmbot.bot import Bot
from farmbot.config import Config
from farmbot.device import AdbDevice, DeviceError, FAST_TAPS_PER_SHELL, GaveUp
from farmbot.game import ANY_SIZE_REST, Game, Stopped, T
from farmbot.history import AttackRecord
from farmbot.tasks import search, village
from farmbot.tasks.search import Loot
from farmbot.touch import TouchScreen


def _raw_frame(w: int = 8, h: int = 8) -> bytes:
    header = struct.pack("<III", w, h, 1)
    return header + bytes(w * h * 4)


def _png_bytes(w: int = 8, h: int = 8) -> bytes:
    ok, buf = cv2.imencode(".png", np.zeros((h, w, 3), np.uint8))
    assert ok
    return buf.tobytes()


def test_bot_rounds_propagates_gaveup_and_skips_idle_wait_on_blocked(make_game, monkeypatch):
    game, _ = make_game(lambda d: blank_screen())
    bot = Bot(game, Config())
    rested: list[float] = []
    monkeypatch.setattr(bot, "_rest_after_round", lambda s: rested.append(s))
    monkeypatch.setattr(bot, "cycle", lambda: False)
    monkeypatch.setattr(bot, "_hand_off", lambda _: (_ for _ in ()).throw(GaveUp("emulator dead")))
    failed: list[Exception] = []
    monkeypatch.setattr(bot, "_round_failed", lambda exc: failed.append(exc) or False)
    with pytest.raises(GaveUp):
        bot._rounds(0)
    assert failed == []

    # SearchBlocked continues immediately without falling through to IDLE_WAIT
    calls = {"n": 0}

    def blocked_then_stop():
        calls["n"] += 1
        if calls["n"] == 1:
            raise search.SearchBlocked("countdown")
        raise Stopped

    monkeypatch.setattr(bot, "cycle", blocked_then_stop)
    monkeypatch.setattr(bot, "_wait_out_blocked", lambda exc: None)
    with pytest.raises(Stopped):
        bot._rounds(0)
    assert rested == []


def test_bot_run_settles_pending_attack_on_fatal_exception(make_game, monkeypatch):
    game, _ = make_game(lambda d: blank_screen())
    bot = Bot(game, Config())
    bot._pending = AttackRecord(bot._now(), Loot(1000, 1000, 0), Loot(0, 0, 0), taken=0.5)
    settled: list[object] = []
    monkeypatch.setattr(bot, "_settle_attack", lambda after: settled.append(after))
    monkeypatch.setattr(bot, "_check_display", lambda: None)
    monkeypatch.setattr(bot, "_log_device", lambda: None)
    monkeypatch.setattr(bot, "_play", lambda limit: (_ for _ in ()).throw(GaveUp("fatal")))
    monkeypatch.setattr(bot.notifier, "send", lambda *a, **k: None)
    monkeypatch.setattr(bot.notifier, "alert", lambda *a, **k: None)
    with pytest.raises(GaveUp):
        bot.run()
    assert settled == [None]


def test_game_check_in_front_honors_stop_event_before_taps_and_swipes(make_game, monkeypatch):
    game, device = make_game(lambda d: blank_screen())
    swipes: list[tuple] = []
    monkeypatch.setattr(device, "swipe", lambda *a, **k: swipes.append(a))
    game.stop_event.set()
    with pytest.raises(Stopped):
        game.tap(100, 100)
    with pytest.raises(Stopped):
        game.swipe(100, 100, 200, 100)
    assert device.taps == [] and swipes == []


def test_game_calibrate_window_invalidates_seen_on_reference_height(monkeypatch):
    screen = np.zeros((920, 1280, 3), np.uint8)
    tpl = np.full((24, 24, 3), 200, np.uint8)
    lib = SimpleNamespace(has=lambda n: n == T.FIND_MATCH, get=lambda n: [(T.FIND_MATCH, tpl)])
    vis = V.Vision(lib, default_threshold=0.85)
    vis._rest[T.FIND_MATCH] = 10
    vis._nearly.add(T.FIND_MATCH)
    clock = FakeClock()
    game = Game(FakeDevice(lambda d: screen, lambda x, y: None), vis, sleep=clock.sleep, clock=clock,
                reference_height=920, ui_scale=1.0)
    game.refresh()
    calls = {"n": 0}

    def fake_find_all(scr, name, thresh, reg):
        calls["n"] += 1
        return [] if calls["n"] == 1 else [V.Match(name, 100, 100, 0.95, 24, 24)]

    monkeypatch.setattr(vis, "find_all", fake_find_all)
    monkeypatch.setattr("farmbot.game.passing_scale", lambda *a, **k: (0.94, 0.95))
    found = game.find_all(T.FIND_MATCH)
    assert len(found) == 1
    assert vis.window_scale == 0.94 and not vis._rest and not vis._nearly
    # Cached on active _seen dict (no second rescan on same frame)
    assert len(game.find_all(T.FIND_MATCH)) == 1 and calls["n"] == 2


def test_any_size_throttles_learned_misses_and_ephemeral_skips_made(monkeypatch):
    screen = np.zeros((200, 200, 3), np.uint8)
    tpl = np.full((28, 28, 3), 180, np.uint8)
    lib = SimpleNamespace(has=lambda n: n == T.UPGRADE_MORE, get=lambda n: [(T.UPGRADE_MORE, tpl)])
    vis = V.Vision(lib, default_threshold=0.85)
    clock = FakeClock()
    game = Game(FakeDevice(lambda d: screen.copy(), lambda x, y: None), vis, sleep=clock.sleep, clock=clock,
                reference_height=200, ui_scale=1.0)
    game._any_sizes[T.UPGRADE_MORE] = 0.88
    sweeps: list[int] = []
    monkeypatch.setattr("farmbot.game.passing_scale", lambda *a, **k: sweeps.append(1) or (1.0, 0.0))
    for _ in range(ANY_SIZE_REST + 2):
        game.refresh()
        assert game.find_all(T.UPGRADE_MORE) == []
    # First miss sweeps and arms rest; next ANY_SIZE_REST misses skip sweeping; then 1 re-sweep
    assert len(sweeps) == 2

    # Ephemeral match_template does not insert throwaway resized arrays into V._made
    tmp_tpl = np.full((30, 30, 3), 120, np.uint8)
    V.match_template(screen, tmp_tpl, 0.9, _ephemeral=True)
    assert (id(tmp_tpl), "small") not in V._made


def test_device_transient_raw_empty_and_null_focus_do_not_permanently_downgrade(monkeypatch):
    raw_ok, png_ok = _raw_frame(), _png_bytes()
    seq = iter([raw_ok, b"", png_ok, raw_ok])
    dev = AdbDevice("127.0.0.1:5555", "adb", server_port=0)
    monkeypatch.setattr(dev, "_adb", lambda *a: next(seq))
    assert dev.screenshot().shape == (8, 8, 3)
    assert dev._raw_screencap is True and dev._raw_ok is True
    assert dev.screenshot().shape == (8, 8, 3)  # transient empty -> PNG for one frame
    assert dev._raw_screencap is True  # NOT permanently disabled
    assert dev.screenshot().shape == (8, 8, 3)

    # Transient mCurrentFocus=null does not disable displays check
    shells: list[tuple] = []
    outputs = iter([
        "mCurrentFocus=null",
        "mCurrentFocus=Window{1 u0 com.supercell.clashofclans/a}",
        "mCurrentFocus=Window{1 u0 com.supercell.clashofclans/a}",
    ])
    monkeypatch.setattr(dev, "shell", lambda *a: shells.append(a) or next(outputs))
    assert dev.foreground_package() == "com.supercell.clashofclans"
    assert dev.foreground_package() == "com.supercell.clashofclans"
    assert shells == [("dumpsys", "window", "displays"), ("dumpsys", "window"), ("dumpsys", "window", "displays")]


def test_device_write_taps_chunks_variable_pauses_and_reconnecting_ignores_127(monkeypatch):
    dev = AdbDevice("127.0.0.1:5555", "adb", server_port=0)
    dev._size = (1280, 720)
    dev._dd = True
    cmds: list[str] = []
    monkeypatch.setattr(dev, "push_bytes", lambda data, remote: None)
    monkeypatch.setattr(dev, "shell", lambda *a: cmds.append(" ".join(a)) or "")
    ts = TouchScreen("/dev/input/event1", max_x=1280, max_y=720, slots=True)
    pts = [(100 + i, 200) for i in range(FAST_TAPS_PER_SHELL * 2 + 5)]
    dev._write_taps(pts, ts, [0.08] * len(pts))
    assert len(cmds) == 3
    assert all(len(c) < 3000 for c in cmds)

    # Exit 127 shell "not found" must NOT trigger reconnect or sleep
    connects: list[int] = []
    monkeypatch.setattr(dev, "connect", lambda afresh=False: connects.append(1))
    with pytest.raises(DeviceError, match="cmd: not found"):
        dev._reconnecting(lambda: (_ for _ in ()).throw(DeviceError("adb failed (127): /system/bin/sh: cmd: not found")))
    assert connects == []

    # stop_asked() aborts immediately before sleeping/reconnecting
    dev.stop_asked = lambda: True
    with pytest.raises(DeviceError, match="device offline"):
        dev._reconnecting(lambda: (_ for _ in ()).throw(DeviceError("adb failed (1): adb.exe: device offline")))
    assert connects == []
