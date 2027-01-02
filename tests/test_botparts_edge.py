"""Regression tests for Cycle 51 botparts & tuner fixes and optimizations."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import numpy as np
import pytest

from farmbot import screens, strategies, townhall, tuner
from farmbot.bot import Bot
from farmbot.botparts import clan_games as cg_part, recovery
from farmbot.config import Config
from farmbot.tasks import builder, clan_games, village
from farmbot.tasks.search import Loot


def _stub_bot(cfg: Config | None = None):
    cfg = cfg or Config()
    screen = np.zeros((20, 20, 3), np.uint8)
    game = SimpleNamespace(
        screen=screen,
        pinch_pans=False,
        zoom_reference=None,
        _zoomed_views=["old"],
        rng=SimpleNamespace(randint=lambda a, b: a, shuffle=lambda x: None),
        clock=lambda: 1000.0,
        refresh=lambda: screen,
        zoom_out=lambda **kw: None,
        deselect=lambda **kw: None,
        has=lambda name: False,
        find=lambda name, **kw: None,
        uses=lambda k: False,
        ledger=SimpleNamespace(begin=lambda *a, **k: None),
        device=SimpleNamespace(),
        vision=SimpleNamespace(library=SimpleNamespace(has=lambda n: False)),
        built_new=0,
        bb_free_look=0.0,
        free_rest_until=0.0,
        unupgradable={},
        none_picked={},
        empty_filters={},
        equipment_next=0.0,
        equipment_passed={},
    )
    bot = Bot(game, cfg)
    return bot, game


def test_centred_clears_home_fresh_past_recentre_retire():
    bot, game = _stub_bot()
    bot._centred_in_a_row = recovery.RECENTRE_RETIRE
    bot._home_fresh = True
    bot._zoom_due = True
    bot._centre_due = True
    bot._centred()
    assert bot._home_fresh is False and game.zoom_reference is not None


def test_became_resets_home_view_zoom_reference_and_zoomed_views():
    bot, game = _stub_bot()
    bot._account = "Acc1"
    bot._home_view = np.ones((5, 5, 3), np.uint8)
    bot._home_fresh = False
    game.zoom_reference = np.ones((5, 5, 3), np.uint8)
    game._zoomed_views = ["a", "b"]
    assert bot._became("Acc2") is True
    assert bot._home_view is None and bot._home_fresh is True
    assert game.zoom_reference is None and game._zoomed_views == []


def test_first_free_includes_current_busy_account(monkeypatch):
    bot, _ = _stub_bot()
    now = datetime(2027, 1, 2, 12, 0, tzinfo=timezone.utc)
    target = now.timestamp() + 200.0
    monkeypatch.setattr(bot, "_switching", lambda: True)
    monkeypatch.setattr(bot, "_now", lambda: now)
    bot._account = "B"
    bot._busy_until = {"B": target}
    bot._full_accounts = {"A"}
    assert bot._first_free(float("inf")) == target


def test_fight_army_reraises_on_war_within_retry_budget(monkeypatch):
    bot, _ = _stub_bot()
    cfg = Config()
    monkeypatch.setattr(bot, "_army_to_make", lambda c: "Dragons")
    monkeypatch.setattr(strategies, "army_in_use", lambda a: [{"id": 4000008, "count": 10}])
    monkeypatch.setattr(bot, "_army", lambda a: (_ for _ in ()).throw(RuntimeError("army failed")))
    bot._war_misses = 0
    with pytest.raises(RuntimeError, match="army failed"):
        bot._fight_army("War", cfg)
    # Past budget: swallowed with warning as before.
    bot._war_misses = 99
    monkeypatch.setattr(screens, "settle", lambda g: screens.Screen.HOME)
    bot._fight_army("War", cfg)


def test_clan_games_checks_board_early_on_quiet_loot_challenge(monkeypatch):
    cfg = Config()
    cfg.clan_games.enabled = True
    bot, _ = _stub_bot(cfg)
    now = datetime(2026, 11, 24, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(bot, "_now", lambda: now)
    monkeypatch.setattr(bot, "_not_yet", lambda *a: False)
    monkeypatch.setattr(clan_games, "phase", lambda t: ("games", now + timedelta(days=2)))
    bot._games_after = now + timedelta(hours=1)
    bot._games_going = ("Gold Grab", "loot")
    bot._games_quiet = cg_part.GAMES_QUIET
    entered = []
    monkeypatch.setattr(bot, "status", lambda s: entered.append(s))

    class _Done(Exception):
        pass

    def _stop(*_a):
        raise _Done()

    monkeypatch.setattr(clan_games, "Memory", SimpleNamespace(load=_stop))
    with pytest.raises(_Done):
        bot._clan_games()
    assert "Clan Games" in entered


def test_village_full_builder_sails_home_before_switching_and_resets_auto_village(monkeypatch):
    bot, _ = _stub_bot()
    bot.full_villages = {"home"}
    bot.auto_village = "builder"
    bot._account = "Acc1"
    events = []
    monkeypatch.setattr(bot, "_switching", lambda: True)
    monkeypatch.setattr(bot, "_home_from_builder", lambda why: events.append(("home", why)) or True)
    monkeypatch.setattr(bot, "_switch_when_full", lambda: events.append(("switch",)) or True)
    assert bot._village_full("builder") is True
    assert events == [("home", "to switch accounts"), ("switch",)]
    assert bot.auto_village == "home"


def test_builder_cycle_deselects_left_selected_before_home_zoom(monkeypatch):
    bot, game = _stub_bot()
    bot.village = townhall.Village(town_hall=12)
    bot._left_selected = True
    order = []

    class _Done(Exception):
        pass

    def _stop(_g):
        raise _Done()

    monkeypatch.setattr(screens, "settle", lambda g: screens.Screen.HOME)
    monkeypatch.setattr(village, "deselect", lambda g: order.append("deselect"))
    monkeypatch.setattr(bot, "_centred", lambda zoom=False: order.append("centred"))
    monkeypatch.setattr(builder, "go_to_builder_base", _stop)
    with pytest.raises(_Done):
        bot.builder_cycle()
    assert order == ["deselect", "centred"] and bot._left_selected is False


def test_upgrades_reads_resources_once_and_know_village_skips_unchanged_callback(monkeypatch):
    cfg = Config()
    cfg.upgrade.enabled = True
    cfg.upgrade.start_gold = 5_000_000
    cfg.walls.enabled = False
    bot, _ = _stub_bot(cfg)
    bot.config.storage.set("home", {"gold": 8_500_000, "elixir": 8_500_000})
    reads = []
    monkeypatch.setattr(bot, "read_resources", lambda shift=0: reads.append(1) or Loot(1_000_000, 1_000_000, 0))
    bot._upgrades()
    assert len(reads) == 1

    # know_village only fires _on_village when self.village actually changes.
    notified = []
    bot._on_village = lambda acc, v: notified.append(v)
    bot.village = townhall.Village(town_hall=12, read_on=bot._now().date().isoformat())
    bot._village_read_at[bot._account] = bot._now()
    bot.know_village()
    assert notified == []


def test_tuner_load_caches_and_returns_isolated_copies(tmp_path):
    path = tmp_path / "acc.tuner.json"
    tuner._save(path, {"army": "a", "maybe": None, "town_hall": 12, "current": {}, "setups": [{"id": 1}]})
    s1 = tuner.load(path)
    s1["setups"].append({"id": 2})
    s2 = tuner.load(path)
    assert s2["setups"] == [{"id": 1}]


def test_builder_cycle_peeks_home_boat_without_zoom_when_already_clear(monkeypatch):
    import numpy as np
    from farmbot.vision import Match

    bot, game = _stub_bot()
    bot.village = townhall.Village(town_hall=12)
    bot._left_selected = False
    game.screen = np.zeros((920, 1177, 3), np.uint8)
    game.vision = SimpleNamespace(library=SimpleNamespace(get=lambda n: []))
    game.has = lambda n: n == builder.T.BB_HOME_BOAT
    game.find = lambda n, region=None: Match(n, 210, 687, 0.96, 40, 40) if n == builder.T.BB_HOME_BOAT else None
    class _Sailed(Exception):
        pass

    game.tap = lambda x, y: None
    game.wait_for = lambda *a, **k: (_ for _ in ()).throw(_Sailed())
    centred = []
    monkeypatch.setattr(screens, "settle", lambda g: screens.Screen.HOME)
    monkeypatch.setattr(builder, "in_builder_base", lambda g: False)
    monkeypatch.setattr(builder, "_behind_battle", lambda g, pt: False)
    monkeypatch.setattr(bot, "_centred", lambda zoom=False: centred.append(zoom))
    with pytest.raises(_Sailed):
        bot.builder_cycle()
    assert centred == []
