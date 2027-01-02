"""The ``Game`` facade: screenshot → find templates → tap."""

from __future__ import annotations

import logging
import math
import os
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable

import cv2
import numpy as np

from farmbot import human
from farmbot.device import Device
from farmbot.timings import Ledger
from farmbot.geometry import Rect
from farmbot.text import TextStyle
from farmbot.vision import (Match, Vision, _at_size, _half, _resized, _scale_pool, _score, best_scale,
                            match_template, passing_scale)
# (What farmbot/gameparts holds, and what's imported here only for it, stays farmbot.game.<name>)
from farmbot.gameparts.names import T
from farmbot.gameparts.scale import (ANCHORS, COARSE_MARGIN, detect_ui_scale, normalize, normalize_screen,
                                     REFERENCE_HEIGHT, UI_SCALES)
from farmbot.gameparts.views import (_features, _view_features, _view_features_lock, _VIEW_KEPT, CENTRE_NEAR,
                                     off_centre, PAN_LEAST, PAN_SURE, pinch_slid, VIEW_AGREE, VIEW_AREA, view_change,
                                     VIEW_FEATURES, VIEW_GREY, VIEW_NEAR, VIEW_RATIO, view_scale, view_shift,
                                     VIEW_STILL, ZOOMED_IN)

log = logging.getLogger(__name__)

WATCH_EVERY = 0.5  # s: in battle, how often a longer wait looks for a reward popup
CALIBRATE_RETRY = 5.0  # seconds before an anchor that didn't give the UI scale is measured again
ANY_SIZE_REST = 15  # misses before a learned ANY_SIZE template re-runs its 36-scale fallback sweep

# Window buttons that give the windows' size when it isn't the HUD's: MuMu
# draws the game's windows (the battle menu, the army screen) about 0.95x the
# size the HUD buttons work out to, where the other emulators draw them alike.
WINDOW_ANCHORS = [T.FIND_MATCH]
WINDOW_SIZES = (0.9, 0.95, 1.05, 1.1)  # each looked at give or take 0.03

# The buttons under a selected building change size with the layout: with
# the Buildings & Heroes list open they move into two rows, drawn about 1.3x
# (the wall's Upgrade, Upgrade More, Add Wall). When one isn't found at the
# usual sizes these are tried too, and the size that matched is tried first
# from then on.
ANY_SIZE = {T.UPGRADE, T.UPGRADE_MORE, T.ADD_WALL}
ANY_SIZES = (1.3, 1.2, 1.1, 1.4, 0.85)

# Zooming out: pinches at most, and the share of the middle of the screen
# whose grey level changes by more than VIEW_GREY (0-255) below which the
# view has stopped moving. The village's animations (water, flags, troops
# walking) change 2-4% of it; a zoom or a drag, over half.
def _pinch_once(pinch) -> bool:
    """One pinch, from a device that can do just one (else its usual)."""
    try:
        return pinch(times=1)
    except TypeError:
        return pinch()


ZOOM_PASSES = 3
ZOOM_TRIES = 2  # zoom-outs, when one leaves a building selected
SELECTED_TOP = 0.6  # a selected building's buttons show below this share of the screen's height
PAN_BACK_MS = 900  # the drag back: slow, so the map doesn't fling on past where it's let go
ZOOM_SETTLE = 0.5  # after a pinch out, before looking whether the view still moves
PAN_BACK_SETTLE = 0.6  # after each drag that undoes a pinch that slid the map
DESELECT_LIST_OPEN = 4  # seconds for the Build list to open, to drop a selected building
DESELECT_LIST_SETTLE = 0.5  # the Build list open, before closing it
DESELECT_CLOSE_SETTLE = 0.8  # after each Close, before looking for another window to close


# Looks at one screenshot for several pictures run side by side (OpenCV lets
# go of Python's lock while matching): the screen check's dozen or two
# pictures take a fraction of the time one after another would.
FIND_THREADS = max(2, min(8, (os.cpu_count() or 2) // 2))
_find_pool: ThreadPoolExecutor | None = None
_find_pool_lock = threading.Lock()


def find_pool() -> ThreadPoolExecutor:
    """The thread pool picture searches share (made on first use)."""
    global _find_pool
    with _find_pool_lock:
        if _find_pool is None:
            _find_pool = ThreadPoolExecutor(FIND_THREADS, thread_name_prefix="farmbot-find")
        return _find_pool


class Stopped(Exception):
    """Raised inside long waits when the bot is asked to stop."""


class TakenOver(Stopped):
    """You're playing in the emulator yourself (bot.manual_pause): the round
    is dropped where it is. A kind of Stopped, so whatever lets that through
    lets this through; the bot's run loop waits and goes on."""


class GameNotInFront(RuntimeError):
    """Another app is in front of the game (it crashed or closed): taps
    would land in that app instead."""


FRONT_CHECK = 3.0  # seconds between checks that the game is still the app in front, before tapping
PLAY_STORE = "com.android.vending"
# Google Play's "Update available" screen (the game asks for its update) says one of these, in the
# languages Play shows: what makes the bot say so, rather than "crashed or closed"
UPDATE_WORDS = ("update", "actualiz", "atualiz", "mettre à jour", "mise à jour", "aktualisier", "aggiorn",
                "güncelle", "обнов", "оновл", "aktualiz", "bijwerk", "perbarui", "cập nhật", "更新", "업데이트")
RECENTRE_DRAGS = 2
RECENTRE_DRAG_MS = 700  # slow drag so the map doesn't fling 2x past centre on emulators
RECENTRE_SETTLE = 0.3
RECENTRE_COAST_CHECKS = 3  # settle checks after recentre swipes so coasting stops before caching _zoomed_view
ZOOMED_VIEWS_MAX = 4  # recent zoomed-out views kept (home, builder base, 2 battle stages) with LRU promotion
ZOOMED_VIEW_SCALE_MAX = 1.08  # older cached view must also match scale closely (never accept a zoomed-in view)
QUICK_ZOOM_RATIO = 0.99  # quick=True: a >=1% scale shrink proves the pinch landed (e.g. BB Stage 2 opens ~2-4% zoomed)


SCOUT_Y = 0.42  # the look-around drags go through the middle of the map: the base, where nothing deploys
SCOUT_NEAR = 6  # px: the view back this close counts as back
SCOUT_FIXES = 3
SCOUT_LEAST = 40  # px: a shorter drag could read as a tap
SCOUT_SETTLE = 0.4
CURVE_STEP_MS = 40  # a curved swipe moves the finger about this often
CURVE_STEPS_LEAST = 6
CURVE_EXTRA = 0.08  # s a curved swipe takes over a plain one, about (writing it to the touchscreen)


class Game:
    def __init__(
        self,
        device: Device,
        vision: Vision,
        stop_event: threading.Event | None = None,
        sleep: Callable[[float], None] = time.sleep,
        rng: random.Random | None = None,
        clock: Callable[[], float] = time.monotonic,
        reference_height: int = REFERENCE_HEIGHT,
        ui_scale: float = 0.0,
        window_scale: float = 0.0,
        picture_scales: dict[str, float] | None = None,
        recorder: Any = None,
    ):
        self.device = device
        self.vision = vision
        self.recorder = recorder
        self.stop_event = stop_event or threading.Event()
        self._sleep = sleep
        self.rng = rng or random.Random()
        self.clock = clock
        self.reference_height = reference_height
        self.scale = 1.0  # device pixels per reference pixel
        # 0 = not known yet: found from the first button that is on screen.
        self.ui_scale = ui_scale
        self.window_scale = window_scale
        self.picture_scales = dict(picture_scales or {})
        vision.scales.update(self.picture_scales)
        vision.fixed_scales = set(self.picture_scales)
        vision.two_sizes = {T.OKAY}  # the surrender Okay and the Star Bonus window's
        self.raw: np.ndarray | None = None
        self.screen: np.ndarray | None = None
        # When each anchor last failed to give the UI scale. Measuring takes about a second, so while
        # the game loads it's tried again every CALIBRATE_RETRY seconds, not on every screenshot.
        self._calibration_tried: dict[str, float] = {}
        self._any_sizes: dict[str, float] = {}  # ANY_SIZE picture -> the size it last matched at
        self._any_rest: dict[str, int] = {}  # learned ANY_SIZE picture -> misses left before re-sweeping all scales
        self._selected_sizes: dict[str, float] = {}  # the same, under a selected building (no list open)
        self._zoomed_views: list[np.ndarray] = []  # recent screens full zoom-outs ended on
        # Finds on the screenshot in ``_seen_on``: (name, threshold, region) -> matches.
        self._seen_on: np.ndarray | None = None
        self._seen: dict[tuple, list[Match]] = {}
        # The game's package, set by the bot: taps stop if another app comes in front.
        self.package = ""
        self._front_checked = -FRONT_CHECK
        # The human-like habits in use (the bot sets them from cfg.human):
        # see farmbot/human.py. None: everything exact.
        self.habits: set[str] = set()
        # "Slow down over a session": what waits are multiplied by (the bot sets it each round).
        self.tiredness = 1.0
        # "Hold to deploy": units a held finger drops a second, once measured; holds that dropped nothing.
        self.hold_rate: float | None = None
        self.hold_misses = 0
        # The last battle's army wouldn't go down at all (attack.attack): why, for the bot's alert; else None.
        self.deploy_failed: str | None = None
        self.deploy_origins: dict[str, str] = {}  # the last battle's deploy sides: where their points came from
        self.deploy_outline: list = []  # the last battle's whole base edge, every side (see deploy_edges)
        self.last_result = None  # the last battle's stars and damage, off its result screen (see attack.read_result)
        self.connection_drops = 0  # times the game's "Connection lost" or Reload was tapped (see farmbot/tuner.py)
        self.pinch_pans = False  # a zoom-out moved the map instead (see _pinch_panned): the game wants a restart
        # The village all the way out (the bot's, from when the game loaded): a
        # zoom-out that leaves the village well bigger than it didn't work.
        self.zoom_reference: np.ndarray | None = None
        # Reward cards come into the bar in battle: (from x, by px) moves of its cards, in order; see _rescale.
        self.bar_shift: tuple[tuple[int, int], ...] = ()
        self.bar_top: int | None = None
        # In a battle: a look for a reward popup, made every WATCH_EVERY s of a longer wait (see wait).
        self.during_wait: Callable[[], None] | None = None
        # Whether you're playing in the emulator now (set by the bot): nothing is tapped then.
        self.hands_off: Callable[[], bool] | None = None
        self.star_plan: dict = {}  # the last battle fought for stars: its plan and times (see farmbot/starlog.py)
        # This round's parts and what the habits add to them (farmbot/timings.py).
        self.ledger = Ledger(clock)
        # New buildings the upgrades put down (not free walls): the bot reads
        # the village data again, since one may unlock something (a Laboratory).
        self.built_new = 0
        self.bb_free_look = 0.0  # the builder base's free walls: not looked for before this (clock)
        self.free_rest_until = 0.0  # free new buildings: none tried before this (clock), after one had no room
        # Build list rows (resource, price) that wouldn't upgrade (no window,
        # a locked Town Hall), and until when (clock) they're passed over.
        self.unupgradable: dict[tuple, float] = {}  # (resource, price, look) -> until
        self.twin_ids: set[str] = set()  # Supercell IDs (keys) that two accounts' cards read as (tasks/switch_account.py)

    # -- timing ---------------------------------------------------------
    def uses(self, habit: str) -> bool:
        """Whether the person-like ``habit`` (a :class:`human.Habit` key) is on."""
        return habit in self.habits

    def note(self, habit: str, expected: float, added: float = 0.0) -> None:
        """A human-like step: it adds ``expected`` s on average, and added
        ``added`` (0 with its habit off). Kept for the "Like a person" tab."""
        self.ledger.note(habit, expected, added)

    def check_stopped(self) -> None:
        """Raises ``Stopped`` once Stop is pressed, ``TakenOver`` while
        you're playing in the emulator yourself."""
        if self.stop_event.is_set():
            raise Stopped
        if self.hands_off is not None and self.hands_off():
            raise TakenOver

    def wait(self, seconds: float, exact: bool = False) -> None:
        """Wait ``seconds`` (human-like: a little longer, never shorter).
        ``exact``: just ``seconds``: a battle's own pauses (which vary by
        themselves), or a poll that waits for something to show (a longer
        one wouldn't make the round longer, only the look less often)."""
        self.check_stopped()
        if not exact:
            seconds = self.lingered(seconds)
        look = self.during_wait
        if look is not None and seconds > WATCH_EVERY:
            # (a popup in battle taken as it shows, not once the wait is over: a reward's at 30% damage
            # came up during the heroes' ability wait and sat there 10 s)
            # The looks are part of the wait, not on top of it: on a slow device each takes half a second or
            # more, and the heroes' 3 s before the troops came to 7.
            until = self.clock() + seconds
            steps = int(seconds // WATCH_EVERY)
            for _ in range(steps):
                self._pause(WATCH_EVERY)
                look()
                seconds -= WATCH_EVERY
                left = until - self.clock()
                if left < WATCH_EVERY:
                    seconds = min(seconds, max(left, 0.0))
                    break
        self._pause(seconds)

    def lingered(self, seconds: float) -> float:
        """How long a wait of ``seconds`` runs this time (human-like: a little
        longer, never shorter), for one filled with looks instead of slept through."""
        longer = human.linger(self.rng, seconds, self.uses("waits"))
        self.note("waits", human.linger_extra(seconds), longer - seconds)
        slower = human.tired(seconds, self.tiredness)
        self.note("fatigue", human.tired_extra(seconds), slower)
        return longer + slower

    def rest(self, seconds: float) -> None:
        """Wait ``seconds``, also while you're playing in the emulator (only Stop ends it)."""
        if self._sleep is time.sleep:
            self.stop_event.wait(seconds)
        else:
            self._sleep(seconds)
        if self.stop_event.is_set():
            raise Stopped

    def _pause(self, seconds: float) -> None:
        if self._sleep is time.sleep:
            self.stop_event.wait(seconds)  # "Stop now" cuts the wait short
        else:
            self._sleep(seconds)
        self.check_stopped()

    # -- screen ---------------------------------------------------------
    def refresh(self) -> np.ndarray:
        """A new screenshot, scaled to the reference frame; earlier looks are
        forgotten."""
        rec = self.recorder
        began = self.clock() if rec is not None else 0.0
        self.raw = self.device.screenshot()
        self._has = {}
        screen = self._rescale()
        if rec is not None:
            rec.record_frame(
                screen,
                self.raw,
                scale=self.scale,
                ui_scale=self.ui_scale,
                window_scale=self.vision.window_scale,
                bar_shift=self.bar_shift,
                ms=(self.clock() - began) * 1000.0,
            )
        return screen

    def _rescale(self) -> np.ndarray:
        h = self.raw.shape[0]
        ui = self.ui_scale or 1.0
        self.vision.window_scale = self.window_scale or round(1 / ui, 2)
        self.scale = h * ui / self.reference_height if self.reference_height else 1.0
        self.screen = normalize(self.raw, self.reference_height, ui)
        if self.bar_shift and self.bar_top is not None:
            # A reward's card came into the bar and pushed the cards right of it along:
            # the bar is drawn back where the battle found its cards (taps follow: bar_x).
            w = self.screen.shape[1]
            cols = np.arange(w)
            for start, by in self.bar_shift:
                cols = np.where(cols >= start, cols + by, cols)
            shifted = self.screen.copy()
            band = np.zeros_like(shifted[self.bar_top:])
            inside = (cols >= 0) & (cols < w)
            band[:, inside] = self.screen[self.bar_top:, cols[inside]]
            shifted[self.bar_top:] = band
            self.screen = shifted
        return self.screen

    def bar_x(self, x: float, y: float) -> float:
        """``x`` on the bar where it is now (see bar_shift); elsewhere as it is."""
        if self.bar_shift and self.bar_top is not None and y >= self.bar_top:
            for start, by in self.bar_shift:
                if x >= start:
                    x += by
        return x

    def _calibrate(self, name: str) -> bool:
        """Work out the UI scale from ``name`` when it isn't known yet."""
        if self.ui_scale or self.raw is None or not self.has(name):
            return False
        if self.clock() - self._calibration_tried.get(name, -CALIBRATE_RETRY) < CALIBRATE_RETRY:
            return False
        self._calibration_tried[name] = self.clock()
        scale = detect_ui_scale(self.raw, self.vision, [name])
        if scale is None:
            return False
        log.info("Buttons on this screen are %.2fx the pictures' size; scaling screenshots to match", scale)
        self.ui_scale = scale
        # Sizes found before were relative to the old scale.
        self.vision.scales.clear()
        self.vision.scales.update(self.picture_scales)
        self.vision._rest.clear()
        self.vision._nearly.clear()
        self._any_sizes.clear()
        self._any_rest.clear()
        self._selected_sizes.clear()
        self._seen_on = None
        self._rescale()
        return True

    def _calibrate_window(self, screen: np.ndarray, name: str, threshold: float | None,
                          region: Rect | None) -> bool:
        """Work out the windows' size from ``name`` when it isn't on screen at
        the size the HUD gives (and none is set in the config)."""
        if self.window_scale or not self.has(name):
            return False
        key = "window:" + name
        if self.clock() - self._calibration_tried.get(key, -CALIBRATE_RETRY) < CALIBRATE_RETRY:
            return False
        self._calibration_tried[key] = self.clock()
        threshold = self.vision.default_threshold if threshold is None else threshold
        now = self.vision.window_scale
        for tname, image in self.vision.library.get(name):
            size, score = passing_scale(screen, image, list(WINDOW_SIZES), region, threshold)
            if score >= threshold and abs(size - now) >= 0.02:
                log.info("Windows on this screen are %.2fx the pictures' size; looking for their buttons at it", size)
                self.window_scale = size
                self.vision.window_scale = size
                self.vision.scales.clear()  # sizes found before were relative to the old one
                self.vision.scales.update(self.picture_scales)
                self.vision.scales.setdefault(tname, size)
                self.vision._rest.clear()
                self.vision._nearly.clear()
                self._seen_on = None
                return True
        return False

    def recalibrate(self, name: str) -> bool:
        """Measure the UI scale again from ``name``, even though one is known:
        a button that isn't found at the scale worked out earlier (another
        screen, or the emulator's window resized since). True if it changed."""
        if self.raw is None or not self.has(name):
            return False
        scale = detect_ui_scale(self.raw, self.vision, [name])
        old = self.ui_scale or 1.0
        if scale is None or abs(scale - old) < 0.02:
            return False
        log.info("Buttons on this screen are now %.2fx the pictures' size (were %.2fx); scaling to match", scale, old)
        self.ui_scale = scale
        self.vision.scales.clear()
        self.vision.scales.update(self.picture_scales)
        self.vision._rest.clear()
        self.vision._nearly.clear()
        self._any_sizes.clear()
        self._any_rest.clear()
        self._selected_sizes.clear()
        self._zoomed_views.clear()
        self.zoom_reference = None
        self._seen_on = None
        self._rescale()
        return True

    def best_score(self, name: str, region: Rect | None = None) -> float:
        """How closely ``name`` (the best of its pictures) matches anywhere on
        the current screen, 0-1, for the log when it isn't found."""
        screen = self._current()
        best = 0.0
        for tname, image in self.vision.library.get(name):
            for size in {1.0, self.vision.scales.get(tname, 1.0), self.vision.window_scale}:
                best = max(best, _score(screen, _at_size(image, size), region))
        return best

    def scores(self, *names: str) -> str:
        """``"next 0.62, return_home 0.31"``: each picture's best score, for the log."""
        return ", ".join(f"{n.rsplit('/', 1)[-1]} {self.best_score(n):.2f}" for n in names if self.has(n))

    def _current(self) -> np.ndarray:
        return self.screen if self.screen is not None else self.refresh()

    @property
    def size(self) -> tuple[int, int]:
        """The current screenshot's size (width, height), in reference pixels."""
        h, w = self._current().shape[:2]
        return w, h

    def region(self, values: list[int] | Rect) -> Rect:
        """A config rectangle resolved against the current screen size."""
        rect = values if isinstance(values, Rect) else Rect.from_list(values)
        return rect.resolve(*self.size)

    def has(self, name: str) -> bool:
        """Whether the picture ``name`` is in the library (some are optional)."""
        # Asked before nearly every look, and each ask reads the pictures'
        # folder: answered once a screenshot (a picture added since shows on the next).
        known = self.__dict__.setdefault("_has", {})
        if name not in known:
            known[name] = self.vision.library.has(name)
        return known[name]

    def find(self, name: str, threshold: float | None = None, region: Rect | None = None) -> Match | None:
        """The best match of the picture ``name`` on the current screenshot, or
        None."""
        matches = self.find_all(name, threshold, region)
        return matches[0] if matches else None

    def find_all(self, name: str, threshold: float | None = None, region: Rect | None = None) -> list[Match]:
        """Every match of the picture ``name`` on the current screenshot, best
        first (within ``region`` when given). The first look at an anchor
        measures the UI scale."""
        screen = self._current()
        if not self.ui_scale and name in ANCHORS and self._calibrate(name):
            screen = self.screen
        # The same look at the same screenshot (the screen check, then the
        # step that acts on it, say) is answered from the first one.
        if self._seen_on is not screen:
            self._seen_on, self._seen = screen, {}
        key = (name, threshold, region)
        rec = self.recorder
        cached = key in self._seen
        began = self.clock() if rec is not None and not cached else 0.0
        if not cached:
            found = self.vision.find_all(screen, name, threshold, region)
            if not found and name in ANY_SIZE:
                found = self._find_any_size(screen, name, threshold, region, throttle=True)
            if not found and name in WINDOW_ANCHORS and self._calibrate_window(screen, name, threshold, region):
                self._seen_on, self._seen = self.screen, {}
                found = self.vision.find_all(self.screen, name, threshold, region)
            self._seen[key] = found
        result = list(self._seen[key])
        if rec is not None and not cached:
            eff_thresh = self.vision.default_threshold if threshold is None else threshold
            rec.record_vision(
                "find_all",
                name,
                threshold=eff_thresh,
                region=region,
                hits=[{"x": m.x, "y": m.y, "w": m.w, "h": m.h, "score": round(m.score, 4), "template": m.name}
                      for m in result[:10]],
                cached=False,
                ms=(self.clock() - began) * 1000.0,
            )
        return result

    def prefetch(self, looks: list[tuple[str, Rect | None]]) -> None:
        """Look for each ``(name, region)`` on the current screenshot at
        once, ahead of the finds that will ask for them (answered from what
        this found). Pictures whose look can change what the game knows
        (working out the UI or window size, any-size buttons) are left to
        their own find."""
        screen = self._current()
        if not self.ui_scale:
            return
        if self._seen_on is not screen:
            self._seen_on, self._seen = screen, {}
        todo = [(name, region) for name, region in dict.fromkeys(looks)
                if (name, None, region) not in self._seen and name not in ANY_SIZE
                and not (name in WINDOW_ANCHORS and not self.window_scale)
                and self.has(name) and self.vision.library.has(name)]
        if len(todo) < 2:
            return
        if any(region is None for _, region in todo):
            _half(screen)  # build the shared full-screen pyramid once before worker threads fan out
        pool = find_pool()
        futures = [(name, region, pool.submit(self.vision.find_all, screen, name, None, region))
                   for name, region in todo]
        for name, region, future in futures:
            self._seen[(name, None, region)] = future.result()

    def find_any_size(self, name: str, sizes: tuple[float, ...], threshold: float | None = None,
                      region: Rect | None = None) -> list[Match]:
        """``name`` at a size near one of ``sizes`` (each give or take 0.03),
        for a window drawn at a size its picture wasn't taken at. Slow (a
        look per size): only once the window is known to be open. The size
        found is then the picture's usual one, so the next look is quick."""
        rec = self.recorder
        began = self.clock() if rec is not None else 0.0
        found = self._find_any_size(self._current(), name, threshold, region, sizes)
        for m in found[:1]:
            size = self._any_sizes.get(m.name)
            if size:
                self.vision.scales[m.name] = size
            if self._seen_on is self.screen:  # (the miss on this screenshot, remembered, is now a find)
                self._seen[(name, threshold, region)] = list(found)
        if rec is not None:
            eff_thresh = self.vision.default_threshold if threshold is None else threshold
            rec.record_vision(
                "find_any_size",
                name,
                threshold=eff_thresh,
                region=region,
                hits=[{"x": m.x, "y": m.y, "w": m.w, "h": m.h, "score": round(m.score, 4), "template": m.name}
                      for m in found[:10]],
                ms=(self.clock() - began) * 1000.0,
            )
        return found

    def _find_any_size(self, screen: np.ndarray, name: str, threshold: float | None,
                       region: Rect | None, sizes: tuple[float, ...] = ANY_SIZES,
                       throttle: bool = False) -> list[Match]:
        """``name`` at a size near one of ``sizes`` (the one that last
        matched is tried first, on its own: quick)."""
        threshold = self.vision.default_threshold if threshold is None else threshold
        for tname, image in self.vision.library.get(name):
            last = self._any_sizes.get(tname)
            if last:
                found = match_template(screen, _at_size(image, last), threshold, region, tname)
                if found:
                    self._any_rest.pop(tname, None)
                    return found
                if throttle:
                    left = self._any_rest.get(tname, 0)
                    if left > 0:
                        self._any_rest[tname] = left - 1
                        continue
            skip = (image, _at_size(image, last)) if last else (image,)
            # (Only a size that passes is of use. Each looked for at full size, eight at once, took 400 MB.)
            size, score = passing_scale(screen, image, list(sizes), region, threshold, skip=skip)
            if score >= threshold:
                log.debug("%s found at %.2fx its picture's size", tname, size)
                self._any_sizes[tname] = size
                self._any_rest.pop(tname, None)
                return match_template(screen, _at_size(image, size), threshold, region, tname)
            if throttle and last:
                self._any_rest[tname] = ANY_SIZE_REST
        return []

    def likeness(self, name: str) -> float:
        """How close ``name``'s best picture comes to matching the screen
        (0..1): for logs, when a button that should be there isn't found."""
        if not self.has(name):
            return 0.0
        screen = self._current()
        return max((max(self.vision.likeness(screen, image),
                        best_scale(screen, image, list(ANY_SIZES))[1] if name in ANY_SIZE else 0.0)
                    for _, image in self.vision.library.get(name)), default=0.0)

    def read_number(self, region: Rect, font: str, style: TextStyle = TextStyle()) -> int | None:
        """The number in ``region`` of the current screenshot, read in ``font``,
        or None."""
        rec = self.recorder
        began = self.clock() if rec is not None else 0.0
        val = self.vision.read_number(self._current(), region, font, style)
        if rec is not None:
            rec.record_vision("read_number", font, region=region, value=val, ms=(self.clock() - began) * 1000.0)
        return val

    # -- input ----------------------------------------------------------
    def check_in_front(self) -> None:
        """Raise ``GameNotInFront`` if another app has come in front of the
        game (a crash drops to the emulator's home screen, whose icons and
        ads the next taps would open). Looked at every FRONT_CHECK seconds.
        First, ``Stopped`` / ``TakenOver`` if stopped or you're playing in the emulator."""
        self.check_stopped()
        if not self.package or self.clock() - self._front_checked < FRONT_CHECK:
            return
        front = self.device.foreground_package()
        if front and front != self.package:
            self._front_checked = -FRONT_CHECK  # look again before the next tap
            if front == PLAY_STORE and self._play_asks_update():
                raise GameNotInFront("Google Play is asking to update Clash of Clans: update it in Google Play on "
                                     "this emulator (the bot never does); not tapping")
            raise GameNotInFront(f"{front} is in front instead of the game (it crashed or closed); not tapping")
        self._front_checked = self.clock()

    def _play_asks_update(self) -> bool:
        """Whether Google Play, in front of the game, shows its "Update
        available" screen (read by its words; False if they can't be read)."""
        from farmbot import wordbuttons

        try:
            lines = wordbuttons.read(self.device.screenshot())
        except Exception as exc:  # noqa: BLE001 - (no OCR here): said as an app in front
            log.debug("Google Play's screen can't be read: %s", exc)
            return False
        text = " ".join(str(t).lower() for _, t in lines)
        return any(word in text for word in UPDATE_WORDS)

    def tap(self, x: int, y: int, jitter: int = 0) -> None:
        """Tap (x, y); ``jitter``: up to that many pixels off it, mostly
        less (a finger lands near where it aims, not on a uniform square)."""
        self.check_in_front()
        rec = self.recorder
        began = self.clock() if rec is not None else 0.0
        ref_x, ref_y = int(round(x)), int(round(y))
        spread = self.uses("tap_spread")
        if not jitter and spread:
            jitter = human.TAP_JITTER  # a finger never lands on the same pixel twice
        x = self.bar_x(x, y)
        if jitter:
            dx, dy = self._offset(jitter, spread)
            x, y = x + dx, y + dy
        x, y = round(x * self.scale), round(y * self.scale)
        press = getattr(self.device, "press", None)
        hold_ms = 0
        if self.uses("tap_hold") and press is not None:
            hold_ms = human.hold_ms(self.rng)
            press(x, y, hold_ms)
            self.note("tap_hold", human.hold_extra(), hold_ms / 1000)
        else:
            self.device.tap(x, y)
            self.note("tap_hold", human.hold_extra())
        if rec is not None:
            meta: dict[str, Any] = {}
            if jitter:
                meta["jitter"] = int(jitter)
            if hold_ms:
                meta["hold_ms"] = int(hold_ms)
            rec.record_action("tap", ref=[ref_x, ref_y], dev=[int(x), int(y)],
                              ms=(self.clock() - began) * 1000.0, meta=meta or None)

    def hold(self, x: int, y: int, ms: int) -> bool:
        """A finger held on (x, y) for ``ms`` (in a battle, the selected
        troop streams out under it). False on a device that can't hold."""
        press = getattr(self.device, "press", None)
        if press is None:
            return False
        self.check_stopped()
        self.check_in_front()
        rec = self.recorder
        began = self.clock() if rec is not None else 0.0
        dx, dy = self._offset(3, self.uses("tap_spread"))
        dev_x, dev_y = round((x + dx) * self.scale), round((y + dy) * self.scale)
        press(dev_x, dev_y, int(ms))
        if rec is not None:
            rec.record_action("hold", ref=[int(x), int(y)], dev=[int(dev_x), int(dev_y)],
                              ms=(self.clock() - began) * 1000.0, meta={"duration_ms": int(ms)})
        self.screen = None
        return True

    def slide(self, points: list[tuple[int, int]], ms: int) -> bool:
        """A finger held down and slid through ``points`` over ``ms`` (in a
        battle, the selected troop streams out along its path). False on
        a device that can't (no touchscreen to write to): nothing was done."""
        drag = getattr(self.device, "drag", None)
        if drag is None or len(points) < 2:
            return False
        self.check_stopped()
        self.check_in_front()
        rec = self.recorder
        began = self.clock() if rec is not None else 0.0
        dx, dy = self._offset(3, self.uses("tap_spread"))
        path = human.slide_path([(x + dx, y + dy) for x, y in points], int(ms))
        dev_pts = [(round(x * self.scale), round(y * self.scale)) for x, y in path]
        if not drag(dev_pts, int(ms)):
            return False
        if rec is not None:
            rec.record_action("slide", ref=[[int(px), int(py)] for px, py in points],
                              dev=[[int(px), int(py)] for px, py in dev_pts],
                              ms=(self.clock() - began) * 1000.0, meta={"duration_ms": int(ms)})
        self.screen = None
        return True

    def _offset(self, jitter: int, spread: bool) -> tuple[int, int]:
        """Where a tap lands around its point: mostly near it (human-like),
        or anywhere in the square ``jitter`` px around it."""
        if spread:
            return human.offset(self.rng, jitter)
        return self.rng.randint(-jitter, jitter), self.rng.randint(-jitter, jitter)

    def tap_many(self, points: list[tuple[int, int]], jitter: int = 0, pause: float | list[float] = 0.0) -> None:
        """Tap each point in quick succession: one burst on devices that
        support it, single taps ``pause`` seconds apart otherwise (a list:
        the pause after each tap)."""
        self.check_stopped()
        self.check_in_front()
        rec = self.recorder
        began = self.clock() if rec is not None else 0.0
        scaled = []
        spread = self.uses("tap_spread")
        for x, y in points:
            x = self.bar_x(x, y)
            if jitter:
                dx, dy = self._offset(jitter, spread)
                x, y = x + dx, y + dy
            scaled.append((round(x * self.scale), round(y * self.scale)))
        burst = getattr(self.device, "tap_many", None)
        if burst is not None:
            burst(scaled, pause)
        else:
            gaps = pause if isinstance(pause, list) else [pause] * len(scaled)
            for point, gap in zip(scaled, gaps + [0.0] * (len(scaled) - len(gaps))):
                self.device.tap(*point)
                if gap:
                    self.wait(gap, exact=True)
        if rec is not None:
            rec.record_action("tap_many",
                              ref=[[int(px), int(py)] for px, py in points],
                              dev=[[int(px), int(py)] for px, py in scaled],
                              ms=(self.clock() - began) * 1000.0,
                              meta={"count": len(scaled), "jitter": int(jitter)})

    def stop_fast_taps(self) -> bool:
        """Switch the device from its fast tap bursts to plain taps. True if
        that changed anything (so a refused deploy is worth trying again)."""
        stop = getattr(self.device, "stop_fast_taps", None)
        return bool(stop and stop())

    def zoom_out(self, force: bool = False, quick: bool = False) -> bool:
        """Pinch the view all the way out, on devices that can. The game
        keeps its zoom between battles, and a zoomed-in view hides the
        map's edges where troops go. A pinch close in on a wall just
        upgraded can select it (and a pinch finger on a selected building
        moves it, so whoever left one selected drops it first): one that
        did is dropped, and the view pinched again. ``force``: pinch even
        if the view looks like the one the last zoom-out ended on (it
        turned out not to be zoomed out after all). ``quick``: a view the
        game opens at its own default zoom (a builder battle's stage): the
        first pinch (it goes twice) takes it all the way out, so once it
        plainly zoomed, no third pinch checks that the view stopped moving
        (one the game missed is still told apart, and pinched again): a
        village back from a battle, or a builder battle's stage."""
        rec = self.recorder
        began = self.clock() if rec is not None else 0.0
        ok = self._zoom_out_inner(force=force, quick=quick)
        if rec is not None:
            rec.record_action("zoom_out", ms=(self.clock() - began) * 1000.0,
                              meta={"force": force, "quick": quick, "ok": ok, "pinch_pans": self.pinch_pans})
        return ok

    def _zoom_out_inner(self, force: bool = False, quick: bool = False) -> bool:
        pinch = getattr(self.device, "zoom_out", None)
        if pinch is None:
            return False
        self.check_in_front()
        can = pinch

        def pinch(**kw) -> bool:
            done = can(**kw)
            if not done and not getattr(self, "_no_pinch_said", False):
                self._no_pinch_said = True
                log.warning("Can't zoom out: no touchscreen to pinch on was found on this emulator. A view "
                            "left zoomed in stays so, and troops dropped on it may be refused")
            return done

        current = None
        if not force:
            current = self.refresh()
            if self._still_zoomed_out(current):
                # The view the last zoom-out ended on, unmoved: still all the
                # way out. Another pinch would only make the map spring back.
                log.debug("Still zoomed out: no pinch")
                return True
        if force:
            self._zoomed_view = None
        for attempt in range(ZOOM_TRIES):
            # Pinch again while the view keeps changing: a pinch the game misses
            # (it happens on LDPlayer) must not leave a battle zoomed in.
            before = current if (attempt == 0 and current is not None) else self.refresh()
            still = False
            for i in range(ZOOM_PASSES):
                log.debug("Pinching out")
                # The first goes twice; after it one pinch is enough to see
                # whether the view still moves (a second costs ~1 s a battle).
                if not (pinch() if i == 0 else _pinch_once(pinch)):
                    return False
                self.wait(ZOOM_SETTLE)
                after = self.refresh()
                moved = pinch_slid(before, after)
                if moved is not None:
                    self._pinch_panned(moved)
                    return True
                # The first pinch changing nothing isn't enough: a pinch the
                # game missed (LDPlayer misses some) looks just the same as
                # one on a view already all the way out. A second one tells.
                change = view_change(before, after)
                if change < VIEW_STILL and i:
                    still = True
                    break
                if quick and i == 0 and (
                    change >= VIEW_STILL
                    or ((zoom_ratio := view_scale(before, after)) is not None and zoom_ratio <= QUICK_ZOOM_RATIO)
                ):
                    log.debug("Zoomed out (the game's default zoom: one pinch is enough)")
                    still = True  # all the way out: kept as the view the zoom-out ended on
                    break
                before = after
            if still and i and self._pinch_ignored(after):
                return True
            deselected = (self.deselect(refresh=False)
                          if getattr(self.deselect, "__func__", None) is Game.deselect else self.deselect())
            if not deselected:
                if still:
                    self._zoomed_view = after
                return True
            log.info("Zooming out selected a building: dropped it, zooming again")
        return True

    def _pinch_panned(self, moved: tuple[int, int]) -> None:
        """The pinch moved the map over instead of zooming it: the emulator
        let only one of its two fingers through. Drag the map back where it
        was (else troops go down beside a base that's half off the screen),
        and say so: pinching again would only move it further. The bot
        restarts the game, which brings the pinch back."""
        dx, dy = moved
        log.warning("Zooming out moved the view %+d,%+d px instead of zooming (the emulator's two-finger pinch "
                    "isn't getting through; on LDPlayer its ctrl+scroll zoom stops too): dragging it back", dx, dy)
        panned = self.screen
        if panned is None:
            panned = self.refresh()
        h, w = panned.shape[:2]
        x, y = w // 2, round(h * 0.45)
        # Back by as much, in two drags if it's far (one drag stops at the screen's edge).
        for part in (0.5, 0.5) if abs(dx) > w // 3 or abs(dy) > h // 3 else (1.0,):
            self.swipe(x, y, x - round(dx * part), y - round(dy * part), duration_ms=PAN_BACK_MS)
            self.wait(PAN_BACK_SETTLE)
        self.pinch_pans = True
        self._zoomed_view = None
        if self.recorder is not None:
            self.recorder.record_error("pinch_panned", f"Zooming out moved view by {dx:+d},{dy:+d} px",
                                       screen=panned)
        self.refresh()

    def _pinch_ignored(self, screen: np.ndarray) -> bool:
        """The pinches changed nothing, yet the village is still well bigger
        than all the way out (``zoom_reference``): the game took none of the
        pinch (it thinks a finger is still down; its taps go unanswered too).
        A view that doesn't change looks just like one already all the way
        out, and was kept as such: the village stayed zoomed in from then
        on. Said, and left to the bot's mend (as a pinch that slid)."""
        if self.zoom_reference is None:
            return False
        scale = view_scale(self.zoom_reference, screen)
        if scale is None or scale < ZOOMED_IN:
            return False
        log.warning("Zooming out didn't zoom: the village is still %.2fx its zoomed-out size (the game isn't "
                    "taking the two-finger pinch)", scale)
        self.pinch_pans = True
        self._zoomed_view = None
        if self.recorder is not None:
            self.recorder.record_error("pinch_ignored", f"Village still {scale:.2f}x zoomed-out size",
                                       screen=screen)
        return True

    @property
    def _zoomed_view(self) -> np.ndarray | None:
        return self._zoomed_views[-1] if self._zoomed_views else None

    @_zoomed_view.setter
    def _zoomed_view(self, view: np.ndarray | None) -> None:
        if view is None:
            self._zoomed_views.clear()
        else:
            self._zoomed_views.append(view)
            if len(self._zoomed_views) > ZOOMED_VIEWS_MAX:
                del self._zoomed_views[:-ZOOMED_VIEWS_MAX]

    def _still_zoomed_out(self, screen: np.ndarray) -> bool:
        """``screen`` shows a view a recent full zoom-out ended on:
        hardly anything changed, and the map's features sit where they did
        (another base, mostly grass too, can change as little). Keeping a
        few recent views avoids re-pinching our own village when returning
        from an enemy battle whose zoom-out ran in between."""
        for idx, view in enumerate(reversed(self._zoomed_views)):
            if view_change(view, screen) >= VIEW_STILL:
                continue
            shift = view_shift(view, screen)
            if shift is None or abs(shift[0]) > VIEW_NEAR or abs(shift[1]) > VIEW_NEAR:
                continue
            if idx > 0:
                scale = view_scale(view, screen)
                if scale is None or scale > ZOOMED_VIEW_SCALE_MAX:
                    continue
                # Promote hit to MRU so our own village isn't evicted by subsequent enemy battle stages.
                pos = len(self._zoomed_views) - 1 - idx
                self._zoomed_views.append(self._zoomed_views.pop(pos))
            return True
        return False

    def selected(self, refresh: bool = True) -> bool:
        """A building is selected in a village (its Upgrade button shows
        under it). The button's size is looked for once (about a second),
        then only that size is (quick)."""
        buttons = [n for n in (T.UPGRADE, T.BB_UPGRADE) if self.has(n)]
        if not buttons or not self.has(T.BUILD):
            return False
        if refresh or self.screen is None:
            self.refresh()
        if self.find(T.BUILD) is None:
            return False
        w, h = self.size
        below = Rect(0, round(h * SELECTED_TOP), w, h - round(h * SELECTED_TOP))  # where the buttons show
        for name in buttons:
            if self.vision.find_all(self.screen, name, None, below):
                return True
            if name not in ANY_SIZE:
                continue
            for tname, image in self.vision.library.get(name):
                size = self._selected_sizes.get(tname)
                if size is None:
                    size, score = passing_scale(self.screen, image, list(ANY_SIZES), below,
                                                self.vision.default_threshold)
                    if score < self.vision.default_threshold:
                        continue
                    self._selected_sizes[tname] = size
                if match_template(self.screen, _at_size(image, size), self.vision.default_threshold, below, tname):
                    return True
        return False

    def deselect(self, always: bool = False, refresh: bool = True) -> bool:
        """Leave nothing selected: a building stays selected once the windows
        over it are closed. Opening the Build list and closing it again drops
        it (Back would ask to quit the game). ``always``: even when no
        Upgrade button shows (a building being upgraded has none). True if
        the list was opened for it."""
        if not (always or self.selected(refresh=refresh)):
            return False
        if (always and refresh) or self.screen is None:
            self.refresh()
        if self.click(T.BUILD) and self.wait_for(T.CLOSE, timeout=DESELECT_LIST_OPEN):
            self.wait(DESELECT_LIST_SETTLE)
            for _ in range(2):
                self.refresh()
                if not self.click(T.CLOSE):
                    break
                self.wait(DESELECT_CLOSE_SETTLE)
        return True

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int = 500) -> None:
        """A swipe from (x1, y1) to (x2, y2), in reference pixels, over
        ``duration_ms``: varied and curved when those habits are on."""
        self.check_in_front()
        rec = self.recorder
        began_all = self.clock() if rec is not None else 0.0
        ref_pts = [[int(round(x1)), int(round(y1))], [int(round(x2)), int(round(y2))]]
        plain = duration_ms
        x1, y1, x2, y2, duration_ms = human.swipe(self.rng, x1, y1, x2, y2, duration_ms, self.uses("swipes"))
        self.note("swipes", human.swipe_extra(plain), (duration_ms - plain) / 1000)
        s = self.scale
        start, end = (round(x1 * s), round(y1 * s)), (round(x2 * s), round(y2 * s))
        drag = getattr(self.device, "drag", None)
        if self.uses("curved_swipes") and drag is not None:
            steps = max(CURVE_STEPS_LEAST, round(duration_ms / CURVE_STEP_MS))
            began = self.clock()
            if drag(human.curve(self.rng, *start, *end, steps), duration_ms):
                taken = self.clock() - began
                self.note("curved_swipes", CURVE_EXTRA, max(taken - duration_ms / 1000, 0.0))
                if rec is not None:
                    rec.record_action("swipe", ref=ref_pts, dev=[list(start), list(end)],
                                      ms=(self.clock() - began_all) * 1000.0,
                                      meta={"duration_ms": int(duration_ms), "curved": True})
                self.screen = None
                return
        self.note("curved_swipes", CURVE_EXTRA)
        self.device.swipe(*start, *end, duration_ms)
        if rec is not None:
            rec.record_action("swipe", ref=ref_pts, dev=[list(start), list(end)],
                              ms=(self.clock() - began_all) * 1000.0,
                              meta={"duration_ms": int(duration_ms), "curved": False})
        self.screen = None

    def look_around(self) -> None:
        """"Look around before deploying": drag the view a little, look,
        and drag it back, checking it came back (and putting it right if
        not). The drags start on the base, where nothing can be deployed,
        and none is short enough to count as a tap."""
        self.note("scout_look", human.scout_extra())
        if not self.uses("scout_look"):
            return
        began = self.clock()
        before = self.refresh().copy()
        h, w = before.shape[:2]
        cx, cy = w // 2, round(h * SCOUT_Y)
        dx, dy = human.scout_drag(self.rng)
        self._drag_view(cx, cy, dx, dy)
        self.wait(human.pause(self.rng, human.SCOUT_LOOK, spread=0.3, shortest=0.5), exact=True)
        self._drag_view(cx, cy, -dx, -dy)
        for _ in range(SCOUT_FIXES):
            shift = view_shift(before, self.refresh())
            log.debug("Look around: the view is %s from where it was", shift)
            if shift is None or max(map(abs, shift)) <= SCOUT_NEAR:
                break
            self._drag_view(cx, cy, -shift[0], -shift[1])
        self.note("scout_look", 0.0, self.clock() - began)

    def recentre(self, reference: np.ndarray) -> tuple[int, int] | None:
        """Drag the map back to where it is on ``reference`` (the village as
        the game centred it), if it has moved more than CENTRE_NEAR px. The
        drags go through the middle of the screen. Returns how far it had
        moved, or None if it hadn't (or the two views couldn't be matched)."""
        first = None
        cx = cy = 0
        for _ in range(RECENTRE_DRAGS):  # one drag; a second only if the first fell short
            curr = self.refresh()
            if not cx:
                h, w = curr.shape[:2]
                cx, cy = w // 2, round(h * SCOUT_Y)
            shift = off_centre(reference, curr)
            if shift is None:
                break
            if first is None:
                first = shift
                log.info("The village view is %+d,%+d px off where the game put it: dragging it back", *shift)
            dx, dy = -shift[0], -shift[1]
            self.swipe(cx - dx // 2, cy - dy // 2, cx + dx - dx // 2, cy + dy - dy // 2, RECENTRE_DRAG_MS)
            self.wait(RECENTRE_SETTLE, exact=True)
        if first is not None:
            # Still all the way out, only moved: wait for swipe inertia to settle so the kept
            # reference frame isn't caught mid-coast (which would make the next zoom-out pinch again).
            prev = self.screen if self.screen is not None else self.refresh()
            for _ in range(RECENTRE_COAST_CHECKS):
                self.wait(RECENTRE_SETTLE, exact=True)
                curr = self.refresh()
                if view_change(prev, curr) < VIEW_STILL / 2:
                    prev = curr
                    break
                prev = curr
            self._zoomed_view = prev.copy()
        return first

    def _drag_view(self, cx: int, cy: int, dx: int, dy: int) -> None:
        """Move the map by (dx, dy) with a drag through (cx, cy): two, when
        one would be short enough to read as a tap."""
        moves = [(dx, dy)] if math.hypot(dx, dy) >= SCOUT_LEAST else [(dx + SCOUT_LEAST, dy), (-SCOUT_LEAST, 0)]
        for mx, my in moves:
            self.swipe(cx - mx // 2, cy - my // 2, cx + mx - mx // 2, cy + my - my // 2, human.SCOUT_DRAG_MS)
            self.wait(SCOUT_SETTLE, exact=True)
        self.screen = None

    def tap_match(self, match: Match) -> None:
        """A tap near the middle of a matched picture."""
        # Tap somewhere inside the middle of the matched button.
        self.tap(match.x, match.y, jitter=max(0, min(match.w, match.h) // 5))

    def tap_once(self, x: int, y: int) -> None:
        """Send a verified payment input without a transport retry."""
        self.check_stopped()
        self.check_in_front()
        rec = self.recorder
        began = self.clock() if rec is not None else 0.0
        dev_x, dev_y = round(x * self.scale), round(y * self.scale)
        self.device.tap_once(dev_x, dev_y)
        if rec is not None:
            rec.record_action("tap_once", ref=[int(x), int(y)], dev=[int(dev_x), int(dev_y)],
                              ms=(self.clock() - began) * 1000.0)

    def click(self, name: str, threshold: float | None = None, region: Rect | None = None, leftmost: bool = False) -> bool:
        """Taps the picture ``name`` if it shows (the leftmost of several with
        ``leftmost``). True if it was tapped."""
        matches = self.find_all(name, threshold, region)
        if not matches:
            return False
        match = min(matches, key=lambda m: m.x) if leftmost else matches[0]
        log.debug("tap %s at %s (%.2f)", name, match.point, match.score)
        if self.recorder is not None:
            with self.recorder.action_context(template=name, score=round(match.score, 4),
                                              match_box=[match.x, match.y, match.w, match.h]):
                self.tap_match(match)
        else:
            self.tap_match(match)
        if name in (T.TRY_AGAIN, T.RELOAD):
            self.connection_drops += 1
        self.screen = None
        return True

    def wait_for(self, name: str, timeout: float, interval: float = 0.5, threshold: float | None = None,
                 region: Rect | None = None) -> Match | None:
        """Looks for the picture ``name`` every ``interval`` seconds for up to
        ``timeout``: its match, or None."""
        deadline = self.clock() + timeout
        while True:
            self.refresh()
            match = self.find(name, threshold, region)
            if match or self.clock() >= deadline:
                return match
            self.wait(interval, exact=True)  # a poll: see wait()

    def click_when_visible(self, name: str, timeout: float, threshold: float | None = None, leftmost: bool = False,
                           region: Rect | None = None) -> bool:
        """Waits up to ``timeout`` for the picture ``name``, then taps it. True
        if it was tapped."""
        if not self.wait_for(name, timeout, threshold=threshold, region=region):
            return False
        return self.click(name, threshold, region=region, leftmost=leftmost)
