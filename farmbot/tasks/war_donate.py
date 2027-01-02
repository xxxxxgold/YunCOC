"""Filling the clan's war bases (their war Clan Castles) on preparation day.

From the home village the war button opens the war; on preparation day it
shows the clan's own map. A tapped base's panel says what's in its war Clan
Castle ("15/55", a bar, and a card for each kind of unit with how many), has
a Donate button (Request on the account's own base), and arrows that step
through every base. Donate opens the same window as in clan chat, troops
only, elsewhere on the screen (``WAR``); it stays open while the arrows step
on, so the whole clan is gone through in one pass, from the first base down.

Each base gets the army picked for it (``war.donate_army``, or the one for
its castle's room, ``war.donate_presets``), one entry after another, less
what's in it already, whoever gave it: with an Ice Golem, a Furnace, an Ice
Golem and Archers picked, a base holding an Ice Golem gets the Furnace, one
more Ice Golem, and Archers in the room left. What doesn't fit is passed
over. Full bases aren't opened.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import cv2
import numpy as np

from farmbot.castle import parse_entry
from farmbot.config import WarConfig
from farmbot.game import Game, T
from farmbot.geometry import Rect
from farmbot.tasks import donate, war
from farmbot.text import TextStyle, segment
from farmbot.units import BY_NAME

log = logging.getLogger(__name__)

# The donate window over the war map, in bot coordinates with its title at 212.
WAR = donate.Layout(title_y=212, troop_rows=((298, 410), (418, 530)), panel_x=(205, 972), gap=(181, 191, 198),
                    counters=((850, 266, 124, 28),))  # "Donate Reinforcements: 1/60" (units given by this account)

# On a base's panel.
FILL_TEXT = Rect(495, 732, 50, 26)  # "15/55"
FILL_BAR = Rect(549, 741, 117, 9)  # the bar right of it: green as far as it's full
FILL_STYLES = (TextStyle(), TextStyle(min_value=170, min_area=4))
READ = 0.65  # a character's likeness to be taken as read
ROOMS = range(10, 101, 5)  # a Clan Castle's troop space
SLOTS = Rect(340, 780, 495, 112)  # the cards of what's inside
SLOT_W = (72, 90)  # px: a card's width
SLOT_HEAD = 20  # px: the coloured strip at a card's top, with its "x2"
SLOT_EDGE = 4  # px of it at its foot, under the text: all in colour
SAME_SLOT = 0.6  # picture likeness to name a card

DONATE_AREA = Rect(330, 720, 180, 55)  # where the panel's Donate button is
MAP_SPOT = (596, 602)  # bare map between the donate window and the panel: a tap there closes both
OPEN_TIMEOUT = 3  # s for the donate window to open
OPEN_POLL = 0.2
CLOSE_WAIT = 0.8
GREEN = 60  # mean saturation of a Donate button that can be tapped at least (grey: next to none)
MOST_REOPENED = 5  # times a panel that closed is opened again in one visit


@dataclass(frozen=True)
class Fill:
    """What a war base's Clan Castle holds, in housing space."""

    given: int
    room: int

    @property
    def full(self) -> bool:
        return self.given >= self.room


class NotPreparationDay(Exception):
    """The war isn't on its preparation day: nothing can be donated."""


class NotInWar(Exception):
    """It's preparation day, but this account isn't in the war (the game lets
    it watch only): nothing to donate to until the next one."""


# -- a base's panel ----------------------------------------------------------
REF_WIDTH = 1177


def _dx(width: int) -> int:
    """Horizontal shift of centered war panels/windows on displays wider than 4:3."""
    return max(0, (width - REF_WIDTH) // 2)


def _shift_rect(r: Rect, dx: int) -> Rect:
    return Rect(r.x + dx, r.y, r.w, r.h) if dx else r


def _war_layout(width: int) -> donate.Layout:
    dx = _dx(width)
    if not dx:
        return WAR
    return donate.Layout(
        title_y=WAR.title_y,
        troop_rows=WAR.troop_rows,
        panel_x=(WAR.panel_x[0] + dx, WAR.panel_x[1] + dx),
        gap=WAR.gap,
        counters=tuple((x + dx, y, w, h) for x, y, w, h in WAR.counters),
    )


def _has(game: Game, name: str) -> bool:
    has = getattr(game, "has", None)
    return True if has is None else bool(has(name))


def bar_share(screen: np.ndarray) -> float:
    """How far the panel's bar is green, 0 to 1."""
    h, w = screen.shape[:2]
    r = _shift_rect(FILL_BAR, _dx(w))
    y0, y1 = max(0, r.y), min(h, r.y + r.h)
    x0, x1 = max(0, r.x), min(w, r.x + r.w)
    if y1 <= y0 or x1 <= x0:
        return 0.0
    hsv = cv2.cvtColor(screen[y0:y1, x0:x1], cv2.COLOR_BGR2HSV)
    green = (hsv[..., 0] >= 30) & (hsv[..., 0] <= 80) & (hsv[..., 1] > 130) & (hsv[..., 2] > 90)
    return float((green.mean(axis=0) > 0.5).mean())


def read_fill(game: Game, screen: np.ndarray) -> Fill | None:
    """The base's "15/55", or ``None`` if its room can't be read. What's
    given is taken from the bar where the text's digits aren't sure."""
    try:
        digits, slash = game.vision.font("fonts/army"), game.vision.font(donate.ROOM_FONT)
    except (FileNotFoundError, ValueError):
        return None
    fill_rect = _shift_rect(FILL_TEXT, _dx(screen.shape[1]))
    for style in FILL_STYLES:
        read = []
        for piece in segment(screen, fill_rect, style):
            name, score = slash.classify(piece)
            if name != "slash":  # (its font hasn't every digit)
                name, score = max((name, score), digits.classify(piece), key=lambda r: r[1])
            read.append((name if score >= READ else "?"))
        if read.count("slash") != 1:
            continue
        at = read.index("slash")
        given, room = "".join(read[:at]), "".join(read[at + 1:])
        if not room.isdigit() or int(room) not in ROOMS:
            continue
        by_bar = round(bar_share(screen) * int(room))
        # (the two agree to a few px of the bar; a misread digit doesn't)
        if given.isdigit() and abs(int(given) - by_bar) <= 3:
            by_bar = int(given)
        return Fill(by_bar, int(room))
    return None


def _slots(screen: np.ndarray) -> list[tuple[int, int]]:
    """Left and right edge of each card of what's inside: under its coloured
    strip (blue, or red for a super troop); an empty place is a dashed line."""
    h, w = screen.shape[:2]
    r = _shift_rect(SLOTS, _dx(w))
    y0, y1 = max(0, r.y + SLOT_HEAD - SLOT_EDGE), min(h, r.y + SLOT_HEAD)
    x0, x1 = max(0, r.x), min(w, r.x + r.w)
    if y1 <= y0 or x1 <= x0:
        return []
    strip = cv2.cvtColor(screen[y0:y1, x0:x1], cv2.COLOR_BGR2HSV)
    out, start = [], None
    for x, lit in enumerate(np.append((strip[..., 1] > 110).mean(axis=0) > 0.5, False)):
        if lit and start is None:
            start = x
        elif not lit and start is not None:
            if SLOT_W[0] <= x - start <= SLOT_W[1]:
                out.append((x0 + start, x0 + x))
            start = None
    return out


def inside(game: Game, screen: np.ndarray, pictures: Sequence[tuple[str, np.ndarray]],
           *, resize_cache: dict[tuple[int, int, int], np.ndarray] | None = None) -> dict[str, int]:
    """The units in the base's castle and how many of each, whoever gave
    them, as far as their cards can be told."""
    try:
        font = game.vision.font("fonts/army")
    except (FileNotFoundError, ValueError):
        return {}
    troops = [(n, p) for n, p in pictures if n not in BY_NAME or BY_NAME[n].kind == "troop"]
    resized_cache: dict[tuple[int, int, int], np.ndarray] = resize_cache if resize_cache is not None else {}
    out: dict[str, int] = {}
    h, w = screen.shape[:2]
    y0, y1 = max(0, SLOTS.y + SLOT_HEAD), min(h, SLOTS.y + SLOTS.h)
    if y1 <= y0:
        return {}
    for left, right in _slots(screen):
        if right <= left or left < 0 or right > w:
            continue
        card = cv2.cvtColor(screen[y0:y1, left:right], cv2.COLOR_BGR2GRAY)
        name = _name_slot(card, troops, resized_cache)
        if name is None:
            continue
        head = segment(screen, Rect(left, SLOTS.y, right - left, SLOT_HEAD + 2))
        read = [font.classify(piece) for piece in head[1:]]  # (the first is the "x")
        count = "".join(char for char, score in read if score >= READ)
        out[name] = out.get(name, 0) + (int(count) if count.isdigit() and len(count) == len(read) else 1)
    return out


def _name_slot(card: np.ndarray, pictures: Sequence[tuple[str, np.ndarray]],
               cache: dict[tuple[int, int, int], np.ndarray] | None = None) -> str | None:
    best, best_score = None, SAME_SLOT
    for name, picture in pictures:
        pid = id(picture)
        for scale in (0.84, 0.9, 0.96, 1.0):
            w = int(card.shape[1] * scale)
            h = int(picture.shape[0] * w / picture.shape[1])
            if w <= 0 or h <= 0 or h > card.shape[0] or w > card.shape[1]:
                continue
            key = (pid, w, h)
            tpl = cache.get(key) if cache is not None else None
            if tpl is None:
                tpl = cv2.resize(picture, (w, h))
                if cache is not None:
                    cache[key] = tpl
            score = float(cv2.matchTemplate(card, tpl, cv2.TM_CCOEFF_NORMED).max())
            if score > best_score:
                best, best_score = name, score
    return best


# -- what to give ------------------------------------------------------------
Army = list[tuple[str, int | None]]  # units and counts (None: as many as fit), in the order given


def army_for(cfg: WarConfig, room: int | None) -> Army:
    """The army picked for a base with ``room`` troop space (``None``: not read)."""
    entries = cfg.donate_army
    if cfg.donate_by == "room" and room is not None:
        entries = cfg.donate_presets.get(str(room), entries)
    return [entry for entry in map(parse_entry, entries) if entry and BY_NAME[entry[0]].kind == "troop"]


def still_wanted(army: Army, has: dict[str, int]) -> Army:
    """``army`` less what the base holds already, the first entries first."""
    left, out = dict(has), []
    for name, n in army:
        if n is not None:
            there = min(n, left.get(name, 0))
            left[name] = left.get(name, 0) - there
            n -= there
        if n != 0:
            out.append((name, n))
    return out


# -- the map -----------------------------------------------------------------
def donate_button(game: Game):
    """The panel's Donate button, or None (the account's own base has
    Request there)."""
    if not _has(game, T.WAR_DONATE):
        return None
    size = getattr(game, "size", None)
    dx = _dx(size[0]) if isinstance(size, tuple) and len(size) == 2 else 0
    area = Rect((DONATE_AREA.x + dx) & ~1, DONATE_AREA.y, DONATE_AREA.w, DONATE_AREA.h) if dx else DONATE_AREA
    return game.find(T.WAR_DONATE, region=game.region(area))


def can_donate(screen: np.ndarray, button) -> bool:
    """Whether the Donate button is green (grey: the base is full, or this
    account can't give to it)."""
    h, w = screen.shape[:2]
    y0, y1 = max(0, button.y - 12), min(h, button.y + 12)
    x0, x1 = max(0, button.x - 60), min(w, button.x + 60)
    if y1 <= y0 or x1 <= x0:
        return False
    patch = screen[y0:y1, x0:x1]
    return float(cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)[..., 1].mean()) > GREEN


def _window_open(game: Game) -> bool:
    return _has(game, T.DONATE_WINDOW) and game.find(T.DONATE_WINDOW) is not None


def _open_window(game: Game) -> bool:
    """The donate window of the base whose panel shows."""
    if _window_open(game):
        return True
    button = donate_button(game)
    if button is None or not _has(game, T.DONATE_WINDOW):
        return False
    game.tap_match(button)
    game.screen = None
    return bool(game.wait_for(T.DONATE_WINDOW, timeout=OPEN_TIMEOUT, interval=OPEN_POLL))


def show_home_map(game: Game) -> None:
    """The clan's own side of the map."""
    if not (_has(game, T.WAR_TO_HOME) and _has(game, T.WAR_TO_ENEMY)):
        return
    if game.best_score(T.WAR_TO_HOME) > game.best_score(T.WAR_TO_ENEMY) and game.click(T.WAR_TO_HOME):
        game.wait(war.MAP_SWITCH_WAIT, exact=True)
        game.refresh()


def _nothing_fits(game: Game, pictures: Sequence[tuple[str, np.ndarray]], dy: int, name: str,
                  *, shown: Sequence[donate.DonateCard] | None = None, at_start: bool = False) -> bool:
    """Before giving ``name``: its card brought on show if the row was left
    past it (the base before leaves it part way along too). True if every
    card on show is grey: the base is full, or the window closed."""
    size = getattr(game, "size", None)
    layout = _war_layout(size[0]) if isinstance(size, tuple) and len(size) == 2 else WAR

    def cards() -> list[donate.DonateCard]:
        screen = game.refresh()
        return donate.read_cards(screen, layout.troop_rows, pictures, dy, layout)

    if shown is None:
        if not _window_open(game):
            return True
        shown = cards()
    if any(c.name == name for c in shown) and any(c.available for c in shown):
        return False
    if at_start:
        return not any(c.available for c in shown)
    donate._flick_along(game, layout.troop_rows, dy, back=True, win=layout)
    return not any(c.available for c in cards())


_REAL_NOTHING_FITS = _nothing_fits
_REAL_INSIDE = inside


def give(game: Game, cfg: WarConfig, base: int, pictures: Sequence[tuple[str, np.ndarray]],
         dry_run: bool = False, *, resize_cache: dict[tuple[int, int, int], np.ndarray] | None = None) -> int:
    """Fill the base whose panel shows, as far as there's anything to give
    it. Returns the units given."""
    screen = game.screen if game.screen is not None else game.refresh()
    button = donate_button(game)
    if button is None:
        log.info("War base %d: no Donate button (your own base)", base)
        return 0
    fill = read_fill(game, screen)
    if fill is not None and fill.full:
        log.info("War base %d: full (%d/%d)", base, fill.given, fill.room)
        return 0
    if not can_donate(screen, button):
        log.info("War base %d: its Donate button is grey: this account can't give to it", base)
        return 0
    if fill is None or fill.given:
        has = (inside(game, screen, pictures, resize_cache=resize_cache)
               if inside is _REAL_INSIDE else inside(game, screen, pictures))
    else:
        has = {}
    army = army_for(cfg, fill.room if fill else None)
    wanted = still_wanted(army, has)
    holds = (f"{fill.given}/{fill.room}" if fill else "fill not read") + (
        f", holds {', '.join(f'{n} {name}' for name, n in has.items())}" if has else "")
    if not wanted:
        log.info("War base %d: %s: has what's picked already", base, holds)
        return 0
    log.info("War base %d: %s: to give: %s", base, holds, ", ".join(
        name if n is None else f"{n} {name}" for name, n in wanted))
    if dry_run:
        return 0
    was_open = _window_open(game) if callable(getattr(game, "find", None)) else False
    if not _open_window(game):
        log.info("War base %d: its donate window didn't open", base)
        return 0
    layout = _war_layout(screen.shape[1])
    dy = donate.wait_for_cards(game, layout)
    if dy is None:
        return 0
    opening_cards = donate.read_cards(game.screen, layout.troop_rows, pictures, dy, layout)
    if donate.pays_with_gems(game.screen, opening_cards):
        raise war.WarError("the donate window is set to pay with gems: not donating (switch it back to elixir)")
    given = 0
    try:
        # One unit at a time: given together, one whose card comes first in the row would go
        # before one picked ahead of it (the Archers would take the Ice Golems' room).
        for idx, (name, n) in enumerate(wanted):
            if given >= donate.MAX_TAPS:
                break
            if idx == 0 and _nothing_fits is _REAL_NOTHING_FITS:
                empty = _nothing_fits(game, pictures, dy, name, shown=opening_cards, at_start=not was_open)
            else:
                empty = _nothing_fits(game, pictures, dy, name)
            if empty:
                break
            given += donate._give(game, layout.troop_rows, [name], False, pictures, donate.MAX_TAPS - given,
                                  {name: n}, win=layout)
    except donate.Refused as refused:
        given += refused.given
        log.info("War base %d: the game turned a unit down (others filled it, or no more can be given)", base)
    after = read_fill(game, game.refresh())
    if after is not None:
        log.info("War base %d: now %d/%d", base, after.given, after.room)
    return given


_REAL_GIVE = give


def _to_base(game: Game, base: int) -> None:
    """The panel of base ``base``, from the war map however it is: a panel
    opened, stepped to the first base, then down."""
    if not war.open_panel(game):
        raise war.WarError("no base's panel opened on the clan's war map")
    for _ in range(war.MOST_BASES):
        if not war.step(game, war.PREVIOUS):
            break
    war.go_to(game, 1, base)


def donate_to_all(game: Game, cfg: WarConfig, dry_run: bool = False) -> int:
    """Fill every war base of the clan, from the home village and back to
    it. Returns the units given. Raises :class:`NotPreparationDay` when the
    war isn't on it, :class:`NotInWar` when this account isn't in it. ``dry_run``: looks at every base, gives nothing."""
    from farmbot.device import DeviceError, GameNotInstalled
    from farmbot.game import GameNotInFront, Stopped

    if not cfg.donate_army and not (cfg.donate_by == "room" and any(cfg.donate_presets.values())):
        return 0
    if not all(_has(game, name) for name in (T.WAR_PREPARATION_DAY, T.WAR_DONATE, T.DONATE_WINDOW)):
        return 0
    all_pictures = donate._pictures(str(Path(game.vision.library.root) / T.DONATE_ITEM_DIR))
    pictures = [(n, p) for n, p in all_pictures if n not in BY_NAME or BY_NAME[n].kind == "troop"]
    resize_cache: dict[tuple[int, int, int], np.ndarray] = {}
    total = bases = 0
    aborted = False
    try:
        if not war.open_war(game, any_day=True):
            raise war.WarError("the war didn't open")
        if game.find(T.WAR_PREPARATION_DAY) is None:
            log.info("War donations: it isn't preparation day")
            raise NotPreparationDay
        if _has(game, T.WAR_SPECTATOR) and game.find(T.WAR_SPECTATOR) is not None:
            log.info("War donations: this account isn't in the war (War Spectator), and only those in it can donate")
            raise NotInWar
        show_home_map(game)
        _to_base(game, 1)
        reopened = 0
        for base in range(1, war.MOST_BASES + 1):
            given = (give(game, cfg, base, pictures, dry_run, resize_cache=resize_cache)
                     if give is _REAL_GIVE else give(game, cfg, base, pictures, dry_run))
            total += given
            bases += given > 0
            if game.screen is None:
                game.refresh()
            if not war.panel_open(game):
                reopened += 1
                if reopened > MOST_REOPENED:
                    raise war.WarError(f"base {base}'s panel keeps closing")
                log.info("War base %d: its panel closed: opened again", base)
                _to_base(game, base)
            if not war.step(game, war.NEXT):
                break
    except (Stopped, GameNotInFront, DeviceError, GameNotInstalled):
        aborted = True
        raise
    finally:
        stop = getattr(game, "stop_event", None)
        if not aborted and not (stop is not None and stop.is_set()):
            if _window_open(game) or war.panel_open(game):
                size = getattr(game, "size", None)
                dx = _dx(size[0]) if isinstance(size, tuple) and len(size) == 2 else 0
                game.tap(MAP_SPOT[0] + dx, MAP_SPOT[1])
                game.wait(CLOSE_WAIT, exact=True)
            war.leave(game)
    if total:
        log.info("War donations: %d unit(s) to %d base(s)", total, bases)
    return total
