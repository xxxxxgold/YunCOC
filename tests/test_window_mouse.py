"""BlueStacks without ADB: a tap or swipe never leaves the mouse button held
down, even when it's interrupted (Ctrl+C) halfway."""

import pytest

from farmbot import window
from farmbot.window import MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP, WindowDevice


class FakeUser32:
    def __init__(self):
        self.buttons = []

    def __getattr__(self, name):  # every other call: does nothing
        return lambda *a: 0

    def mouse_event(self, flag, *a):
        self.buttons.append(flag)


@pytest.fixture
def device(monkeypatch):
    user32 = FakeUser32()
    monkeypatch.setattr(window, "_win32", lambda: (user32, None, None))
    d = WindowDevice()
    monkeypatch.setattr(d, "_view", lambda: 1)
    monkeypatch.setattr(d, "_screen_point", lambda x, y: (x, y))
    return d, user32


def test_tap_presses_and_lets_go(device, monkeypatch):
    d, user32 = device
    monkeypatch.setattr(window.time, "sleep", lambda _: None)
    d.tap(10, 20)
    assert user32.buttons == [MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP]


@pytest.mark.parametrize("act", [lambda d: d.tap(10, 20), lambda d: d.swipe(0, 0, 100, 100)],
                         ids=["tap", "swipe"])
def test_interrupted_still_lets_go(device, monkeypatch, act):
    d, user32 = device

    def sleep(_):
        if MOUSEEVENTF_LEFTDOWN in user32.buttons:  # (the button is down: Ctrl+C now)
            raise KeyboardInterrupt
    monkeypatch.setattr(window.time, "sleep", sleep)
    with pytest.raises(KeyboardInterrupt):
        act(d)
    assert user32.buttons == [MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP]


def test_tap_and_swipe_resolve_screen_point_after_front_restores_window(device, monkeypatch):
    d, user32 = device
    monkeypatch.setattr(window.time, "sleep", lambda _: None)
    order = []
    monkeypatch.setattr(d, "_front", lambda: order.append("front"))
    monkeypatch.setattr(d, "_screen_point", lambda x, y: (order.append("point"), (x, y))[1])
    d.tap(10, 20)
    assert order == ["front", "point"]
    order.clear()
    d.swipe(0, 0, 50, 50)
    assert order == ["front", "point", "point"]


def test_type_text_uses_sendinput_unicode(device, monkeypatch):
    d, user32 = device
    monkeypatch.setattr(window.time, "sleep", lambda _: None)
    sent = []

    def send_input(n, events, size):
        sent.extend((events[i].ii.ki.wScan, events[i].ii.ki.dwFlags) for i in range(n))
        return n

    user32.SendInput = send_input
    d.type_text("A中")
    assert sent == [
        (ord("A"), window.KEYEVENTF_UNICODE),
        (ord("A"), window.KEYEVENTF_UNICODE | window.KEYEVENTF_KEYUP),
        (ord("中"), window.KEYEVENTF_UNICODE),
        (ord("中"), window.KEYEVENTF_UNICODE | window.KEYEVENTF_KEYUP),
    ]
