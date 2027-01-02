"""Finding the cheapest wall in the Build list by scrolling (the builder
base's list, which isn't sorted): the last of the block of "Wall x N" rows."""
import numpy as np

from farmbot.game import T
from farmbot.tasks import village
from farmbot.vision import Match

W, H = 1200, 920
ROW = 82  # px between rows (ROW_PITCH x the "Wall x" text's height)
TEXT_H = 20


class FakeList:
    """A Build list of ``rows`` ("wall" or "other") in the right-hand panel,
    scrolled by swipes until its end."""

    def __init__(self, rows, top=80):
        self.rows, self.top, self.offset = rows, top, 0
        self.bottom = H - 110
        self.max_offset = max(0, top + len(rows) * ROW - self.bottom)
        self.size = (W, H)
        self.screen = self._draw()
        self.clock_now = 0.0

    def _row_y(self, i):
        return self.top + i * ROW + 20 - self.offset

    def _draw(self):
        screen = np.zeros((H, W, 3), np.uint8)
        for i, kind in enumerate(self.rows):
            y = self._row_y(i)
            if 0 <= y < H - 10:
                screen[y:y + 10, W - 340:W - 20] = (200, 50, 50) if kind == "wall" else (50, 200, 50)
                screen[y:y + 10, W - 340 + (i * 37) % 300:W - 330 + (i * 37) % 300] = 255  # each row looks different
        return screen

    # The Game calls find_wall_entry makes.
    def refresh(self):
        self.screen = self._draw()
        return self.screen

    def find_all(self, name, *a, **k):
        assert name == T.WALL_SUGGESTION
        return [Match(name, W - 250, self._row_y(i), 1.0, 80, TEXT_H) for i, kind in enumerate(self.rows)
                if kind == "wall" and 60 <= self._row_y(i) <= self.bottom]

    def wait(self, *a, **k):
        self.clock_now += 0.5

    def clock(self):
        return self.clock_now

    def swipe(self, x1, y1, x2, y2, duration_ms=500):
        self.offset = min(self.max_offset, max(0, self.offset + (y1 - y2)))


def row(game, match):
    return next(i for i in range(len(game.rows)) if game._row_y(i) == match.y)


def test_the_last_wall_of_a_block_mid_list_is_found():
    game = FakeList(["other"] * 12 + ["wall"] * 4 + ["other"] * 6)
    entry = village.find_wall_entry(game)
    assert entry is not None and row(game, entry) == 15


def test_the_cheapest_wall_as_the_lists_last_row_is_found():
    # Builder base: the walls end the list, so no other row shows under them.
    game = FakeList(["other"] * 12 + ["wall"] * 4)
    entry = village.find_wall_entry(game)
    assert entry is not None and row(game, entry) == 15


def test_a_list_without_walls_gives_none():
    game = FakeList(["other"] * 20)
    assert village.find_wall_entry(game) is None


def test_wall_cost_kind_clamps_top_edge_and_inspect_draws_castle_card(monkeypatch):
    from farmbot import armybar, inspect as inspect_mod
    from farmbot.config import Config
    from farmbot.tasks.search import Loot
    from farmbot.vision import TemplateLibrary, Vision

    # Top-edge y=10 with dy=-50 produces y+dy+5 = -35; must not wrap slice to bottom of screen.
    gold_screen = np.full((200, 200, 3), (0, 220, 255), np.uint8)
    assert village.cost_kind(gold_screen, 50, 10) is None

    screen = np.zeros((200, 300, 3), np.uint8)
    cfg = Config()
    cfg.redline.enabled = cfg.zone.enabled = False
    monkeypatch.setattr(inspect_mod, "read_loot", lambda *_a: Loot(100_000, 100_000, 1000))
    monkeypatch.setattr(armybar, "find_cards",
                        lambda *_a: [armybar.Card(left=10, top=120, right=60, bottom=180, kind="castle", saturation=100.0)])
    lines, overlay = inspect_mod.describe(screen, cfg, Vision(TemplateLibrary("templates")))
    assert any("castle" in line for line in lines) and overlay.shape == screen.shape
