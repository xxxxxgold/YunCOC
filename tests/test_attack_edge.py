"""Regression tests for Cycle 53 attack core, reward bar, and battle ending fixes."""

from __future__ import annotations

import random
from types import SimpleNamespace

import numpy as np
import pytest

from farmbot.armybar import Card
from farmbot.attackparts.ending import _still_on
from farmbot.config import Config
from farmbot.game import GameNotInFront, T
from farmbot.platform.base import GameNotInstalled, GaveUp
from farmbot.tasks import attack
from farmbot.tasks.search import Loot


def _card(left: int, kind: str = "troop", right: int | None = None) -> Card:
    return Card(left=left, top=780, right=right if right is not None else left + 70, bottom=870,
                kind=kind, saturation=120.0)


def test_finish_battle_clears_bar_shift_and_during_wait_before_result(monkeypatch):
    seen: list[tuple] = []

    class _Game:
        bar_shift = ((100, 80),)
        bar_top = 780
        during_wait = object()
        later_spells = [object()]
        recharging = [object()]
        star_plan: dict = {}
        rng = random.Random(1)
        screen = np.zeros((200, 300, 3), np.uint8)
        now = 0.0

        def clock(self):
            return self.now

        def wait(self, s, exact=False):
            seen.append(("wait", self.bar_shift, self.bar_top, self.during_wait))
            self.now += s

        def check_in_front(self):
            pass

        def refresh(self):
            return self.screen

        def has(self, name):
            return name in (T.RETURN_HOME, T.SURRENDER_OK)

        def find(self, name, **kw):
            return name == T.RETURN_HOME

        def uses(self, _):
            return False

        def note(self, *a):
            pass

    monkeypatch.setattr(attack, "took_reward", lambda *a, **k: False)
    monkeypatch.setattr(attack, "read_result", lambda g: seen.append(("read_result", g.bar_shift, g.bar_top, g.during_wait)))
    monkeypatch.setattr(attack, "look_at_result", lambda g: None)
    monkeypatch.setattr(attack, "return_home", lambda g: True)
    monkeypatch.setattr(attack, "open_event_chests", lambda g: None)

    game = _Game()
    cfg = Config()
    cfg.human.enabled = False
    attack.finish_battle(game, cfg)
    assert ("wait", (), None, None) in seen
    assert ("read_result", (), None, None) in seen


def test_finish_battle_no_return_clears_during_wait_before_stop_wait(monkeypatch):
    waited: list[tuple] = []

    class _Game:
        bar_shift = ((50, 70),)
        bar_top = 770
        during_wait = object()
        later_spells = [object()]
        recharging = [object()]
        star_plan: dict = {}
        rng = random.Random(1)
        screen = np.zeros((200, 300, 3), np.uint8)
        now = 0.0
        device = SimpleNamespace(stop_app=lambda pkg: None)

        def clock(self):
            return self.now

        def wait(self, s, exact=False):
            waited.append((self.bar_shift, self.bar_top, self.during_wait, self.later_spells, self.recharging))
            self.now += s

        def check_in_front(self):
            pass

        def refresh(self):
            return self.screen

        def has(self, name):
            return False

        def find(self, name, **kw):
            return False

        def uses(self, _):
            return False

        def note(self, *a):
            pass

    monkeypatch.setattr(attack, "took_reward", lambda *a, **k: False)
    monkeypatch.setattr(attack, "cast_due", lambda *a, **k: None)
    monkeypatch.setattr(attack, "ability_again", lambda *a, **k: None)
    monkeypatch.setattr(attack, "speed_up", lambda *a, **k: False)
    monkeypatch.setattr(attack, "loot_left", lambda *a, **k: None)
    cfg = Config()
    cfg.human.enabled = False
    attack.finish_battle(_Game(), cfg, leave=True)
    assert waited == [((), None, None, [], [])]


def test_deploy_card_and_open_funnel_respect_zero_and_small_counts(monkeypatch):
    taps: list[tuple] = []

    class _Game:
        rng = random.Random(1)
        hold_misses = 0
        bursts_landed = False
        screen = np.zeros((200, 300, 3), np.uint8)
        now = 0.0

        def clock(self):
            return self.now

        def wait(self, s, exact=False):
            self.now += s

        def refresh(self):
            return self.screen

        def tap(self, x, y):
            taps.append(("tap", x, y))

        def tap_many(self, pts, **kw):
            taps.append(("many", list(pts)))

        def uses(self, _):
            return False

        def note(self, *a):
            pass

    game = _Game()
    cfg = Config()
    cfg.human.enabled = False
    card = _card(100)
    assert attack.deploy_card(game, card, iter([(10, 10)]), cfg, count=0) is True
    assert taps == []

    monkeypatch.setattr(attack.armybar, "is_spent", lambda *a, **k: True)
    assert attack.deploy_card(game, card, iter([(10, 10)]), cfg, count=3) is True
    assert taps == []

    monkeypatch.setattr(attack, "_wait", lambda *a, **k: None)
    monkeypatch.setattr(attack, "_left_after", lambda *a, **k: 0)
    counts = {card: 0}
    assert attack.open_funnel(game, cfg, ((10, 20), (30, 40)), [card], [], counts, iter([]), how="troops", wait=0) == []
    assert taps == []

    counts[card] = 2
    attack.open_funnel(game, cfg, ((10, 20), (30, 40)), [card], [], counts, iter([]), how="troops", wait=0)
    many = [t[1] for t in taps if t[0] == "many"]
    assert len(many) == 1 and len(many[0]) == 2 and counts[card] == 0


def test_late_reward_stays_armed_and_inner_bar_shift_is_preserved(monkeypatch):
    placed: list[int] = []

    class _Game:
        raw = None
        screen = np.zeros((200, 300, 3), np.uint8)
        bar_looks = ()
        bar_shift = ()
        bar_top = None
        reward_picked = False
        reward_pending = None
        reward_cards: list = []
        reward_points = iter([(50, 50)])
        in_reward = False
        now = 0.0

        def clock(self):
            return self.now

        def wait(self, s, exact=False):
            self.now += s

        def refresh(self):
            return self.screen

        def has(self, name):
            return False

        def find(self, name):
            return False

    game = _Game()
    cfg = Config()
    monkeypatch.setattr(attack, "pick_reward", lambda g: (setattr(g, "reward_picked", True) or True))
    monkeypatch.setattr(attack, "follow_bar", lambda g, c, b: setattr(g, "reward_pending", ([], 10.0)))
    monkeypatch.setattr(attack, "place_reward_troops", lambda g, c: placed.append(int(g.reward_picked)) or 0)
    assert attack.took_reward(game, cfg) is True
    assert game.in_reward is False
    assert placed == []  # deferred while reward_pending is active

    monkeypatch.setattr(attack, "_raw_bar", lambda g, c: [(_card(20), False)])
    monkeypatch.setattr(attack, "came_in", lambda b, a, k=(): (_card(20), 0))
    monkeypatch.setattr(attack, "_card_came_in", lambda g, b, a, n: g.reward_cards.append((20, "troop", 1)))
    game.reward_picked = False
    attack.check_late_reward(game, cfg)
    assert placed == [1]

    # Now test real place_reward_troops preserving inner popup bar_shift and offsetting inner card since
    monkeypatch.undo()
    game2 = _Game()
    game2.bar_shift = ((100, 80),)
    game2.reward_picked = True
    game2.reward_cards = [(100, "troop", 1)]
    c1 = _card(100)
    monkeypatch.setattr(attack.armybar, "find_cards", lambda s, bc: [c1])
    spent_calls = {"n": 0}

    def fake_spent(s, c, bc):
        spent_calls["n"] += 1
        return spent_calls["n"] > 1

    def fake_deploy(g, c, pts, cf):
        g.bar_shift = g.bar_shift + ((40, 75),)
        g.reward_cards.append((40, "troop", 1))
        return True

    monkeypatch.setattr(attack.armybar, "is_spent", fake_spent)
    monkeypatch.setattr(attack, "deploy_card", fake_deploy)
    assert attack.place_reward_troops(game2, cfg) == 1
    assert game2.bar_shift == ((100, 80), (40, 75))
    assert game2.reward_cards == [(40, "troop", 2)]


def test_fire_abilities_stops_when_battle_ends(monkeypatch):
    taps: list[tuple] = []

    class _Game:
        rng = random.Random(1)
        now = 0.0
        screen = np.zeros((200, 300, 3), np.uint8)

        def clock(self):
            return self.now

        def wait(self, s, exact=False):
            self.now += s

        def refresh(self):
            return self.screen

        def has(self, name):
            return True

        def tap(self, x, y):
            taps.append((x, y))

    cfg = Config()
    cfg.human.enabled = False
    cfg.attack.hero_ability_delay = 5.0
    monkeypatch.setattr(attack, "battle_over", lambda g, c: True)
    monkeypatch.setattr(attack, "took_reward", lambda g, c: False)
    attack.fire_abilities_on_time(_Game(), [_card(100, "single")], cfg, since=0.0)
    attack.fire_abilities_when_hurt(_Game(), [_card(100, "single")], cfg, since=0.0)
    assert taps == []


@pytest.mark.parametrize("exc_cls", [GameNotInFront, GaveUp, GameNotInstalled])
def test_attack_for_keeps_reconnect_and_still_on_reraise_fatal(monkeypatch, exc_cls):
    class _Game:
        now = 0.0

        def clock(self):
            return self.now

        def wait(self, s, exact=False):
            self.now += s

        def refresh(self):
            raise exc_cls("fatal")

        def has(self, _):
            return True

    monkeypatch.setattr(attack, "attack", lambda *a, **k: (_ for _ in ()).throw(exc_cls("fatal")))
    with pytest.raises(exc_cls):
        attack.attack_for_keeps(_Game(), Config())
    with pytest.raises(exc_cls):
        attack.reconnect(_Game())
    with pytest.raises(exc_cls):
        _still_on(_Game())


def test_cast_quakes_missed_carryover_never_exceeds_per_spot(monkeypatch):
    drops: list[tuple[tuple[int, int], int]] = []

    class _Game:
        screen = np.zeros((10, 10, 3), np.uint8)

        def tap(self, x, y):
            pass

        def tap_many(self, pts, **kw):
            drops.append((pts[0], len(pts)))

        def refresh(self):
            return self.screen

    missed_seq = iter([2, 0, 0])
    monkeypatch.setattr(attack, "_wait", lambda *a, **k: None)
    monkeypatch.setattr(attack, "_top_up_quakes", lambda *a, **k: next(missed_seq))
    monkeypatch.setattr(attack.armybar, "is_spent", lambda *a, **k: False)
    cfg = Config()
    cfg.human.enabled = False
    attack.cast_quakes(_Game(), _card(200, "spell"), iter([(1, 1), (2, 2), (3, 3)]), 8, cfg)
    assert drops == [((1, 1), 4), ((2, 2), 4), ((3, 3), 2)]


def test_hold_out_empty_updates_landed_and_name_heroes_clamps_bounds(monkeypatch):
    class _Points:
        def __init__(self):
            self.dropped = {"ne": 1}
            self.landed_sides: list[str] = []
            self.went_calls: list[tuple] = []

        def line(self, units):
            return "ne", [(50, 50), (60, 60)]

        def landed(self, side):
            self.landed_sides.append(side)

        def went(self, side, path, n):
            self.went_calls.append((side, len(path), n))

    class _Game:
        rng = random.Random(1)
        hold_rate = 10.0
        hold_misses = 0
        bursts_landed = False
        screen = np.zeros((200, 300, 3), np.uint8)

        def slide(self, path, ms):
            return True

        def refresh(self):
            return self.screen

    monkeypatch.setattr(attack, "_wait", lambda *a, **k: None)
    monkeypatch.setattr(attack, "took_reward", lambda *a, **k: False)
    monkeypatch.setattr(attack.armybar, "is_spent", lambda *a, **k: True)
    pts, game = _Points(), _Game()
    assert attack.hold_out(game, _card(50), pts, Config(), left=12) is None
    assert game.bursts_landed is True
    assert pts.landed_sides == ["ne"]
    assert pts.went_calls == [("ne", 2, 12)]
    assert pts.dropped["ne"] == 12

    # name_heroes clamps shifted bounds to [0, screen.shape[1]]
    screen = np.zeros((920, 400, 3), np.uint8)
    edge = _card(0, "single", right=60)
    seen_bounds: list[tuple[int, int]] = []

    def fake_like(scr, c, pics):
        seen_bounds.append((c.left, c.right))
        return 0.9 if c.left == 0 else 0.0

    monkeypatch.setattr(attack, "hero_likeness", fake_like)
    found = attack.name_heroes(screen, [edge], {"king": [np.zeros((20, 20), np.uint8)]})
    assert "king" in found
    assert all(0 <= l < r <= 400 for l, r in seen_bounds)


def test_finish_battle_full_check_uses_fresh_loot_and_deploy_edges_outline_waits_for_used(monkeypatch):
    # P1-3: a single full reading followed by an un-full reading must not trigger storages-full end
    readings = iter([Loot(0, 0, 0), Loot(9000, 9000, 0)])
    reasons: list[dict] = []

    class _Game:
        star_plan: dict = {}
        rng = random.Random(1)
        screen = np.zeros((200, 300, 3), np.uint8)
        now = 0.0
        clicked: list[str] = []

        def clock(self):
            return self.now

        def wait(self, s, exact=False):
            self.now += s

        def check_in_front(self):
            pass

        def refresh(self):
            return self.screen

        def has(self, name):
            return name in (T.RETURN_HOME, T.SURRENDER_OK)

        def find(self, name, **kw):
            return False

        def click(self, name, **kw):
            self.clicked.append(name)
            return True

        def click_when_visible(self, name, timeout=0):
            return True

        def uses(self, _):
            return False

        def note(self, *a):
            pass

    real_end = attack.end_reason

    def spy_end(acfg, **kw):
        reasons.append(kw)
        return real_end(acfg, **kw)

    monkeypatch.setattr(attack, "took_reward", lambda *a, **k: False)
    monkeypatch.setattr(attack, "cast_due", lambda *a, **k: None)
    monkeypatch.setattr(attack, "ability_again", lambda *a, **k: None)
    monkeypatch.setattr(attack, "speed_up", lambda *a, **k: False)
    monkeypatch.setattr(attack, "loot_left", lambda *a, **k: next(readings, Loot(9000, 9000, 0)))
    monkeypatch.setattr(attack, "end_reason", spy_end)
    monkeypatch.setattr(attack, "_wait_for_result", lambda *a, **k: attack.HOME)
    cfg = Config()
    cfg.human.enabled = False
    cfg.attack.end_when_no_loot = False
    cfg.attack.end_at_loot_share = 0.0
    cfg.attack.end_when_full = True
    cfg.attack.battle_timeout = 3.0
    attack.finish_battle(_Game(), cfg, target=Loot(10_000, 10_000, 0), room={"gold": 5000})
    assert reasons and reasons[0]["full"] is False

    # P1-7: rejected red line must not pollute deploy_outline before building ring succeeds
    rl_res = SimpleNamespace(sides={"ne": [(10, 10)]}, center=(50, 50), rims=False)
    zone_res = SimpleNamespace(sides={"ne": [(200, 200), (210, 210)]}, center=(250, 250), rims=False)
    game2 = SimpleNamespace(refresh=lambda: np.zeros((300, 400, 3), np.uint8),
                            has=lambda _: False, find=lambda *a, **k: None)
    monkeypatch.setattr(attack.rl, "detect", lambda *a, **k: rl_res)
    monkeypatch.setattr(attack, "on_open_ground", lambda *a, **k: [])
    monkeypatch.setattr(attack.deployzone, "open_ground", lambda *a, **k: None)
    monkeypatch.setattr(attack.deployzone, "detect", lambda *a, **k: zone_res)
    monkeypatch.setattr(attack, "button_row_top", lambda *a, **k: None)
    cfg2 = Config()
    cfg2.attack.sides = ["ne"]
    attack.deploy_edges(game2, cfg2)
    assert game2.deploy_outline == [(200, 200), (210, 210)]
