"""Zooming out."""

import numpy as np

from farmbot.game import Game

from conftest import REPO_TEMPLATES, FakeClock
from farmbot.vision import TemplateLibrary, Vision


class PinchingDevice:
    """A view that a pinch zooms out until it can't go further: each of the
    first ``steps`` pinches changes the picture, then it stays the same."""

    def __init__(self, steps=1):
        self.steps = steps
        self.pinches = 0

    def screenshot(self):
        level = min(self.pinches, self.steps)
        return np.full((920, 1177, 3), 60 * level, np.uint8)

    def zoom_out(self):
        self.pinches += 1
        return True

    def tap(self, x, y):
        pass

    def swipe(self, *args):
        pass


def make(device):
    clock = FakeClock()
    return Game(device, Vision(TemplateLibrary(REPO_TEMPLATES)), sleep=clock.sleep, clock=clock, reference_height=920)


def test_zooming_out_pinches_until_the_view_stops_changing():
    device = PinchingDevice(steps=1)
    game = make(device)
    game.deselect = lambda always=False: False
    assert game.zoom_out()
    assert device.pinches == 2  # one zoomed, the next changed nothing


def test_the_village_moving_on_its_own_is_not_a_zoom():
    from farmbot.game import VIEW_STILL, view_change
    rng = np.random.default_rng(3)
    still = rng.integers(0, 255, (920, 1177, 3), np.uint8)
    animated = still.copy()
    animated[400:440, 500:700] = 255 - animated[400:440, 500:700]  # water and flags moving: a small part
    assert view_change(still, animated) < VIEW_STILL
    assert view_change(still, np.roll(still, 30, axis=1)) > VIEW_STILL  # the whole picture moved


def test_a_pinch_that_selects_a_building_drops_it_and_zooms_again():
    device = PinchingDevice()
    game = make(device)
    state = {"selected": False}
    dropped = []
    original = device.zoom_out

    def zoom_out():
        original()
        if device.pinches == 1:
            state["selected"] = True  # the pinch landed on a wall: it's selected
        return True

    device.zoom_out = zoom_out

    def deselect(always=False):
        if not state["selected"]:
            return False
        dropped.append(device.pinches)
        state["selected"] = False
        return True

    game.deselect = deselect
    assert game.zoom_out()
    assert dropped == [2] and not state["selected"]
    assert device.pinches > 2  # zoomed again once it was dropped


def test_without_a_pinch_nothing_is_tried():
    class NoPinch:
        def screenshot(self):
            return np.zeros((920, 1177, 3), np.uint8)

    assert not make(NoPinch()).zoom_out()


class MapDevice(PinchingDevice):
    """A textured map (features to match) that moves with each pinch that zooms."""

    MAP = np.random.default_rng(7).integers(0, 255, (920, 1177, 3), np.uint8)

    def screenshot(self):
        return np.roll(self.MAP, 40 * min(self.pinches, self.steps), axis=1)


def test_a_view_still_all_the_way_out_is_not_pinched_again():
    # A pinch on a map zoomed all the way out makes it spring back (a twitch).
    device = MapDevice(steps=1)
    game = make(device)
    game.deselect = lambda always=False: False
    assert game.zoom_out() and device.pinches == 2
    assert game.zoom_out() and device.pinches == 2  # the same view: nothing to do
    device.steps, device.pinches = 3, 0  # the camera moved in (a wall selected, say)
    assert game.zoom_out() and device.pinches == 3  # pinched out again


def _grass(seed):
    """Grass with buildings dotted about: few pixels stand out from it."""
    import cv2

    rng = np.random.default_rng(seed)
    screen = np.full((920, 1177, 3), (60, 150, 60), np.uint8)
    for _ in range(250):
        x, y = int(rng.integers(0, 1150)), int(rng.integers(0, 900))
        cv2.rectangle(screen, (x, y), (x + 12, y + 12), [int(v) for v in rng.integers(0, 255, 3)], -1)
    return screen


def test_another_map_that_changed_little_is_still_pinched():
    # An enemy base after the village: mostly grass too, so few pixels
    # differ, but nothing sits where it did: it's zoomed out to be sure.
    from farmbot.game import VIEW_STILL, view_change

    game = make(MapDevice())
    village, base = _grass(1), _grass(2)
    game._zoomed_view = village
    assert view_change(village, base) < VIEW_STILL
    assert not game._still_zoomed_out(base)
    flags = village.copy()
    flags[400:420, 500:560] = 255 - flags[400:420, 500:560]  # the village's own animations
    assert game._still_zoomed_out(flags)


class MissingDevice(MapDevice):
    """The game misses the first ``missed`` pinches (LDPlayer does, now and then)."""

    def __init__(self, steps=1, missed=1):
        super().__init__(steps)
        self.missed = missed
        self.zooms = 0

    def zoom_out(self):
        self.pinches += 1
        if self.pinches > self.missed:
            self.zooms += 1
        return True

    def screenshot(self):
        return np.roll(self.MAP, 40 * min(self.zooms, self.steps), axis=1)


def test_a_missed_pinch_is_not_taken_for_all_the_way_out():
    # A pinch the game missed changes nothing, like one on a view all the
    # way out: one more pinch tells them apart.
    device = MissingDevice(steps=1, missed=1)
    game = make(device)
    game.deselect = lambda always=False: False
    assert game.zoom_out()
    assert device.zooms >= 1  # a pinch after the missed one zoomed it out


def test_a_forced_zoom_out_pinches_even_a_view_that_looks_zoomed_out():
    # The attack's retry, when the base wasn't found: the view only looked
    # like the last zoom-out's.
    device = MapDevice(steps=1)
    game = make(device)
    game.deselect = lambda always=False: False
    assert game.zoom_out() and device.pinches == 2
    assert game.zoom_out() and device.pinches == 2  # looks the same: not pinched
    assert game.zoom_out(force=True) and device.pinches > 2


def test_a_pinch_that_cant_be_made_is_said_once(caplog):
    class NoTouchscreen(MapDevice):
        def zoom_out(self, times=2):
            return False

    game = make(NoTouchscreen(steps=1))
    with caplog.at_level("WARNING"):
        assert not game.zoom_out() and not game.zoom_out(force=True)
    assert caplog.text.count("Can't zoom out") == 1


def test_a_quick_zoom_out_trusts_a_pinch_that_zoomed():
    # A builder battle's stage, a village back from a battle: the game's
    # default zoom, which the first pinch takes all the way out.
    device = MapDevice(steps=1)
    game = make(device)
    game.deselect = lambda always=False: False
    assert game.zoom_out(quick=True) and device.pinches == 1
    assert game.zoom_out() and device.pinches == 1  # kept as all the way out: not pinched again


def test_a_quick_zoom_out_still_tells_a_missed_pinch():
    device = MissingDevice(steps=1, missed=1)
    game = make(device)
    game.deselect = lambda always=False: False
    assert game.zoom_out(quick=True)
    assert device.zooms >= 1


def test_zoomed_out_view_survives_a_battle_in_between():
    import cv2
    from conftest import fixture

    village = np.ascontiguousarray(cv2.resize(fixture("home_centred_bob.webp"), (1177, 920)))
    h, w = village.shape[:2]
    zoomed_in = cv2.warpAffine(village, cv2.getRotationMatrix2D((w / 2, h * 0.45), 0, 1.25), (w, h))
    enemy = _grass(2)
    game = make(MapDevice())
    game._zoomed_view = village
    game._zoomed_view = enemy  # an enemy battle zoomed out in between
    assert game._still_zoomed_out(village)  # back at our village: still recognized
    assert not game._still_zoomed_out(zoomed_in)  # zoomed-in village: must still pinch
    # LRU promotion: returning to our village keeps it ahead of older enemy stages across 2-stage battles.
    game._zoomed_view = _grass(3)
    game._zoomed_view = _grass(4)
    assert game._still_zoomed_out(village)
    game._zoomed_view = _grass(5)
    game._zoomed_view = _grass(6)
    assert game._still_zoomed_out(village)


def test_a_quick_zoom_out_accepts_a_small_scale_shrink_in_one_pinch():
    import cv2
    from conftest import fixture
    from farmbot.game import VIEW_STILL, view_change

    out = np.ascontiguousarray(cv2.resize(fixture("home_centred_bob.webp"), (1177, 920)))
    h, w = out.shape[:2]
    slightly_in = cv2.warpAffine(out, cv2.getRotationMatrix2D((w / 2, h * 0.45), 0, 1.04), (w, h))
    assert view_change(slightly_in, out) < VIEW_STILL  # small Stage-2-like zoom change

    class SlightZoomDevice(MapDevice):
        def screenshot(self):
            return (slightly_in if self.pinches == 0 else out).copy()

    device = SlightZoomDevice()
    game = make(device)
    game.deselect = lambda always=False: False
    assert game.zoom_out(quick=True) and device.pinches == 1


def test_recentre_waits_for_coast_before_caching_zoomed_view():
    import cv2
    from conftest import fixture
    from farmbot.game import VIEW_STILL, view_change

    settled = np.ascontiguousarray(cv2.resize(fixture("home_centred_bob.webp"), (1177, 920)))
    off = np.roll(settled, 60, axis=1)
    coasting = np.roll(settled, 12, axis=1)
    assert view_change(coasting, settled) >= VIEW_STILL / 2

    class CoastDevice(MapDevice):
        def __init__(self):
            super().__init__(steps=1)
            self.seq = iter([off, coasting, coasting, settled, settled, settled])
            self.last = settled

        def screenshot(self):
            self.last = next(self.seq, self.last)
            return self.last.copy()

    device = CoastDevice()
    game = make(device)
    game.deselect = lambda always=False: False
    assert game.recentre(settled) is not None
    assert game.zoom_out() and device.pinches == 0  # settled view cached: next zoom_out skips pinching


def test_zoom_out_reuses_initial_refresh_before_first_pinch():
    class CountingPinchDevice(PinchingDevice):
        def __init__(self):
            super().__init__(steps=1)
            self.before_first_pinch = 0

        def screenshot(self):
            if self.pinches == 0:
                self.before_first_pinch += 1
            return super().screenshot()

    device = CountingPinchDevice()
    game = make(device)
    game.deselect = lambda always=False: False
    assert game.zoom_out()
    assert device.before_first_pinch == 1  # initial _still_zoomed_out capture reused as first 'before'
