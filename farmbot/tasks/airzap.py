"""Lightning on the Air Defenses, before the army goes in.

How many Lightnings one takes depends on its level and the spell's, and
neither can be read. So the first few go together, then one at a time, and
after each the bot looks whether the Air Defense still stands: gone, the
next one's turn, the nearest to the push first. In a war or ranked battle
with an air army; when farming, with attack.zap_air_defenses on."""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field

import cv2
import numpy as np

from farmbot import armybar, plan
from farmbot.attackparts import zapspot
from farmbot.config import Config
from farmbot.game import Game, T
from farmbot.geometry import Point
from farmbot.tasks import attack, darkrun

log = logging.getLogger(__name__)

FIRST = 3  # Lightnings on one before the first look (none falls to fewer at a level where Lightning is worth bringing)
MOST_ON_ONE = 8  # ...and at most: standing still, it's passed over
STANDS = 0.45  # likeness at its spot while it stands, whichever way its launcher points (189 on 85 kept bases:
# 99% at least this by a picture other than the one it was found by; 4% of other spots)
SLACK = 10  # px round its spot the look searches
FIRST_WAIT = 2.8  # s after the initial 3-bolt burst (extra 0.3s for stacked smoke/flash to clear)
SCORE_KEEP = 0.72  # template score must keep at least this share of its pre-zap score (blocks wall/rubble false hits)
BORDER_SCORE = 0.85  # below this share triggers a 0.5s confirmation re-check instead of blindly casting again
SELF_KEEP = 0.50  # core building patch similarity floor vs pre-zap screenshot (rubble drops below this)
BORDER_SELF = 0.65  # borderline core similarity: re-check after 0.5s (or reject if pixel MAD is rubble-high)
CORE_MAD_MAX = 24.0  # mean RGB diff above which a borderline core is scorched rubble (live: alive <=16, rubble >=31)
CORE_SHIFT = 1  # +-1 px tolerance: camera does not drift 4px during pre-army zapping (wider lets rubble slide onto grass)
CORE_STD_MIN = 10.0  # ignore flat/synthetic blank screens when capturing pre-zap baselines


@dataclass(frozen=True)
class _Baseline:
    """Pre-zap snapshot of one Air Defense: its template score and lower-core image patch."""
    score: float
    core: np.ndarray
    box: tuple[int, int, int, int]  # (top, left, h, w) of core on screen


@dataclass
class Struck:
    """What :func:`zap` did."""
    zapped: darkrun.Zapped = field(default_factory=darkrun.Zapped)
    gone: list[Point] = field(default_factory=list)  # the Air Defenses destroyed


def _template_score(game: Game, at: Point) -> float:
    """Best Air Defense template likeness near ``at`` on ``game.screen``."""
    screen = game.screen
    if screen is None or not game.has(T.AIR_DEFENSE):
        return 0.0
    x, y = at
    h, w = screen.shape[:2]
    best = 0.0
    for _, picture in game.vision.library.get(T.AIR_DEFENSE):
        ph, pw = picture.shape[:2]
        top, left = max(0, y - ph // 2 - SLACK), max(0, x - pw // 2 - SLACK)
        around = screen[top:min(h, y + ph // 2 + SLACK), left:min(w, x + pw // 2 + SLACK)]
        if around.shape[0] >= ph and around.shape[1] >= pw:
            score = float(cv2.matchTemplate(around, picture, cv2.TM_CCOEFF_NORMED).max())
            if score > best:
                best = score
    return best


def _capture_baseline(game: Game, at: Point) -> _Baseline | None:
    """Capture pre-zap score and lower-core patch (excluding top HP bar area) if real texture exists."""
    screen = game.screen
    if screen is None or screen.ndim < 2 or not game.has(T.AIR_DEFENSE):
        return None
    pics = game.vision.library.get(T.AIR_DEFENSE)
    if not pics:
        return None
    ph, pw = pics[0][1].shape[:2]
    h, w = screen.shape[:2]
    x, y = at
    # Crop lower 75% of the building around ``at`` so an appearing HP bar on top never looks like rubble.
    ch = max(16, round(ph * 0.72))
    cw = max(16, round(pw * 0.80))
    top = max(0, min(h - ch, y - round(ph * 0.22)))
    left = max(0, min(w - cw, x - cw // 2))
    core = screen[top:top + ch, left:left + cw]
    if core.shape[0] < 16 or core.shape[1] < 16 or float(core.std()) < CORE_STD_MIN:
        return None
    score = _template_score(game, at)
    if score < STANDS:
        return None
    return _Baseline(score=score, core=core.copy(), box=(top, left, ch, cw))


def _core_similarity(game: Game, base: _Baseline) -> float:
    """Normalized correlation of the pre-zap building core near its original box (allows +-CORE_SHIFT px)."""
    screen = game.screen
    if screen is None:
        return 0.0
    h, w = screen.shape[:2]
    top, left, ch, cw = base.box
    r_top, r_left = max(0, top - CORE_SHIFT), max(0, left - CORE_SHIFT)
    r_bot, r_right = min(h, top + ch + CORE_SHIFT), min(w, left + cw + CORE_SHIFT)
    around = screen[r_top:r_bot, r_left:r_right]
    if around.shape[0] < ch or around.shape[1] < cw:
        return 0.0
    return float(cv2.matchTemplate(around, base.core, cv2.TM_CCOEFF_NORMED).max())


def _core_mad(game: Game, base: _Baseline) -> float:
    """Smallest mean absolute RGB difference of the pre-zap core within +-CORE_SHIFT px."""
    screen = game.screen
    if screen is None:
        return 255.0
    h, w = screen.shape[:2]
    top, left, ch, cw = base.box
    best = 255.0
    core = base.core.astype(np.int16)
    for dy in range(-CORE_SHIFT, CORE_SHIFT + 1):
        y0 = top + dy
        if y0 < 0 or y0 + ch > h:
            continue
        for dx in range(-CORE_SHIFT, CORE_SHIFT + 1):
            x0 = left + dx
            if x0 < 0 or x0 + cw > w:
                continue
            mad = float(np.abs(screen[y0:y0 + ch, x0:x0 + cw].astype(np.int16) - core).mean())
            if mad < best:
                best = mad
    return best


def aim_point(game: Game, at: Point, cfg: Config) -> Point:
    """Calibrate tap point from template center ``at`` down to the Air Defense's ground base."""
    screen = game.screen
    if screen is None or screen.shape[1] <= 0:
        return at
    drop = zapspot.stands_at("air_defense", at, screen.shape[1])
    return drop if darkrun.aimable(drop, game, cfg) else at


def stands(game: Game, at: Point) -> bool:
    """Whether the Air Defense at ``at`` is still there, on the screen last taken."""
    return _template_score(game, at) >= STANDS


_REAL_STANDS = stands


def _check_standing(game: Game, at: Point, base: _Baseline | None) -> tuple[bool, bool]:
    """Return ``(still_standing, borderline)`` combining template score, pre-zap core similarity and pixel MAD."""
    if stands is _REAL_STANDS:
        cur_score = _template_score(game, at)
        if cur_score < STANDS:
            return False, False
        if base is None:
            return True, False
    else:
        if not stands(game, at):
            return False, False
        if base is None:
            return True, False
        cur_score = _template_score(game, at)
    self_sim = _core_similarity(game, base)
    core_mad = _core_mad(game, base)
    score_floor = max(STANDS, base.score * SCORE_KEEP)
    if self_sim < SELF_KEEP or cur_score < score_floor or (self_sim < 0.80 and core_mad > CORE_MAD_MAX):
        log.debug("Air Defense at %s judged destroyed (score %.2f/%.2f, core %.2f, mad %.1f)",
                  at, cur_score, base.score, self_sim, core_mad)
        return False, False
    borderline = self_sim < BORDER_SELF or cur_score < base.score * BORDER_SCORE
    return True, borderline


def _gone(game: Game, cfg: Config, at: Point, base: _Baseline | None = None) -> bool:
    """Confirm destruction across two looks; also re-check borderline hits after 0.5s so smoke/flash settles."""
    game.refresh()
    alive, borderline = _check_standing(game, at, base)
    if alive and not borderline:
        return False
    attack._wait(game, cfg, 0.5, attack.SETTLE)
    game.refresh()
    alive_again, _ = _check_standing(game, at, base)
    return not alive_again


def in_order(air_defenses: list[Point], front: list[Point]) -> list[Point]:
    """The Air Defenses, the nearest to where the army goes in first."""
    if not front:
        return list(air_defenses)
    middle = plan.middle(front)
    return sorted(air_defenses, key=lambda a: math.dist(a, middle))


def zap(game: Game, cfg: Config, air_defenses: list[Point], front: list[Point], use_all: bool) -> Struck:
    """Lightning on the ``air_defenses`` in turn, until each is gone.
    ``use_all`` (war, ranked): the last ones go even where they're too few
    to destroy it; else they're kept for the next battle. The troop bar is
    back at its start after; a failure ends the Lightnings, not the attack."""
    struck = Struck()
    if not air_defenses:
        log.info("Lightning: no Air Defense found")
        return struck
    struck.zapped = darkrun.lightnings(
        game, cfg, lambda cast: _zap(game, cfg, in_order(air_defenses, front), use_all, cast, struck.gone),
        "the Lightning on the Air Defenses")
    return struck


def _zap(game: Game, cfg: Config, targets: list[Point], use_all: bool, cast: list, gone: list[Point]) -> None:
    game.refresh()  # (the buttons as they are now)
    clear = [at for at in targets if darkrun.aimable(at, game, cfg)]
    if not clear:
        log.info("Lightning: the Air Defenses found are under a button or at the screen's edge")
        return
    card = darkrun._lightning_card(game, cfg)
    if card is None:
        log.info("Lightning: none in the army for the Air Defenses")
        return
    # (read once: the card, once selected, isn't found by its frame)
    count = attack.read_count(game, card, cfg)
    needed = FIRST  # how many the last one destroyed took: about what the next will

    baselines = {at: _capture_baseline(game, at) for at in clear}

    def spent() -> bool:
        return (count is not None and len(cast) >= count) or armybar.is_spent(game.screen, card, cfg.bar)

    for at in clear:
        if spent():
            break
        if not use_all and count is not None and count - len(cast) < needed:
            log.info("Lightning: %d left, too few for another Air Defense: kept", count - len(cast))
            break
        base = baselines.get(at)
        drop = aim_point(game, at, cfg) if base is not None else at
        here, down = 0, False
        while here < MOST_ON_ONE and not spent():
            burst = FIRST if not here else 1
            for _ in range(burst):
                if count is not None and len(cast) >= count:
                    break
                cast.append((card, getattr(game, "bar_page", 0)))
                attack.cast_one(game, card, drop, cfg)
                here += 1
            wait_s = FIRST_WAIT if burst > 1 else darkrun.STRIKE_WAIT
            attack._wait(game, cfg, wait_s, attack.SETTLE)
            if _gone(game, cfg, at, base):
                down = True
                break
        if down:
            gone.append(at)
            needed = max(here, 1)
        log.info("Lightning: %d on the Air Defense at %s: %s", here, at, "destroyed" if down else "still standing")
