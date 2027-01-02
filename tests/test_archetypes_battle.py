"""End-to-end battle engine tests verifying applied archetypes actually drive farmbot.tasks.attack."""

from __future__ import annotations

from contextlib import contextmanager
import pathlib
import random
import tempfile
from unittest.mock import patch

from farmbot import archetypes, buildings, plan, roles
from farmbot.armybar import Card
from farmbot.attackparts import zapspot
from farmbot.config import Config
from farmbot.game import Game, T
from farmbot.tasks import airzap, attack, darkrun, walk as hero_walk
from farmbot.vision import TemplateLibrary, Vision
from tests import conftest
from tests.conftest import FakeClock, FakeDevice
from tests.test_plan import CountingBattle, base_screen, battle_on

AD_A = (900, 300)
DRILL_A = (700, 320)
CORE_SPOT = (580, 340)


@contextmanager
def _sim_game(cards=None):
    with tempfile.TemporaryDirectory(prefix="yuncoc_sim_") as tmp:
        tpl_root = conftest.make_template_root(pathlib.Path(tmp))
        vision = Vision(TemplateLibrary(tpl_root), default_threshold=0.9)
        battle = CountingBattle(cards or [("troop", 6), ("spell", 4), ("single", 1)])
        device = FakeDevice(lambda d: battle_on(base_screen(), battle), on_tap=battle.tap)
        clock = FakeClock()
        game = Game(device, vision, sleep=clock.sleep, clock=clock, ui_scale=1.0)
        game.rng = random.Random(0)
        with patch.object(attack, "RESULT_SCREENS", pathlib.Path(tmp) / "results"):
            yield game, battle


def _dummy_walk() -> hero_walk.Walk:
    return hero_walk.Walk(hero=Card(0, 1, 0, 1, "single", 100.0), side="nw", start=(100, 100), began=0.0)


@contextmanager
def _apply(arch_id: str):
    arch = archetypes.by_id(arch_id)
    assert arch is not None
    cfg = Config()
    cfg.attack = archetypes.applied(cfg.attack, arch)
    cfg.validate()
    yield cfg


def test_queen_walk_zap_dragons_runs_airzap_then_queen_walk_and_air_warden() -> None:
    events: list[str] = []
    with _sim_game() as (game, battle), _apply("queen_walk_zap_dragons") as cfg, \
         patch.object(attack, "read_army_and_base", return_value=attack.BaseRead("air", air_defenses=[AD_A])), \
         patch.object(buildings, "find", side_effect=lambda v, s, name, *a: [AD_A] if name == T.AIR_DEFENSE else []), \
         patch.object(airzap, "zap", side_effect=lambda *a: (events.append("airzap"), airzap.Struck(gone=[AD_A]))[1]), \
         patch.object(hero_walk, "ready", side_effect=lambda g, c: c.attack.hero_walk if c.attack.hero_walk != "off" else None), \
         patch.object(hero_walk, "walk", side_effect=lambda *a, **kw: (events.append("queen_walk"), _dummy_walk())[1]), \
         patch.object(attack, "set_warden_mode", side_effect=lambda g, c, *a: events.append(f"warden:{c.attack.warden_mode}")):
        attack.attack(game, cfg, for_stars=False)
    assert events[:3] == ["airzap", "warden:air", "queen_walk"], events
    assert battle.deployed


def test_queen_walk_edrag_runs_queen_walk_without_airzap() -> None:
    events: list[str] = []
    with _sim_game() as (game, battle), _apply("queen_walk_edrag") as cfg, \
         patch.object(attack, "read_army_and_base", return_value=attack.BaseRead("air", air_defenses=[AD_A])), \
         patch.object(buildings, "find", side_effect=lambda v, s, name, *a: [AD_A] if name == T.AIR_DEFENSE else []), \
         patch.object(airzap, "zap", side_effect=lambda *a: (events.append("airzap"), airzap.Struck())[1]), \
         patch.object(hero_walk, "ready", side_effect=lambda g, c: c.attack.hero_walk), \
         patch.object(hero_walk, "walk", side_effect=lambda *a, **kw: (events.append("queen_walk"), _dummy_walk())[1]), \
         patch.object(attack, "set_warden_mode", side_effect=lambda g, c, *a: events.append(f"warden:{c.attack.warden_mode}")):
        attack.attack(game, cfg, for_stars=False)
    assert "airzap" not in events
    assert events[:2] == ["warden:air", "queen_walk"], events
    assert battle.deployed


def test_edrag_spam_uses_opposite_pair_sides_and_air_warden() -> None:
    events: list[str] = []
    orig_pair = plan.opposite_pair
    with _sim_game() as (game, battle), _apply("edrag_spam") as cfg, \
         patch.object(plan, "opposite_pair", side_effect=lambda *a: (events.append("pair_sides"), orig_pair(*a))[1]), \
         patch.object(airzap, "zap", side_effect=lambda *a: (events.append("airzap"), airzap.Struck())[1]), \
         patch.object(darkrun, "zap", side_effect=lambda *a: (events.append("darkrun"), darkrun.Zapped())[1]), \
         patch.object(attack, "set_warden_mode", side_effect=lambda g, c, *a: events.append(f"warden:{c.attack.warden_mode}")):
        attack.attack(game, cfg, for_stars=False)
    assert "pair_sides" in events and "warden:air" in events
    assert "airzap" not in events and "darkrun" not in events
    assert battle.deployed


def test_dark_lightning_runs_darkrun_and_skips_airzap() -> None:
    events: list[str] = []
    with _sim_game() as (game, battle), _apply("dark_lightning") as cfg, \
         patch.object(darkrun, "look", return_value=([DRILL_A], None)), \
         patch.object(darkrun, "zap", side_effect=lambda *a: (events.append("darkrun"), darkrun.Zapped())[1]), \
         patch.object(airzap, "zap", side_effect=lambda *a: (events.append("airzap"), airzap.Struck())[1]):
        attack.attack(game, cfg, for_stars=False)
    assert events == ["darkrun"], events
    assert battle.deployed


def test_zap_strongest_push_targets_picked_core_defense() -> None:
    cast: list = []
    with _sim_game([("troop", 6), ("spell", 4)]) as (game, _), _apply("zap_strongest_push") as cfg, \
         patch.object(zapspot, "aim", return_value=CORE_SPOT), \
         patch.object(roles, "spell_role", return_value=roles.ZAP), \
         patch.object(darkrun, "is_lightning", return_value=True), \
         patch.object(darkrun, "names_of", return_value={}), \
         patch.object(attack, "cast_together", side_effect=lambda g, card, at, *a: cast.append(at)):
        attack.attack(game, cfg, for_stars=False)
    assert cast and set(cast) == {CORE_SPOT}


def test_league_bonus_push_enters_league_mode_in_attack_engine() -> None:
    seen: list[bool] = []
    orig_finish = attack.finish_battle

    def spy_finish(game, cfg, target, room, for_stars=False, league=False, **kw):
        seen.append(bool(league))
        return orig_finish(game, cfg, target, room, for_stars=for_stars, league=league, **kw)

    with _sim_game([("troop", 6), ("spell", 4)]) as (game, battle), _apply("league_bonus_push") as cfg, \
         patch.object(attack, "finish_battle", side_effect=spy_finish):
        attack.attack(game, cfg, for_stars=False)
    assert seen == [True]
    assert battle.deployed
