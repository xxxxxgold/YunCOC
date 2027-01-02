"""The builder base round's parts (farmbot/builderparts), moved out of
farmbot/tasks/builder.py: what tests and live test scripts replace on
farmbot.tasks.builder still reaches the code that reads it."""

import ast
from pathlib import Path

import pytest

from farmbot.tasks import builder

PARTS = sorted(p for p in (Path(__file__).parent.parent / "farmbot" / "builderparts").glob("*.py") if p.stem != "__init__")
# Replaced on farmbot.tasks.builder itself: code reading one stays in builder.py (add to these when a test replaces
# another).
REPLACED = {
    "_back_from_second_base", "_close_window", "_collect_in_view", "_drag", "_drop", "_find_now", "_find_scaled",
    "_finish", "_fire_abilities", "_home_loaded", "_opponent_found", "_to_second_base", "_upgrade_walls", "attack",
    "back_to_first_base", "base_centre", "boost_clock_tower", "bubbles", "clock_ready", "collect_elixir_cart",
    "collect_resources", "deploy_stage", "end_battle", "go_to_builder_base", "go_to_home_village", "hero_charges",
    "hero_out", "in_builder_base", "pick_corner", "restore_view", "stage_reset", "start_battle", "troop_count",
    "upgrade_walls", "view_shift"}


@pytest.mark.parametrize("path", PARTS, ids=lambda p: p.stem)
def test_a_part_reads_no_name_replaced_on_the_builder_module(path):
    read = {n.id for n in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    assert not read & REPLACED, f"builder.{read & REPLACED} replaced in a test wouldn't reach {path.name}"


def test_every_name_replaced_is_still_on_the_builder_module():
    assert not [name for name in REPLACED if not hasattr(builder, name)]


def test_cart_tags_clamps_offscreen_bounds_and_close_window_and_helpers_scope_regions():
    from types import SimpleNamespace
    import numpy as np

    from farmbot.builderparts import collecting
    from farmbot.geometry import Rect
    from farmbot.tasks import helpers

    screen = np.zeros((920, 1177, 3), dtype=np.uint8)
    # Paint red inside screen to confirm negative y2 does not wrap around via Python slice indexing.
    screen[100:800, 700:900] = (0, 0, 255)
    stub = SimpleNamespace(find_all=lambda *a, **kw: [])
    assert collecting._cart_tags(stub, screen, (770, -120, 850, -40), full_only=True) == []
    assert collecting._cart_tags(stub, screen, (770, -132, 850, -52), full_only=True) == []
    assert collecting._cart_tags(stub, screen, (1250, 100, 1320, 180), full_only=True) == []

    seen_regions = []
    close_game = SimpleNamespace(
        screen=screen,
        has=lambda name: True,
        refresh=lambda: screen,
        wait=lambda s: None,
        click=lambda name, region=None: seen_regions.append(region) or True,
    )
    assert collecting._close_window(close_game, look=False) is True
    assert len(seen_regions) == 1 and isinstance(seen_regions[0], Rect)
    assert seen_regions[0].x >= 1177 // 2 - 2 and seen_regions[0].y == 0 and seen_regions[0].h <= 920 // 2

    helper_regions = []

    def fake_find_all(name, region=None):
        if name == helpers.T.HELPER_AVAILABLE:
            return [SimpleNamespace(x=200, y=300)]
        helper_regions.append(region)
        return [SimpleNamespace(x=270, y=302)]

    helper_game = SimpleNamespace(size=(1177, 920), find_all=fake_find_all)
    assert helpers.idle_bubble(helper_game, helpers.APPRENTICE) is not None
    assert len(helper_regions) == 1 and isinstance(helper_regions[0], Rect)
    assert helper_regions[0].w < 300 and helper_regions[0].h < 250


def test_builderparts_bounds_scaled_hero_health_drag_sign_and_end_battle_guard(monkeypatch):
    from types import SimpleNamespace
    import numpy as np

    from farmbot.builderparts import battle, cards, heroes, view, walls
    from farmbot.config import BuilderConfig

    # 800-high screen with default card_y=830 must not crash card_state or hero_health.
    short = np.zeros((800, 1422, 3), dtype=np.uint8)
    cfg = BuilderConfig()
    assert cards.card_state(short, 200, cfg) == "empty"
    assert cards.troop_count(short, cards.Slot(1, 20), cfg, None) == 1  # clamped x<30 no longer crashes cvtColor
    assert cards.troop_count(short, cards.Slot(1, 20), BuilderConfig(card_y=900), None) is None
    assert heroes.hero_health(short, cfg) is None

    # Shifted phone hero_x=315: green health bar above hero_x must be detected.
    phone = np.zeros((920, 1400, 3), dtype=np.uint8)
    phone_cfg = BuilderConfig(hero_x=315, card_y=683)
    phone[673:723, 285:345] = (40, 180, 200)  # non-grey card portrait
    phone[640:648, 280:316] = (0, 240, 0)  # 36px green bar starting at bar_left=280 (half of 72)
    hp = heroes.hero_health(phone, phone_cfg)
    assert hp is not None and 0.4 <= hp <= 0.6

    # choose_hero closes picker when _open_picker returns [].
    closed = []
    monkeypatch.setattr(heroes, "current_hero", lambda *a: "machine")
    monkeypatch.setattr(heroes, "_hero_art", lambda *a: [np.zeros((10, 10), dtype=np.uint8)])
    monkeypatch.setattr(heroes, "_open_picker", lambda *a: [])
    monkeypatch.setattr(heroes, "_close_picker", lambda *a: closed.append(1))
    dummy_game = SimpleNamespace(refresh=lambda: phone)
    assert heroes.choose_hero(dummy_game, cfg, "copter") is False and closed == [1]

    # _drag() with negative dx in (-80, 0) keeps every swipe >= 80px and preserves net dx.
    swipes = []
    drag_game = SimpleNamespace(
        swipe=lambda x1, y1, x2, y2, ms: swipes.append((x2 - x1, y2 - y1)),
        wait=lambda s: None,
    )
    view._drag(drag_game, 500, 400, -50, 0)
    assert len(swipes) == 2 and all(np.hypot(dx, dy) >= view.VIEW_LEAST_DRAG for dx, dy in swipes)
    assert sum(dx for dx, _ in swipes) == -50

    # _green_button / _is_green survive negative or out-of-bounds slices.
    assert walls._green_button(short, (-200, 900, 100, 1200)) is None
    assert walls._is_green(short, SimpleNamespace(x=-50, y=-50, w=20, h=20)) is False

    # end_battle guards missing T.BB_RETURN_HOME.
    eb_game = SimpleNamespace(
        size=(1177, 920),
        has=lambda name: name == battle.T.END_BATTLE,
        click=lambda *a, **kw: True,
        wait=lambda s: None,
        wait_for=lambda *a, **kw: (_ for _ in ()).throw(AssertionError("should not wait_for missing template")),
    )
    assert battle.end_battle(eb_game) is False
