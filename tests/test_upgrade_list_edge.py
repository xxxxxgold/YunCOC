"""Regression tests for Cycle 58 build_list, counters, upgrade, and accounts fixes."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from farmbot.botparts.accounts import AccountsMixin
from farmbot.buildlistparts import counters
from farmbot.config import BuilderConfig, Config
from farmbot.device import GameNotInstalled
from farmbot.game import T
from farmbot.geometry import Rect
from farmbot.tasks import build_list, upgrade
from farmbot.tasks.search import Loot
from farmbot.vision import Match


def test_set_filter_turns_off_stale_filter_before_checking_wanted_and_ignores_grey_sort(monkeypatch):
    lit = {T.FILTER_HERO}
    grey_sort = [False]
    tapped: list[str] = []

    def fake_lit(_screen, m):
        return m.name in lit

    def fake_grey(_screen, m):
        if m.name == T.FILTER_GOLD:
            return T.FILTER_HERO in lit  # hero filter greys out gold until turned off
        if m.name == T.SORT_COST_MAX:
            return grey_sort[0]
        return False

    class _Game:
        size = (1177, 920)
        screen = np.zeros((920, 1177, 3), np.uint8)
        list_tab = (False, "buildings")
        list_filters: dict = {}
        empty_filters: dict = {}

        def clock(self):
            return 100.0

        def has(self, name):
            return name in {T.LIST_FILTER, T.FILTER_GOLD, T.FILTER_HERO, T.SORT_COST_MAX}

        def refresh(self):
            return self.screen

        def wait(self, s, exact=False):
            pass

        def find(self, name, region=None):
            if name == T.LIST_FILTER:
                return Match(name, 700, 30, 0.99, 40, 40)
            return Match(name, 100, 200, 0.95, 40, 40) if self.has(name) else None

        def tap_match(self, m):
            tapped.append(m.name)
            if m.name in lit:
                lit.remove(m.name)
            elif not fake_grey(self.screen, m):
                lit.add(m.name)

    monkeypatch.setattr(build_list, "_lit", fake_lit)
    monkeypatch.setattr(build_list, "_grey", fake_grey)
    monkeypatch.setattr(build_list, "_still", lambda g, a, t: None)
    monkeypatch.setattr(build_list, "_settled", lambda g, t: None)
    monkeypatch.setattr(build_list, "_until", lambda g, fn, t: bool(fn()))

    game = _Game()
    assert build_list.set_filter(game, T.FILTER_GOLD, None, T.SORT_COST_MAX) is True
    assert T.FILTER_HERO not in lit and T.FILTER_GOLD in lit and T.SORT_COST_MAX in lit
    assert game.empty_filters == {}
    assert tapped.index(T.FILTER_HERO) < tapped.index(T.FILTER_GOLD)

    # A grey sort button must fail set_filter without poisoning empty_filters for (tab, resource, kind).
    lit.clear()
    grey_sort[0] = True
    game.list_filters.clear()
    assert build_list.set_filter(game, T.FILTER_GOLD, None, T.SORT_COST_MAX) is False
    assert game.empty_filters == {}


def test_still_handles_empty_out_of_bounds_area_immediately():
    waits: list[float] = []
    game = SimpleNamespace(
        _current=lambda: np.zeros((100, 100, 3), np.uint8),
        clock=lambda: 0.0,
        wait=lambda s, exact=False: waits.append(s),
    )
    build_list._still(game, Rect(500, 500, 20, 20), 3.0)
    assert waits == []


def test_dearest_affordable_reuses_initial_priced_and_skips_final_rows_rescan(monkeypatch):
    priced_calls: list[int] = []
    rows_calls: list[int] = []
    top = [0]
    prices = [1_000, 5_000, 20_000, 90_000, 500_000]

    class _Game:
        size = (1177, 920)
        screen = None

        def refresh(self):
            self.screen = top[0]
            return self.screen

        def swipe(self, x1, y1, x2, y2, duration_ms=0):
            top[0] = min(top[0] + 2, 2) if y2 < y1 else max(top[0] - 2, 0)

    def fake_priced(g, kinds, lst):
        priced_calls.append(top[0])
        return [(SimpleNamespace(y=200 + 80 * i), build_list.Row("gold", p, 1151, 200 + 80 * i, 23))
                for i, p in enumerate(prices[top[0]:top[0] + 3])]

    monkeypatch.setattr(build_list, "priced", fake_priced)
    monkeypatch.setattr(build_list, "rows", lambda *a, **k: rows_calls.append(1) or [])
    monkeypatch.setattr(build_list, "list_ends_here", lambda g: top[0] >= 2)
    monkeypatch.setattr(build_list, "settle_list", lambda g: g.refresh())
    monkeypatch.setattr(build_list, "list_still", lambda a, b: a == b)

    got = build_list.dearest_affordable(_Game(), "gold", 100_000)
    assert got is not None and got.price == 90_000
    assert priced_calls == [0, 2]  # iter 0 reused backup loop's priced()
    assert rows_calls == []  # best was on the final page: no redundant rows()


def test_find_row_sorted_max_early_breaks_both_directions(monkeypatch):
    pages_data = [[900, 800, 700], [600, 500, 400], [300, 200, 100], [80, 60, 40]]
    idx = [0]
    swipes: list[str] = []

    class _Game:
        size = (1177, 920)
        screen = None

        def refresh(self):
            self.screen = idx[0]
            return self.screen

        def swipe(self, x1, y1, x2, y2, duration_ms=0):
            if y2 > y1:
                swipes.append("up")
                idx[0] = max(idx[0] - 1, 0)
            else:
                swipes.append("down")
                idx[0] = min(idx[0] + 1, len(pages_data) - 1)

    monkeypatch.setattr(build_list, "rows", lambda g, k, l: [build_list.Row("gold", p, 1151, 200, 23) for p in pages_data[idx[0]]])
    monkeypatch.setattr(build_list, "list_ends_here", lambda g: idx[0] == len(pages_data) - 1)
    monkeypatch.setattr(build_list, "settle_list", lambda g: g.refresh())
    monkeypatch.setattr(build_list, "list_still", lambda a, b: a == b)

    # Target 450 is missing: starting at page 0 (all > 450) skips upward swipes and stops at page 2 (all < 450).
    assert build_list.find_row(_Game(), "gold", 450, "Cannon", sorted_max=True) is None
    assert swipes == ["down", "down"]


def test_upgrade_row_fallback_list_y_and_placing_pair_reuse(monkeypatch):
    seen_list_y: list[int] = []
    tick, cross = Match(T.PLACE_OK, 500, 500, 0.99, 40, 40), Match(T.PLACE_CANCEL, 400, 500, 0.99, 40, 40)
    placing_calls = [0]

    class _Game:
        size = (1177, 920)
        screen = np.zeros((920, 1177, 3), np.uint8)
        t = 0.0

        def clock(self):
            return self.t

        def wait(self, s):
            self.t += s

        def refresh(self):
            return self.screen

        def has(self, name):
            return False

        def find(self, name, region=None):
            return None

        def find_all(self, name, region=None):
            return []

        def prefetch(self, looks):
            pass

        def tap(self, x, y):
            pass

        def tap_match(self, m):
            pass

    monkeypatch.setattr(build_list, "placing", lambda g: None)
    monkeypatch.setattr(build_list, "close_windows", lambda g, y: seen_list_y.append(y))
    monkeypatch.setattr(build_list, "green_confirm", lambda g, **k: None)
    assert build_list.upgrade_row(_Game(), build_list.Row("gold", 1000, 1100, 300, 23)) == build_list.FAILED
    assert seen_list_y == [build_list.LIST_TOP]

    def fake_placing(g):
        placing_calls[0] += 1
        return (tick, cross) if placing_calls[0] == 1 else None

    monkeypatch.setattr(build_list, "placing", fake_placing)
    monkeypatch.setattr(build_list, "_green", lambda s, m: True)
    assert build_list.upgrade_row(_Game(), build_list.Row("gold", 1000, 1100, 300, 23)) == build_list.PLACED
    assert placing_calls[0] == 2  # once in upgrade_row, once post-tap verification in place()


def test_may_afford_scrolls_from_top_and_skipped_for_cost_min(monkeypatch):
    events: list[str] = []
    game = SimpleNamespace(has=lambda n: True, list_scrolled=True)
    monkeypatch.setattr(upgrade, "set_filter", lambda g, r, k, s, l: events.append(f"filter:{s}") or True)
    monkeypatch.setattr(upgrade, "from_top", lambda g: events.append("from_top"))
    monkeypatch.setattr(upgrade, "top_row_affordable", lambda g, k, l: events.append("top") or False)
    assert upgrade._may_afford(game, "gold", 50_000, None, upgrade.HOME) is False
    assert events == [f"filter:{T.SORT_COST_MIN}", "from_top", "top"]

    may_called = [0]
    monkeypatch.setattr(upgrade, "_may_afford", lambda *a, **k: may_called.__setitem__(0, may_called[0] + 1) or True)
    monkeypatch.setattr(upgrade, "_sort_for", lambda *a, **k: T.SORT_COST_MIN)
    monkeypatch.setattr(upgrade, "_sorted_pages", lambda *a, **k: None)
    monkeypatch.setattr(upgrade, "open_tab", lambda *a, **k: None)
    monkeypatch.setattr(upgrade, "_list_open", lambda *a, **k: True)
    rows_iter = iter([build_list.Row("gold", 10_000, 0, 200, 20), None])
    monkeypatch.setattr(upgrade, "dearest_affordable", lambda *a, **k: next(rows_iter, None))
    monkeypatch.setattr(upgrade, "_spend", lambda g, r, b, rd, w, l: build_list.UPGRADED)
    assert upgrade._buildings(SimpleNamespace(has=lambda n: True), [None], ["gold"], {"gold": 50_000}, 2, None, upgrade.HOME) == 1
    assert may_called[0] == 0


def test_upgrade_hand_over_verifies_list_shown_and_propagates_game_not_installed(monkeypatch):
    closed_calls: list[str] = []
    game = SimpleNamespace(
        vision=object(),
        screen=np.zeros((10, 10, 3), np.uint8),
        has=lambda n: True,
        zoom_out=lambda: None,
        clock=lambda: 0.0,
        stop_event=SimpleNamespace(is_set=lambda: False),
    )
    monkeypatch.setattr(upgrade, "goblins", lambda g: set())
    monkeypatch.setattr(upgrade, "free_builders", lambda g: 2)
    monkeypatch.setattr(upgrade, "_open_list", lambda g: True)
    monkeypatch.setattr(upgrade, "_in_order", lambda *a, **k: 1)
    monkeypatch.setattr(upgrade, "_put_helpers_to_work", lambda *a, **k: None)
    monkeypatch.setattr(upgrade, "list_shown", lambda g: False)
    monkeypatch.setattr(upgrade, "_list_open", lambda g, lst: False)
    monkeypatch.setattr(upgrade, "close_all_windows", lambda g: closed_calls.append("close"))
    monkeypatch.setattr(upgrade, "deselect", lambda g: closed_calls.append("deselect"))

    cfg = Config()
    cfg.upgrade.enabled, cfg.walls.enabled = True, True
    handed: dict = {}
    upgrade.upgrade(game, cfg, lambda *a: Loot(9_000_000, 9_000_000, 0), {"gold"}, hand_over=handed)
    assert handed == {}  # refused handover when list closed and failed to reopen

    # GameNotInstalled propagates without running cleanup in upgrade, upgrade_builder_base, and upgradable_names
    closed_calls.clear()
    monkeypatch.setattr(upgrade, "_in_order", lambda *a, **k: (_ for _ in ()).throw(GameNotInstalled("pkg", "ser")))
    with pytest.raises(GameNotInstalled):
        upgrade.upgrade(game, cfg, lambda *a: Loot(9_000_000, 9_000_000, 0), {"gold"})
    assert closed_calls == []

    monkeypatch.setattr(upgrade, "_open", lambda g, r, f: {"gold": 9_000_000})
    monkeypatch.setattr(upgrade, "free_lab", lambda g: 1)
    monkeypatch.setattr(upgrade, "open_tab", lambda *a, **k: None)
    with pytest.raises(GameNotInstalled):
        upgrade.upgrade_builder_base(game, BuilderConfig(upgrade=True), lambda *a: Loot(9_000_000, 9_000_000, 0), {"gold"})
    assert closed_calls == []

    to_top_calls: list[int] = []
    monkeypatch.setattr(build_list, "set_filter", lambda *a, **k: True)
    monkeypatch.setattr(build_list, "to_top", lambda g: to_top_calls.append(1))
    monkeypatch.setattr(build_list, "_names_to_the_end", lambda *a, **k: (_ for _ in ()).throw(GameNotInstalled("pkg", "ser")))
    game.list_scrolled = True
    with pytest.raises(GameNotInstalled):
        build_list.upgradable_names(game)
    assert len(to_top_calls) == 1  # only pre-call to_top, not finally cleanup


def test_pets_busy_skips_open_tab_goblins_uses_game_cache_and_accounts_resets_caches(monkeypatch):
    opened: list[str] = []
    monkeypatch.setattr(upgrade, "tab_free", lambda g, tab, *a: 0)
    monkeypatch.setattr(upgrade, "open_tab", lambda g, tab, *a: opened.append(tab))
    seen: dict = {}
    assert upgrade._pets(SimpleNamespace(), {"dark": 100_000}, lambda *a: None, seen=seen) == 0
    assert opened == [] and seen["pets_busy"] is True

    seen_res: dict = {}
    assert upgrade._research(SimpleNamespace(), ["elixir"], {"elixir": 100_000}, lambda *a: None, upgrade.HOME, seen=seen_res) == 0
    assert opened == [] and seen_res["lab_free"] == 0

    find_all_calls: list[str] = []
    g_gob = SimpleNamespace(
        has=lambda n: n == T.GOBLIN,
        find_all=lambda n, region=None: find_all_calls.append(n) or [Match(T.GOBLIN, 90, 50, 0.95, 20, 20)],
    )
    assert counters.goblins(g_gob, Match(T.BUILD, 100, 200, 0.99, 20, 20)) == {"builder"}
    assert find_all_calls == [T.GOBLIN]

    bot = AccountsMixin.__new__(AccountsMixin)
    bot._account = "old"
    bot._on_account = lambda name: Config()
    bot._claim = lambda name: None
    bot.notifier = SimpleNamespace(who="")
    bot.status = lambda msg: None
    bot.config = Config()
    bot.game = SimpleNamespace(sort_pages={"k": 1}, survey_failed={"buildings": 10.0})
    bot._apply_config = lambda cfg: None
    bot._became("new")
    assert bot.game.sort_pages == {} and bot.game.survey_failed == {}
