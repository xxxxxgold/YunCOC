"""Upgrades → "Put the helpers to work": an idle Builder's Apprentice or
Lab Assistant is put on the upgrade (or research) under way with the most
time left, kept on it until it's done (the game then puts him back on it
each time he's ready).

With the build list open, each helper has a bubble beside it: his face
and "Available" when idle, the time until he's ready otherwise. The
apprentice's shows on Buildings & Heroes, the Lab Assistant's on Army
Upgrades. Tapping it opens his window, which lists what's under way with
the most time left first, each with an Assign button; the top one's opens
"Speed up ...?", with "Keep assigned until upgrade is complete" (ticked
here) and Confirm. Nothing is paid.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

from farmbot.game import Game, T
from farmbot.geometry import Rect

if TYPE_CHECKING:
    from farmbot.vision import Match

log = logging.getLogger(__name__)

# Timings, in seconds.
WINDOW_TIMEOUT = 4  # for the helper's window, then the assign window, to open
TICK_WAIT = 0.6  # after ticking the keep-assigned box
CONFIRM_WAIT = 1.5  # after Confirm
CLOSE_WAIT = 0.8  # after closing a window


@dataclass(frozen=True)
class Helper:
    name: str
    face: str   # his face in his bubble beside the list
    title: str  # his window's title
    tab: str    # the list's tab his bubble shows on


APPRENTICE = Helper("Builder's Apprentice", T.APPRENTICE_FACE, T.APPRENTICE_TITLE, "buildings")
LAB_ASSISTANT = Helper("Lab Assistant", T.LAB_ASSISTANT_FACE, T.LAB_ASSISTANT_TITLE, "army")

SHARED = (T.HELPER_AVAILABLE, T.HELPER_ASSIGN, T.HELPER_KEEP, T.HELPER_CONFIRM, T.CLOSE)
# His face sits just right of his "Available": this far from the word's centre (screen pixels).
FACE_RIGHT = (40, 110)
FACE_ROW = 20
WINDOW_CLOSE = Rect(880, 90, 297, 130)  # the helper and confirm windows' Xs (not the list's, top right)


def needed(helper: Helper = APPRENTICE) -> tuple[str, ...]:
    """The pictures ``helper`` needs taught."""
    return (helper.face, helper.title) + SHARED


def idle_bubble(game: Game, helper: Helper = APPRENTICE) -> Match | None:
    """The helper's "Available" bubble (a match to tap), if he's idle."""
    words = game.find_all(T.HELPER_AVAILABLE)
    if not words:
        return None
    face_reg: Rect | None = None
    size = getattr(game, "size", None)
    if isinstance(size, tuple) and len(size) == 2 and size[0] > 0 and size[1] > 0:
        sw, sh = size
        x1 = max(0, min(w.x for w in words) + FACE_RIGHT[0] - 80) & ~1
        y1 = max(0, min(w.y for w in words) - FACE_ROW - 80) & ~1
        x2 = min(sw, max(w.x for w in words) + FACE_RIGHT[1] + 80)
        y2 = min(sh, max(w.y for w in words) + FACE_ROW + 80)
        if x2 > x1 and y2 > y1:
            face_reg = Rect(x1, y1, x2 - x1, y2 - y1)
    faces = game.find_all(helper.face, region=face_reg) if face_reg is not None else game.find_all(helper.face)
    for word in words:
        for face in faces:
            if FACE_RIGHT[0] <= face.x - word.x <= FACE_RIGHT[1] and abs(face.y - word.y) <= FACE_ROW:
                return word
    return None


def _window_close_region(game: Game) -> Rect:
    """Region where the centered helper/confirm modal's close X sits (shifts right on 16:9+ displays)."""
    size = getattr(game, "size", None)
    if isinstance(size, tuple) and len(size) == 2 and size[0] > 1177:
        left = max(0, size[0] // 2 + (WINDOW_CLOSE.x - 1177 // 2)) & ~1
        return Rect(left, WINDOW_CLOSE.y, max(WINDOW_CLOSE.w, size[0] - left), WINDOW_CLOSE.h)
    return WINDOW_CLOSE


def assign_helper(game: Game, helper: Helper = APPRENTICE, *, refresh: bool = True) -> bool:
    """With the list's tab for ``helper`` open: an idle helper is put on
    what's under way with the most time left. True if he was. The list is
    left open."""
    from farmbot.device import DeviceError, GameNotInstalled, GaveUp
    from farmbot.game import GameNotInFront, Stopped

    if not all(game.has(n) for n in needed(helper)):
        return False
    if refresh or getattr(game, "screen", None) is None:
        game.refresh()
    bubble = idle_bubble(game, helper)
    if bubble is None:
        return False
    game.tap_match(bubble)
    if game.wait_for(helper.title, WINDOW_TIMEOUT) is None:
        log.info("%s: his window didn't open", helper.name)
        return False
    done = False
    aborted = False
    fresh = True
    try:
        rows = game.find_all(T.HELPER_ASSIGN)
        if not rows:
            log.info("%s: idle, but nothing under way to put him on", helper.name)
            return False
        fresh = False
        game.tap_match(min(rows, key=lambda m: m.y))  # the top row: the most time left
        confirm = game.wait_for(T.HELPER_CONFIRM, WINDOW_TIMEOUT)
        fresh = True
        if confirm is None:
            log.info("%s: the assign window didn't open", helper.name)
            return False
        box = game.find(T.HELPER_KEEP)
        if box is not None:  # (unticked: ticked, so he stays on it each time he's ready)
            fresh = False
            game.tap_match(box)
            game.wait(TICK_WAIT)
        fresh = False
        game.tap_match(confirm)
        game.wait(CONFIRM_WAIT)
        game.refresh()
        fresh = True
        done = game.find(T.HELPER_CONFIRM) is None and idle_bubble(game, helper) is None
        if done:
            log.info("%s: put on what's under way with the most time left", helper.name)
        else:
            log.info("%s: couldn't tell he was put to work", helper.name)
        return done
    except (Stopped, GameNotInFront, DeviceError, GameNotInstalled, GaveUp):
        aborted = True
        raise
    finally:
        stop = getattr(game, "stop_event", None)
        if not aborted and not (stop is not None and stop.is_set()):
            close_reg = _window_close_region(game)
            for i in range(2):  # his window (and the confirm one, if it stayed): not the list
                if i or not fresh or getattr(game, "screen", None) is None:
                    game.refresh()
                if not game.click(T.CLOSE, region=close_reg):
                    break
                game.wait(CLOSE_WAIT)


def idle_apprentice(game: Game) -> Match | None:
    """The apprentice builder's "Available" bubble, if he's idle."""
    return idle_bubble(game, APPRENTICE)


def assign_apprentice(game: Game) -> bool:
    """Puts an idle apprentice builder to work (see
    ``assign_helper``). True if he was."""
    return assign_helper(game, APPRENTICE)
