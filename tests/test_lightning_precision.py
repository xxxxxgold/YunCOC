"""Precision & rubble-rejection regression tests for airzap and cast_one/cast_burst."""

from __future__ import annotations

from unittest.mock import patch

import cv2
import numpy as np

from farmbot import armybar
from farmbot.armybar import Card
from farmbot.attackparts import zapspot
from farmbot.config import Config
from farmbot.game import Game, T
from farmbot.tasks import airzap, attack, darkrun
from farmbot.vision import TemplateLibrary, Vision

CARD = Card(800, 890, 765, 870, "spell", 100.0)


class _FakeDevice:
    def __init__(self, screens):
        self._screens = screens
        self.taps = []

    def screenshot(self):
        return self._screens(self)

    def tap(self, x, y):
        self.taps.append((x, y))

    def swipe(self, *a, **kw):
        pass

    def type_text(self, text):
        pass

    def start_app(self, pkg):
        pass

    def stop_app(self, pkg):
        pass

    def foreground_package(self):
        return "com.supercell.clashofclans"


def blank_screen() -> np.ndarray:
    return np.zeros((920, 1177, 3), np.uint8)


def _scene_with_ad(picture: np.ndarray, at: tuple[int, int]) -> np.ndarray:
    rng = np.random.default_rng(7)
    screen = rng.integers(30, 120, (920, 1177, 3), np.uint8)
    ph, pw = picture.shape[:2]
    top, left = at[1] - ph // 2, at[0] - pw // 2
    screen[top:top + ph, left:left + pw] = picture
    return screen


def _rubble_with_weak_false_hit(picture: np.ndarray, at: tuple[int, int]) -> np.ndarray:
    """Destroyed scorched rubble that still leaks a ~0.50 template score (would fool legacy 0.45 check)."""
    rng = np.random.default_rng(99)
    screen = rng.integers(15, 70, (920, 1177, 3), np.uint8)
    ph, pw = picture.shape[:2]
    top, left = at[1] - ph // 2, at[0] - pw // 2
    # Blend only faint noise + 38% ghost on edges so template score hovers ~0.48-0.55 while core is collapsed
    rubble = rng.integers(10, 55, picture.shape, np.uint8)
    ghost = cv2.addWeighted(rubble, 0.72, picture, 0.28, 0)
    # Center crater scorched black (building destroyed)
    ghost[ph // 4:ph * 3 // 4, pw // 4:pw * 3 // 4] = rng.integers(10, 35, (ph // 2, pw // 2, 3), np.uint8)
    screen[top:top + ph, left:left + pw] = ghost
    return screen


def test_airzap_stops_at_3_bolts_when_rubble_leaks_weak_template_score() -> None:
    lib = TemplateLibrary("templates")
    pic = lib.get(T.AIR_DEFENSE)[0][1]
    at = (600, 350)
    alive_screen = _scene_with_ad(pic, at)
    rubble_screen = _rubble_with_weak_false_hit(pic, at)

    # Confirm our rubble scene really tests the hard case (or cleanly collapses core similarity)
    casts: list[tuple[int, int]] = []
    state = {"screen": alive_screen}

    def on_cast(game, card, spot, cfg):
        casts.append(spot)
        if len(casts) >= 3:
            state["screen"] = rubble_screen

    device = _FakeDevice(lambda d: state["screen"].copy())
    game = Game(device, Vision(lib))
    with patch.object(darkrun, "_lightning_card", return_value=CARD), \
         patch.object(darkrun, "aimable", return_value=True), \
         patch.object(armybar, "is_spent", return_value=False), \
         patch.object(attack, "read_count", return_value=8), \
         patch.object(attack, "cast_one", side_effect=on_cast), \
         patch.object(attack, "_wait", lambda *a: None):
        struck = airzap.zap(game, Config(), [at], [(700, 400)], use_all=True)

    # Must stop immediately at 3 bolts (zero wasted 4th/5th bolts on rubble!)
    assert len(casts) == 3, f"Wasted bolts on rubble: {len(casts)}"
    assert struck.gone == [at]
    # And aim_point must have shifted downward to the Air Defense ground base
    expected_drop = zapspot.stands_at("air_defense", at, alive_screen.shape[1])
    assert all(pt == expected_drop for pt in casts), (casts, expected_drop)


def test_damaged_air_defense_with_hp_bar_keeps_zapping_until_destroyed() -> None:
    lib = TemplateLibrary("templates")
    pic = lib.get(T.AIR_DEFENSE)[0][1]
    at = (600, 350)
    alive = _scene_with_ad(pic, at)
    damaged = alive.copy()
    # Draw a bright green/red HP bar across the top 15% of the building (still alive after 3 bolts!)
    ph, pw = pic.shape[:2]
    top, left = at[1] - ph // 2, at[0] - pw // 2
    damaged[top:top + 6, left + 2:left + pw - 2] = (40, 220, 40)
    destroyed = blank_screen()

    casts: list[tuple[int, int]] = []
    state = {"screen": alive}

    def on_cast(game, card, spot, cfg):
        casts.append(spot)
        if len(casts) == 3:
            state["screen"] = damaged
        elif len(casts) >= 4:
            state["screen"] = destroyed

    device = _FakeDevice(lambda d: state["screen"].copy())
    game = Game(device, Vision(lib))
    with patch.object(darkrun, "_lightning_card", return_value=CARD), \
         patch.object(darkrun, "aimable", return_value=True), \
         patch.object(armybar, "is_spent", return_value=False), \
         patch.object(attack, "read_count", return_value=8), \
         patch.object(attack, "cast_one", side_effect=on_cast), \
         patch.object(attack, "_wait", lambda *a: None):
        struck = airzap.zap(game, Config(), [at], [(700, 400)], use_all=True)

    # Damaged AD at bolt 3 must trigger exactly 1 follow-up bolt (4 total), then stop cleanly
    assert len(casts) == 4, f"Expected 4 bolts, got {len(casts)}"
    assert struck.gone == [at]


def test_borderline_smoke_frame_rechecks_before_wasting_bolt() -> None:
    lib = TemplateLibrary("templates")
    pic = lib.get(T.AIR_DEFENSE)[0][1]
    at = (600, 350)
    alive = _scene_with_ad(pic, at)
    rubble = blank_screen()
    # Realistic smoke-occluded frame: additive Gaussian smoke haze over the AD
    # so core similarity drops cleanly into the [SELF_KEEP, BORDER_SELF) borderline zone (~0.55)
    rng = np.random.default_rng(12)
    smoke = alive.copy()
    ph, pw = pic.shape[:2]
    top, left = at[1] - ph // 2, at[0] - pw // 2
    patch_f = alive[top:top + ph, left:left + pw].astype(np.float32)
    sigma = float(patch_f.std()) * 1.45
    hazy = np.clip(patch_f + rng.normal(0.0, sigma, patch_f.shape), 0, 255).astype(np.uint8)
    smoke[top:top + ph, left:left + pw] = hazy

    casts: list[tuple[int, int]] = []
    frames = []

    def next_screen(d):
        if len(casts) < 3:
            return alive.copy()
        return frames.pop(0) if frames else rubble.copy()

    def on_cast(game, card, spot, cfg):
        casts.append(spot)
        if len(casts) == 3:
            frames.extend([smoke.copy(), rubble.copy()])

    device = _FakeDevice(next_screen)
    game = Game(device, Vision(lib))
    # Verify our smoke frame genuinely hits the borderline detection band
    game.refresh()
    base = airzap._capture_baseline(game, at)
    assert base is not None
    game.screen = smoke.copy()
    sim = airzap._core_similarity(game, base)
    assert airzap.SELF_KEEP <= sim < airzap.BORDER_SELF, f"smoke sim={sim:.3f} not in borderline band"

    game.screen = None
    with patch.object(darkrun, "_lightning_card", return_value=CARD), \
         patch.object(darkrun, "aimable", return_value=True), \
         patch.object(armybar, "is_spent", return_value=False), \
         patch.object(attack, "read_count", return_value=8), \
         patch.object(attack, "cast_one", side_effect=on_cast), \
         patch.object(attack, "_wait", lambda *a: None):
        struck = airzap.zap(game, Config(), [at], [(700, 400)], use_all=True)

    assert len(casts) == 3, f"Borderline smoke frame caused extra bolt: {len(casts)}"
    assert struck.gone == [at]


def test_cast_one_uses_tight_jitter_radius() -> None:
    taps: list[tuple[int, int, int]] = []

    class _FakeGame:
        def tap(self, x, y, jitter=0):
            taps.append((x, y, jitter))

        def wait(self, *a, **kw):
            pass

        def check_stopped(self):
            pass

    with patch.object(attack, "_wait", lambda *a: None):
        attack.cast_one(_FakeGame(), CARD, (600, 350), Config())
    assert taps[-1] == (600, 350, 2)


def test_star_bonus_zaps_air_defenses_when_switch_on_and_army_unrecognized() -> None:
    """Regression: during Star Bonus (for_stars=True, push=False), read.kind is None;
    explicit zap_air_defenses=True must still scan and zap Air Defenses (while known ground skips)."""
    import pathlib
    import random
    import tempfile
    from farmbot import buildings
    from tests import conftest
    from tests.conftest import FakeClock, FakeDevice
    from tests.test_plan import CountingBattle, base_screen, battle_on

    def run_case(kind: str | None) -> list:
        calls: list = []
        with tempfile.TemporaryDirectory(prefix="yuncoc_starzap_") as tmp:
            tpl_root = conftest.make_template_root(pathlib.Path(tmp))
            vision = Vision(TemplateLibrary(tpl_root), default_threshold=0.9)
            battle = CountingBattle([("troop", 6), ("spell", 4)])
            device = FakeDevice(lambda d: battle_on(base_screen(), battle), on_tap=battle.tap)
            clock = FakeClock()
            game = Game(device, vision, sleep=clock.sleep, clock=clock, ui_scale=1.0)
            game.rng = random.Random(0)
            cfg = Config()
            cfg.attack.zap_air_defenses = True
            cfg.attack.spells = "auto"
            with patch.object(attack, "RESULT_SCREENS", pathlib.Path(tmp) / "results"), \
                 patch.object(attack, "read_army_and_base", return_value=attack.BaseRead(kind)), \
                 patch.object(buildings, "find", side_effect=lambda v, s, n, *a: [(600, 350)] if n == T.AIR_DEFENSE else []), \
                 patch.object(airzap, "zap", side_effect=lambda g, c, ads, *a: (calls.append(list(ads)), airzap.Struck(gone=list(ads)))[1]):
                attack.attack(game, cfg, for_stars=True, push=(kind is not None))
        return calls

    assert run_case(None) == [[(600, 350)]], "Star Bonus with zap_air_defenses=True and unknown army must zap ADs"
    assert run_case("ground") == [], "Star Bonus with recognized ground army must still skip airzap"


def test_remaining_lightning_fallback_uses_ground_base_aim_without_darkrun_scope_error() -> None:
    """Regression: cast_spells() fallback for surviving read.air_defenses works with dark=False and aims at AD base."""
    import pathlib
    import random
    import tempfile
    from farmbot import roles
    from tests import conftest
    from tests.conftest import FakeClock, FakeDevice
    from tests.test_plan import CountingBattle, base_screen, battle_on

    spots: list[tuple[int, int]] = []
    ad = (600, 350)
    with tempfile.TemporaryDirectory(prefix="yuncoc_adfb_") as tmp:
        tpl_root = conftest.make_template_root(pathlib.Path(tmp))
        vision = Vision(TemplateLibrary(tpl_root), default_threshold=0.9)
        battle = CountingBattle([("troop", 6), ("spell", 4)])
        device = FakeDevice(lambda d: battle_on(base_screen(), battle), on_tap=battle.tap)
        clock = FakeClock()
        game = Game(device, vision, sleep=clock.sleep, clock=clock, ui_scale=1.0)
        game.rng = random.Random(0)
        cfg = Config()
        cfg.attack.spells = "auto"
        with patch.object(attack, "RESULT_SCREENS", pathlib.Path(tmp) / "results"), \
             patch.object(attack, "read_army_and_base", return_value=attack.BaseRead("air", air_defenses=[ad])), \
             patch.object(airzap, "zap", return_value=airzap.Struck(gone=[])), \
             patch.object(roles, "spell_role", return_value=roles.ZAP), \
             patch.object(darkrun, "aimable", return_value=True), \
             patch.object(attack, "cast_together", side_effect=lambda g, c, at, *a: spots.append(at)):
            attack.attack(game, cfg, for_stars=True, push=True)
    expected = zapspot.stands_at("air_defense", ad, base_screen().shape[1])
    assert spots == [expected], (spots, expected)


def test_rubble_mimicking_brightness_contrast_stops_at_3_bolts_via_mad_and_tight_shift() -> None:
    """Regression (live Round 6): destroyed dark rubble whose brightness loosely correlates (~0.52)
    with a dark AD must still be rejected by +-1px shift + pixel MAD > 24 instead of wasting 8 bolts."""
    lib = TemplateLibrary("templates")
    pic = lib.get(T.AIR_DEFENSE)[0][1]
    at = (600, 350)
    alive = _scene_with_ad(pic, at)
    # Construct rubble whose contrast topology still gives ~0.52 correlation and >0.47 template score
    # while shifting the actual pixel RGB values by ~35 (scorched dark brown crater vs bright rockets).
    rubble = alive.copy()
    ph, pw = pic.shape[:2]
    top, left = at[1] - ph // 2, at[0] - pw // 2
    rng = np.random.default_rng(31)
    crater = np.clip(pic.astype(np.int16) * 0.42 + 20 + rng.integers(-42, 42, pic.shape), 0, 255).astype(np.uint8)
    rubble[top:top + ph, left:left + pw] = crater

    probe = Game(_FakeDevice(lambda d: alive.copy()), Vision(lib))
    probe.refresh()
    base = airzap._capture_baseline(probe, at)
    assert base is not None
    probe.screen = rubble.copy()
    sim1, mad1 = airzap._core_similarity(probe, base), airzap._core_mad(probe, base)
    assert airzap.SELF_KEEP <= sim1 < airzap.BORDER_SELF and mad1 > airzap.CORE_MAD_MAX, (sim1, mad1)

    casts: list[tuple[int, int]] = []
    state = {"screen": alive}

    def on_cast(game, card, spot, cfg):
        casts.append(spot)
        if len(casts) >= 3:
            state["screen"] = rubble

    device = _FakeDevice(lambda d: state["screen"].copy())
    game = Game(device, Vision(lib))
    with patch.object(darkrun, "_lightning_card", return_value=CARD), \
         patch.object(darkrun, "aimable", return_value=True), \
         patch.object(armybar, "is_spent", return_value=False), \
         patch.object(attack, "read_count", return_value=11), \
         patch.object(attack, "cast_one", side_effect=on_cast), \
         patch.object(attack, "_wait", lambda *a: None):
        struck = airzap.zap(game, Config(), [at], [(700, 400)], use_all=True)

    assert len(casts) == 3, f"Rubble wasted bolts: {len(casts)}"
    assert struck.gone == [at]


