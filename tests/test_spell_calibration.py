"""Regression tests for multi-spell aiming calibration across attack, commander, darkrun, and walk."""

from __future__ import annotations

import pathlib
import random
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from farmbot import armybar, commander, roles
from farmbot.armybar import Card
from farmbot.attackparts import spells as spell_parts, zapspot
from farmbot.config import Config
from farmbot.game import Game
from farmbot.tasks import attack, darkrun, walk
from farmbot.vision import TemplateLibrary, Vision
from tests import conftest
from tests.conftest import FakeClock, FakeDevice
from tests.test_plan import CountingBattle, base_screen, battle_on

CARD = Card(800, 890, 765, 870, "spell", 100.0)


def _textured_screen(w: int = 1177, h: int = 920) -> np.ndarray:
    return np.random.default_rng(42).integers(20, 200, (h, w, 3), np.uint8)


def test_safe_spell_spot_clamps_troop_bar_and_edges_on_real_screens_only() -> None:
    cfg = Config()
    real_game = SimpleNamespace(screen=_textured_screen(1177, 920), bar_top=780)
    # Below troop bar & past left edge must be clamped safely onto the playable map
    clamped = spell_parts.safe_spell_spot((5, 860), real_game, cfg)
    assert clamped == (spell_parts.BAR_CLEAR, 780 - spell_parts.BAR_CLEAR)
    # Normal in-bounds point stays exact
    assert spell_parts.safe_spell_spot((580, 410), real_game, cfg) == (580, 410)
    # Tiny synthetic 4x4 mock screens (used in upstream unit tests) are untouched
    tiny_game = SimpleNamespace(screen=np.zeros((4, 4, 3), np.uint8))
    assert spell_parts.safe_spell_spot((900, 300), tiny_game, cfg) == (900, 300)


def test_cast_quakes_and_cast_round_rim_use_tight_jitter_and_bar_safe_aim() -> None:
    cfg = Config()
    cfg.human.enabled = False
    tapped_many: list[tuple[list[tuple[int, int]], int]] = []

    class _FakeGame:
        screen = _textured_screen(1177, 920)
        bar_top = 780
        rng = random.Random(0)

        def tap(self, *a, **k):
            pass

        def tap_many(self, pts, jitter=0, pause=0.0):
            tapped_many.append((list(pts), jitter))

        def wait(self, *a, **k):
            pass

        def refresh(self):
            return self.screen

        def note(self, *a, **k):
            pass

        def check_stopped(self):
            pass

    g = _FakeGame()
    with patch.object(attack, "_wait", lambda *a: None), \
         patch.object(attack, "_top_up_quakes", return_value=0), \
         patch.object(armybar, "is_spent", return_value=True):
        # Spot accidentally deep inside troop bar (y=850) must be clamped above bar_top - BAR_CLEAR
        attack.cast_quakes(g, CARD, iter([(600, 850)]), 4, cfg)
        edges = {"nw": [(120, 420), (590, 90)], "se": [(1060, 420), (590, 740)]}
        attack.cast_round_rim(g, CARD, edges, (590, 420), 4, cfg)

    quake_pts, quake_jitter = tapped_many[0]
    assert quake_jitter == 2
    assert all(y <= 780 - spell_parts.BAR_CLEAR for _, y in quake_pts)
    assert all(j == 2 for _, j in tapped_many[1:])


def test_commander_spot_calibrates_real_defenses_to_ground_base_and_keeps_synthetic_mocks() -> None:
    cfg = Config()
    scr = _textured_screen(1177, 920)
    game = SimpleNamespace(screen=scr, clock=lambda: 10.0, size=(1177, 920))

    head = object.__new__(commander.Commander)
    head.game, head.cfg = game, cfg
    head.frozen = {}
    head.f = SimpleNamespace(
        view=lambda: ({}, {}, (590, 420), None, None),
        zap_at=lambda: None,
        castle=None,
        air_defense=(600, 350),
    )

    real_inferno = commander.Target("inferno_tower", (663, 344), 2.5, patch=scr[330:358, 649:677].copy())
    mock_monolith = commander.Target("monolith", (610, 390), 3.0, patch=None)

    with patch.object(darkrun, "aimable", return_value=True):
        head._target = lambda: real_inferno
        assert head.spot(commander.TARGET, roles.FREEZE) == zapspot.stands_at("inferno_tower", (663, 344), 1177)
        assert (663, 344) in head.frozen  # cooldown key remains original target.at

        head._target = lambda: mock_monolith
        assert head.spot(commander.TARGET, roles.FREEZE) == (610, 390)

        assert head.spot(commander.AIR_DEFENSE, roles.ZAP) == zapspot.stands_at("air_defense", (600, 350), 1177)


def test_darkrun_aim_point_shifts_drill_down_5px_on_real_texture_and_skips_blank() -> None:
    cfg = Config()
    at = (500, 300)
    real_game = SimpleNamespace(screen=_textured_screen(1177, 920), size=(1177, 920))
    blank_game = SimpleNamespace(screen=np.zeros((920, 1177, 3), np.uint8), size=(1177, 920))

    with patch.object(darkrun, "aimable", return_value=True):
        assert darkrun.aim_point(real_game, at, cfg) == (500, 300 + darkrun.DRILL_FEET)
        assert darkrun.aim_point(blank_game, at, cfg) == at

    # Unsafe shifted point falls back to original ``at``
    with patch.object(darkrun, "aimable", return_value=False):
        assert darkrun.aim_point(real_game, at, cfg) == at


def test_multi_freeze_and_poison_stagger_instead_of_dumping_together_in_real_attack() -> None:
    casts: list[tuple[str, float, tuple[int, int]]] = []
    with tempfile.TemporaryDirectory(prefix="yuncoc_stagger_") as tmp:
        tpl_root = conftest.make_template_root(pathlib.Path(tmp))
        vision = Vision(TemplateLibrary(tpl_root), default_threshold=0.9)
        battle = CountingBattle([("troop", 6), ("spell", 3), ("spell", 2)])

        def _screen(_d):
            shown = base_screen()
            battle.draw(shown)
            if all(c["count"] == 0 for c in battle.cards):
                conftest.draw_button(shown, "buttons/return_home", 1400, 300)
            return shown

        device = FakeDevice(_screen, on_tap=battle.tap)
        clock = FakeClock()
        game = Game(device, vision, sleep=clock.sleep, clock=clock, ui_scale=1.0)
        game.rng = random.Random(0)
        cfg = Config()
        cfg.human.enabled = False
        cfg.attack.spells = "auto"
        cfg.attack.unit_roles = True

        def fake_identify(screen, cards, known):
            spells = sorted((c for c in cards if c.kind == "spell"), key=lambda c: c.left)
            out = {}
            if len(spells) >= 1:
                out[spells[0]] = "freeze_spell"
            if len(spells) >= 2:
                out[spells[1]] = "poison_spell"
            return out

        def fake_count(g, card, c):
            for entry in battle.cards:
                if abs(entry["left"] - card.left) < 20:
                    return entry["count"] or None
            return None

        orig_cast_one = attack.cast_one

        def spy_cast_one(g, card, spot, c):
            role = "freeze" if abs(card.left - battle.cards[1]["left"]) < 20 else "poison"
            casts.append((role, g.clock(), spot))
            orig_cast_one(g, card, spot, c)

        with patch.object(attack, "RESULT_SCREENS", pathlib.Path(tmp) / "results"), \
             patch.object(roles, "pictures", return_value={"freeze_spell": [np.zeros((4, 4, 3), np.uint8)]}), \
             patch.object(roles, "identify", side_effect=fake_identify), \
             patch.object(attack, "read_count", side_effect=fake_count), \
             patch.object(attack, "cast_one", side_effect=spy_cast_one):
            attack.attack(game, cfg, for_stars=True, push=True)

    freeze_t = [t for r, t, _ in casts if r == "freeze"]
    poison_t = [t for r, t, _ in casts if r == "poison"]
    assert len(freeze_t) == 3, casts
    assert all(b - a >= roles.FROZEN_GAP - 0.1 for a, b in zip(freeze_t, freeze_t[1:])), freeze_t
    assert len(poison_t) == 2, casts
    assert poison_t[1] - poison_t[0] >= spell_parts.POISON_GAP - 0.1, poison_t


def test_walk_invisibility_clamps_off_troop_bar_with_tight_jitter() -> None:
    # Verify walk.py routes its Invisibility tap through safe_spell_spot and jitter=2
    src = pathlib.Path("farmbot/tasks/walk.py").read_text(encoding="utf-8")
    assert "safe_spell_spot(there, game, cfg)" in src
    assert "game.tap(*target, jitter=2)" in src
    cfg = Config()
    g = SimpleNamespace(screen=_textured_screen(1177, 920), bar_top=780)
    assert spell_parts.safe_spell_spot((500, 810), g, cfg) == (500, 780 - spell_parts.BAR_CLEAR)
