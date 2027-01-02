"""The capital army for each district (Raid Weekend): which troops and
spells the clan has unlocked (read off the army editor), the army that
suits the district best among the ones those allow, and setting it in the
editor before the attack.

Each district's armies are tried in the order below, the best first; an
army this account already raided the district with is judged by the
damage it did there instead (kept in ``<account>.raids.json``)."""

from __future__ import annotations

import json
import logging
import os
import threading
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

log = logging.getLogger(__name__)

FILL = 0  # as many as fit: the editor greys a card once it no longer fits

# Housing space of each troop, and space of each spell (the editor's numbers).
HOUSING = {
    "super_barbarian": 5, "super_giant": 10, "minion_horde": 10, "rocket_balloons": 15, "flying_fortress": 100,
    "power_pekka": 40, "super_dragon": 40, "sneaky_archers": 10, "battle_ram": 5, "super_wizard": 10,
    "skeleton_barrels": 15, "raid_cart": 30, "hog_raiders": 15, "mountain_golem": 160, "inferno_dragon": 15,
    "super_miner": 15,
}
SPELL_SPACE = {"heal": 3, "lightning": 1, "rage": 3, "jump": 1, "frost": 3, "skeleton": 2}


@dataclass(frozen=True)
class Plan:
    """An army: troops and spells, each (card, how many), FILL for "the
    rest of the room". ``core``: the troop it's built round (the first if
    not named): a plan whose core is locked isn't used; other locked units
    are left out."""

    name: str
    troops: tuple[tuple[str, int], ...]
    spells: tuple[tuple[str, int], ...]
    core: str = ""


PLANS = {
    # Super Miners dig under the walls: strong on any district.
    "miners": Plan("miners", (("super_miner", FILL),), (("heal", 1), ("lightning", FILL))),
    # Hog Raiders go for the defences, a Graveyard and Heal keep them going.
    "hogs": Plan("hogs", (("hog_raiders", FILL),), (("skeleton", 1), ("heal", FILL))),
    # A Golem soaks up the damage, Super Wizards behind it clear the buildings.
    # (no Jump: the Golem walks round walls, and the wizards follow it; live
    # 2026-12-20 both Jumps landed where nobody crossed)
    "golem": Plan("golem", (("mountain_golem", 1), ("super_wizard", FILL)), (("frost", 1), ("lightning", FILL))),
    # Super Dragons over the walls, Minions to clean up.
    "dragons": Plan("dragons", (("super_dragon", 4), ("minion_horde", FILL)), (("rage", 1), ("lightning", FILL))),
    # The first troops a clan has: rams and giants ahead of a swarm.
    "ground": Plan("ground", (("super_giant", 2), ("battle_ram", 6), ("sneaky_archers", 6), ("super_barbarian", FILL)),
                   (("rage", 1), ("jump", FILL)), core="super_barbarian"),
}

# The armies to try on each district, the likeliest first. Districts packed
# with defences against the ground suit air and diggers; open ones with
# many air defences suit ground pushes.
DISTRICT_PLANS = {
    "Capital Peak": ("miners", "hogs", "golem", "ground"),
    "Barbarian Camp": ("golem", "miners", "ground", "hogs"),
    "Wizard Valley": ("golem", "dragons", "miners", "hogs", "ground"),  # (its middle is ringed by water: air crosses it)
    "Balloon Lagoon": ("miners", "hogs", "golem", "ground"),
    "Builder's Workshop": ("hogs", "miners", "golem", "ground"),
    "Dragon Cliffs": ("hogs", "golem", "miners", "ground"),
    "Golem Quarry": ("dragons", "golem", "miners", "ground"),
    "Skeleton Park": ("hogs", "miners", "golem", "ground"),
    "Goblin Mines": ("miners", "hogs", "golem", "ground"),
}
# An army not tried yet on a district counts as this much damage, less a
# step for each army ahead of it in the list: one that did worse there is
# passed over for the next.
UNTRIED = 60
UNTRIED_STEP = 10


def usable(plan: Plan, unlocked: set[str]) -> Plan | None:
    """The plan with locked units left out, or None if its core troop is locked."""
    if not plan.troops or (plan.core or plan.troops[0][0]) not in unlocked:
        return None
    troops = tuple(t for t in plan.troops if t[0] in unlocked)
    spells = tuple(s for s in plan.spells if s[0] in unlocked)
    return Plan(plan.name, troops, spells, plan.core)


def choose(district: str, unlocked: set[str], history: dict | None = None) -> Plan | None:
    """The army for a district: of the ones the unlocked units allow, the
    one that did best there (by the account's history), an army
    not tried yet counting by its place in the district's list."""
    order = DISTRICT_PLANS.get(district, tuple(PLANS))
    done = (history or {}).get(district, {})
    best, best_score = None, None
    for rank, name in enumerate(order):
        plan = usable(PLANS[name], unlocked)
        if plan is None:
            continue
        gains = done.get(name)
        score = sum(gains) / len(gains) if gains else UNTRIED - UNTRIED_STEP * rank
        if best_score is None or score > best_score:
            best, best_score = plan, score
    return best


# --- the account's raid history ---------------------------------------------

RESULTS = "share_of_left"  # the file's part that's read: up to 1.15 it kept the points gained, which don't compare


def load_history(path: Path | None) -> dict:
    """The account's results: district -> army -> its last raids there."""
    if path is None:
        return {}
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        results = data.get(RESULTS) if isinstance(data, dict) else None
        if not isinstance(results, dict):
            return {}
        clean: dict[str, dict[str, list[int]]] = {}
        for district, plans in results.items():
            if not isinstance(district, str) or not isinstance(plans, dict):
                continue
            by_plan: dict[str, list[int]] = {}
            for name, gains in plans.items():
                if isinstance(name, str) and isinstance(gains, list):
                    vals = [int(v) for v in gains if isinstance(v, (int, float)) and not isinstance(v, bool)]
                    if vals:
                        by_plan[name] = vals
            if by_plan:
                clean[district] = by_plan
        return clean
    except (OSError, ValueError):
        return {}


def share_of_left(before: int, after: int) -> int | None:
    """How much of what still stood a raid destroyed, in %: finishing a
    district from 85% is all there was to do (100), not 15. None with
    nothing left to destroy."""
    if before >= 100:
        return None
    return round(100 * max(after - before, 0) / (100 - before))


def note_result(path: Path | None, district: str, plan: str, gained: int) -> None:
    """Keeps how well an army did on a district (:func:`share_of_left`; its
    last 5 raids there)."""
    if path is None:
        return
    target = Path(path)
    history = load_history(target)
    gains = history.setdefault(district, {}).setdefault(plan, [])
    gains.append(int(gained))
    del gains[:-5]
    tmp = target.with_name(f".{target.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps({RESULTS: history}, indent=1), encoding="utf-8")
        os.replace(tmp, target)
    except OSError as e:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        log.warning("Clan Capital: couldn't keep the raid result (%s)", e)


# --- reading the editor -----------------------------------------------------

GRID = (490, 830)  # the editor's card grid, top to bottom
CARD_SURE = 0.9  # a card picture's likeness in the grid (its own card ~1.0, others under 0.8)
# Mean saturation of a card in colour: 40-130 (Frost, the palest, ~40);
# a locked one, or one that no longer fits, is fully grey (0).
UNLOCKED_COLOUR = 15


def find_cards(screen: np.ndarray, cards: dict[str, np.ndarray]) -> dict[str, tuple[int, int]]:
    """Where each card is in the editor's grid (its picture's middle)."""
    top, bottom = GRID
    slice_ = screen[top:bottom]
    if slice_.size == 0:
        return {}
    grid = cv2.cvtColor(slice_, cv2.COLOR_BGR2GRAY) if slice_.ndim == 3 else slice_
    found = {}
    for name, image in cards.items():
        picture = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
        if picture.shape[0] > grid.shape[0] or picture.shape[1] > grid.shape[1]:
            continue
        scores = cv2.matchTemplate(grid, picture, cv2.TM_CCOEFF_NORMED)
        _, best, _, at = cv2.minMaxLoc(scores)
        if best >= CARD_SURE:
            found[name] = (at[0] + picture.shape[1] // 2, top + at[1] + picture.shape[0] // 2)
    return found


def in_colour(screen: np.ndarray, at: tuple[int, int], half: int = 30) -> bool:
    """Whether the card at a place is in colour (unlocked, and still fits)."""
    x, y = at
    box = screen[max(0, y - half):max(0, y + half), max(0, x - half):max(0, x + half)]
    if box.size == 0 or box.ndim != 3:
        return False
    return float(cv2.cvtColor(box, cv2.COLOR_BGR2HSV)[..., 1].mean()) >= UNLOCKED_COLOUR


# --- setting it in the editor -----------------------------------------------

PAGE_SWIPE = ((1030, 690), (205, 690))  # right to left: the editor's second page (the rest of the troops, the spells)
SWIPE_MS = 1200
SETTLE = 1.0  # s after a tap that changes the window, or a swipe
TAP_GAP = 0.25  # s between taps on a card
FILL_BATCH = 4  # taps on a "fill" card before looking whether it greyed
FILL_MOST = 60  # taps at most on one card
WINDOW_TIMEOUT = 5.0


def _page(game, forward: bool) -> None:
    (x1, y1), (x2, y2) = PAGE_SWIPE
    size = getattr(game, "size", None)
    dx = max(0, (size[0] - 1177) // 2) if isinstance(size, tuple) and len(size) == 2 and size[0] > 1177 else 0
    x1, x2 = x1 + dx, x2 + dx
    if forward:
        game.swipe(x1, y1, x2, y2, SWIPE_MS)
    else:
        game.swipe(x2, y2, x1, y1, SWIPE_MS)
    game.wait(SETTLE)


def _gray_cards(cards: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    return {n: cv2.cvtColor(im, cv2.COLOR_BGR2GRAY) if im.ndim == 3 else im for n, im in cards.items()}


def _read_unlocked_pages(game, cards: dict[str, np.ndarray]) -> tuple[set[str], list[dict[str, tuple[int, int]]], int]:
    """Read both editor pages once, returning ``(unlocked, [page0, page1], current_page)``."""
    gray = _gray_cards(cards)
    unlocked: set[str] = set()
    pages: list[dict[str, tuple[int, int]]] = []
    for idx in range(2):
        screen = game.refresh()
        found = find_cards(screen, gray)
        pages.append(found)
        unlocked |= {n for n, at in found.items() if in_colour(screen, at)}
        if idx == 0:
            _page(game, True)
    return unlocked, pages, 1


def read_unlocked(game, cards: dict[str, np.ndarray]) -> set[str]:
    """The units in colour on both of the editor's pages: with the army
    emptied, every unit the clan has unlocked (and that fits). Ends on the
    first page."""
    unlocked, _, _ = _read_unlocked_pages(game, cards)
    _page(game, False)
    return unlocked


def _locate(game, name: str, cards: dict[str, np.ndarray], forward: list[bool]) -> tuple[int, int] | None:
    """Where a card is, turning to the other page when it's not on this one."""
    for _ in range(2):
        at = find_cards(game.refresh(), {name: cards[name]}).get(name)
        if at is not None:
            return at
        _page(game, forward[0])
        forward[0] = not forward[0]
    return None


def _add(game, at: tuple[int, int], count: int, *, fresh: bool = False) -> int:
    """Taps a card ``count`` times, or (FILL) until it greys; returns the taps."""
    if count:
        for _ in range(count):
            game.tap(*at)
            game.wait(TAP_GAP)
        return count
    taps = 0
    while taps < FILL_MOST:
        screen = game.screen if (fresh and taps == 0 and getattr(game, "screen", None) is not None) else game.refresh()
        if not in_colour(screen, at):
            break
        for _ in range(FILL_BATCH):
            game.tap(*at)
            game.wait(TAP_GAP)
        taps += FILL_BATCH
        game.wait(SETTLE / 2)
    return taps


def fill(game, plan: Plan, cards: dict[str, np.ndarray], *,
         known_pages: list[dict[str, tuple[int, int]]] | None = None, page_idx: int = 0) -> bool:
    """Puts the plan's units in the (emptied) editor, the troops first.
    False if a card couldn't be found."""
    needed = {name: cards[name] for name, _ in plan.troops + plan.spells if name in cards}
    gray = _gray_cards(needed)
    forward = [page_idx == 0]
    page_cards: dict[str, tuple[int, int]] | None = known_pages[page_idx] if known_pages else None
    cur_page = page_idx
    screen_fresh = known_pages is not None and getattr(game, "screen", None) is not None
    for name, count in plan.troops + plan.spells:
        if name not in gray:
            log.warning("Clan Capital: %s not found in the army editor", name.replace("_", " "))
            return False
        at = None
        for _ in range(2):
            if page_cards is None:
                page_cards = find_cards(game.refresh(), gray)
                screen_fresh = True
            at = page_cards.get(name)
            if at is not None:
                break
            _page(game, forward[0])
            forward[0] = not forward[0]
            cur_page = 1 - cur_page
            page_cards = known_pages[cur_page] if known_pages else None
            screen_fresh = False
        if at is None:
            log.warning("Clan Capital: %s not found in the army editor", name.replace("_", " "))
            return False
        _add(game, at, count, fresh=screen_fresh)
        screen_fresh = (count == FILL)
    return True


def set_army(game, district: str, cards: dict[str, np.ndarray], history: dict | None, T) -> Plan | None:
    """In the Attack Now window: opens Edit army, empties it, reads what's
    unlocked, puts in the army that suits the district, and saves it.
    Returns the plan, or None (the army left as it was) if anything
    didn't go as expected."""
    from farmbot.device import DeviceError, GameNotInstalled, GaveUp
    from farmbot.game import GameNotInFront, Stopped

    if not game.click_when_visible(T.CAPITAL_EDIT_ARMY, timeout=WINDOW_TIMEOUT):
        log.info("Clan Capital: no Edit army button; attacking with the army as it is")
        return None
    if not game.wait_for(T.CAPITAL_ARMY_EDITOR, timeout=WINDOW_TIMEOUT):
        log.warning("Clan Capital: the army editor didn't open; attacking with the army as it is")
        return None
    saved = False
    aborted = False
    try:
        if not game.click(T.CAPITAL_ARMY_TRASH):
            return None
        game.wait(SETTLE)
        unlocked, pages, page_idx = _read_unlocked_pages(game, cards)
        plan = choose(district, unlocked, history)
        if plan is None:
            log.warning("Clan Capital: none of the armies fits the units unlocked (%s)", ", ".join(sorted(unlocked)))
            return None
        log.info("Clan Capital: %s: the %s army (%s)", district, plan.name,
                 ", ".join(n.replace("_", " ") + (f" x{c}" if c else "") for n, c in plan.troops + plan.spells))
        if not fill(game, plan, cards, known_pages=pages, page_idx=page_idx):
            return None
        steps = plan.troops + plan.spells
        if not steps or steps[-1][1] != FILL:
            game.refresh()
        if not game.click(T.CAPITAL_ARMY_SAVE):
            return None
        saved = True
        game.wait(SETTLE)
        return plan
    except (Stopped, GameNotInFront, DeviceError, GameNotInstalled, GaveUp):
        aborted = True
        raise
    finally:
        stop = getattr(game, "stop_event", None)
        if not saved and not aborted and not (stop is not None and stop.is_set()) and game.has(T.CAPITAL_ARMY_CANCEL):
            game.refresh()
            if game.click(T.CAPITAL_ARMY_CANCEL):  # the army as it was
                game.wait(SETTLE)
