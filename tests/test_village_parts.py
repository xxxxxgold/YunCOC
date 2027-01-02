"""The village chores' parts (farmbot/villageparts), moved out of
farmbot/tasks/village.py: what tests and live test scripts replace on
farmbot.tasks.village still reaches the code that reads it."""

import ast
from pathlib import Path

import pytest

from farmbot.tasks import village

PARTS = sorted(p for p in (Path(__file__).parent.parent / "farmbot" / "villageparts").glob("*.py") if p.stem != "__init__")
# Replaced on farmbot.tasks.village itself: code reading one stays in village.py (add to these when a test replaces
# another).
REPLACED = {
    "OBSTACLE_LOOKS", "REWARD_SCREENS", "WALL_SCREENS", "_keep_reward_screen", "_obstacle_payment",
    "_obstacle_view_offset", "_upgrade_walls", "another_device", "attack_despite_obstructed_layout", "chest_room",
    "clear_gravestones", "clear_popups", "close_ad", "close_all_windows", "close_rate_dialog", "collect_loot_cart",
    "collect_resources", "collect_treasury", "deselect", "free_builders", "in_chest_room", "leave_battle",
    "obstacles_on_map", "open_event_chests", "open_tab", "pick_reward", "recommended_card", "remove_home_obstacle",
    "reward_cards", "set_filter", "upgrade_walls"}


@pytest.mark.parametrize("path", PARTS, ids=lambda p: p.stem)
def test_a_part_reads_no_name_replaced_on_the_village_module(path):
    read = {n.id for n in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    assert not read & REPLACED, f"village.{read & REPLACED} replaced in a test wouldn't reach {path.name}"


def test_every_name_replaced_is_still_on_the_village_module():
    assert not [name for name in REPLACED if not hasattr(village, name)]


def test_cycle45_village_rewards_walls_popups_army_and_ports_guards():
    from types import SimpleNamespace
    import numpy as np

    from farmbot import army, ports
    from farmbot.attackparts import pace
    from farmbot.villageparts import popups, rewards, walls
    from farmbot.vision import Match

    # None screen guards in walls, popups, and pace.
    no_screen = SimpleNamespace(screen=None, has=lambda _n: False, find=lambda _n: Match("c", 50, 50, 1.0, 20, 20))
    assert not walls.price_is_red(no_screen, Match("w", 50, 50, 1.0, 40, 20))
    assert not popups._confirm_is_free(no_screen)
    assert not pace._speed_green(no_screen, Match("s", 50, 50, 1.0, 20, 20))

    # _wait_for_any returns immediately without calling refresh() when no template exists.
    refreshes = 0
    g_empty = SimpleNamespace(has=lambda _n: False, refresh=lambda: (_ for _ in ()).throw(AssertionError("refreshed")))
    assert walls._wait_for_any(g_empty, ("missing_a", "missing_b"), timeout=1.0) is None
    assert refreshes == 0

    # Reward card fast path matches reference mask & recommended_card(frames=...) parity.
    screen = np.full((920, 1600, 3), 30, dtype=np.uint8)
    for x0 in (350, 700, 1050):
        screen[200:580, x0:x0 + 8] = (230, 230, 230)
        screen[200:580, x0 + 210:x0 + 218] = (230, 230, 230)
    # Orange thumb corner at rightmost card top-right.
    screen[200:255, 1155 + 75:1155 + 135] = (10, 140, 255)
    cards, frames = rewards.reward_cards_with_frames(screen, 800, 100)
    assert len(cards) == 3 and frames is not None
    assert cards == rewards.reward_cards(screen, 800, 100)
    assert rewards.recommended_card(screen, cards, 100, frames=frames) == 2
    assert rewards.recommended_card(screen, cards, 100) == 2

    # army._shrink skips 0-housing squads when freeing camp space.
    items = [{"id": 4000196, "count": 5}, {"id": 4000008, "count": 3}]  # unknown-housing squad + 3 Dragons (60)
    shrunk = army._shrink(items, 40, [], "troop")
    assert next(e["count"] for e in shrunk if e["id"] == 4000196) == 5
    assert next(e["count"] for e in shrunk if e["id"] == 4000008) == 2

    # ports.listening_pid skips PID 0 and matches IPv6 listeners.
    sample = (
        "  TCP    0.0.0.0:5555   0.0.0.0:0   LISTENING   0\n"
        "  TCP    [::]:5555      [::]:0      LISTENING   4242\n"
    )
    assert ports.listening_pid(5555, sample) == 4242
