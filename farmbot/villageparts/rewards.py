"""The reward cards offered in battle ("Pick a Reward!"): found, and the one the game recommends."""

from __future__ import annotations

import cv2
import numpy as np

from farmbot.game import Game, T
from farmbot.geometry import Rect
from farmbot.villageparts.timings import REWARD_LOOK, REWARD_PICK_SETTLE

# "Pick a Reward!" sits centred in the upper half above the 360+ px cards (~3-6x faster than full screen).
REWARD_BANNER_AREA = (0.15, 0.0, 0.70, 0.52)


def reward_banner_region(size) -> Rect | None:
    if isinstance(size, tuple) and len(size) == 2 and size[0] > 0 and size[1] > 0:
        w, h = size
        return Rect(int(w * REWARD_BANNER_AREA[0]), int(h * REWARD_BANNER_AREA[1]),
                    int(w * REWARD_BANNER_AREA[2]), int(h * REWARD_BANNER_AREA[3]))
    return None


def find_pick_reward(game: Game):
    region = reward_banner_region(getattr(game, "size", None))
    return game.find(T.PICK_REWARD, region=region) if region is not None else game.find(T.PICK_REWARD)

# "Pick a Reward!": event cards offered in battle (at 30%, 50% and 100%
# damage). The rightmost card is always taken; cards are found by their
# frames (light grey, or gold for a special one), which run their full
# height (the rewards themselves vary).
REWARD_CARDS = (150, 480)  # band below the banner centre the frames usually span, bot px (30% and 50%)
# The 100% popup sits under the Victory ribbon: a smaller banner, its cards starting just 46 px
# below it and running taller (live, 12 Dec 2026). So the frames are measured on the screen:
# columns light for one long unbroken run, anywhere in this band below the banner's centre.
REWARD_FRAMES_SEARCH = (20, 560)
REWARD_FRAME_RUN = 250  # px a frame column's light run is at least (cards are 360-390 tall)
REWARD_FRAME_LIGHT = 190  # a frame pixel's lowest channel
REWARD_FRAME_SHARE = 0.9  # of the band a frame column is light for
REWARD_RIGHTMOST = (315, 315)  # fallback: rightmost card's centre from the banner's
# "Recommended": the card the game marks with its thumbs-up, an orange corner at its top
# right (from PR 47, kachauu: one 0.21 orange, a card's own art at most 0.09).
REWARD_THUMB = (70, 140, -5, 60)  # the corner: x from a card's centre, y from the frames' top (bot px)
REWARD_FRAMES_TOP = REWARD_CARDS[0] - 20  # the frames' top below the banner's centre when not measured
REWARD_THUMB_SHARE = 0.12  # of that corner orange for a thumbs-up


_UNSET = object()


def _frame_light_u8(band: np.ndarray) -> np.ndarray:
    """uint8 0/255 mask where ``band`` looks like a card's frame (light grey or gold)."""
    grey = cv2.inRange(band, (REWARD_FRAME_LIGHT + 1,) * 3, (255, 255, 255))
    hsv = cv2.cvtColor(band, cv2.COLOR_BGR2HSV)
    gold = cv2.inRange(hsv, (15, 101, 221), (30, 255, 255))
    return cv2.bitwise_or(grey, gold)


def _frame_light(band: np.ndarray) -> np.ndarray:
    """Where ``band`` looks like a card's frame: light grey, or gold on a special reward."""
    return _frame_light_u8(band).astype(bool)


def _frames_from_light(light_u8: np.ndarray, top: int) -> tuple[int, int] | None:
    if light_u8.shape[0] < REWARD_FRAME_RUN or light_u8.shape[1] == 0:
        return None
    col_sums = cv2.reduce(light_u8, 0, cv2.REDUCE_SUM, dtype=cv2.CV_32S)[0]
    cand = np.flatnonzero(col_sums >= REWARD_FRAME_RUN * 255)
    if not cand.size:
        return None
    h = light_u8.shape[0]
    padded = np.zeros(h + 2, dtype=np.int8)
    starts: list[int] = []
    bests: list[int] = []
    for col_idx in cand:
        padded[1:-1] = (light_u8[:, col_idx] != 0)
        diffs = np.diff(padded)
        run_starts = np.flatnonzero(diffs == 1)
        run_ends = np.flatnonzero(diffs == -1)
        if not run_starts.size:
            continue
        lengths = run_ends - run_starts
        best_i = int(np.argmax(lengths))
        best = int(lengths[best_i])
        if best >= REWARD_FRAME_RUN:
            starts.append(int(run_starts[best_i]))
            bests.append(best)
    if not starts:
        return None
    s_arr = np.asarray(starts)
    b_arr = np.asarray(bests)
    return top + int(np.median(s_arr)), top + int(np.median(s_arr + b_arr))


def reward_frames(screen: np.ndarray, banner_y: int) -> tuple[int, int] | None:
    """The top and bottom of the reward cards' frames (screen rows), measured: the
    columns light for one long unbroken run below the banner. None if none is."""
    top = max(0, banner_y + REWARD_FRAMES_SEARCH[0])
    bottom = min(screen.shape[0], banner_y + REWARD_FRAMES_SEARCH[1])
    if bottom - top < REWARD_FRAME_RUN:
        return None
    return _frames_from_light(_frame_light_u8(screen[top:bottom]), top)


def reward_cards_with_frames(
    screen: np.ndarray, banner_x: int, banner_y: int,
) -> tuple[list[tuple[int, int]], tuple[int, int] | None]:
    """Centres of the reward cards (left to right) and their frame bounds in a single pass."""
    search_top = max(0, banner_y + REWARD_FRAMES_SEARCH[0])
    search_bottom = min(screen.shape[0], banner_y + REWARD_FRAMES_SEARCH[1])
    light_u8 = _frame_light_u8(screen[search_top:search_bottom]) if search_bottom - search_top >= REWARD_FRAME_RUN else None
    frames = _frames_from_light(light_u8, search_top) if light_u8 is not None else None
    if frames is None:
        top, bottom = banner_y + REWARD_CARDS[0], min(banner_y + REWARD_CARDS[1], screen.shape[0])
    else:  # (a few px in from the frames' ends: their corners are round)
        top, bottom = frames[0] + 15, frames[1] - 15
    if bottom - top < 50:
        return [], frames
    if light_u8 is not None and top >= search_top and bottom <= search_bottom:
        sub_u8 = light_u8[top - search_top:bottom - search_top]
    else:
        sub_u8 = _frame_light_u8(screen[top:bottom])
    col_sums = cv2.reduce(sub_u8, 0, cv2.REDUCE_SUM, dtype=cv2.CV_32S)[0]
    light = (col_sums / (255.0 * (bottom - top))) >= REWARD_FRAME_SHARE
    edges = []
    xs = np.flatnonzero(light)
    for run in np.split(xs, np.flatnonzero(np.diff(xs) > 1) + 1) if xs.size else []:
        edges.append(int(run.mean()))
    # Frames come in pairs (a card's left and right side), cards 150+ px wide.
    cards = []
    i = 0
    while i + 1 < len(edges):
        if edges[i + 1] - edges[i] >= 150:
            cards.append(((edges[i] + edges[i + 1]) // 2, (top + bottom) // 2))
            i += 2
        else:
            i += 1
    return cards, frames


def reward_cards(screen: np.ndarray, banner_x: int, banner_y: int) -> list[tuple[int, int]]:
    """Centres of the reward cards (left to right) under the banner."""
    return reward_cards_with_frames(screen, banner_x, banner_y)[0]


def recommended_card(screen: np.ndarray, cards: list[tuple[int, int]], banner_y: int,
                     frames: tuple[int, int] | None | object = _UNSET) -> int | None:
    """Which card the game marks with its thumbs-up (the rightmost if several do), or None if none does.
    A card greyed out "Full!" isn't among ``cards``, so the one taken is never full."""
    if frames is _UNSET:
        frames = reward_frames(screen, banner_y)
    top = frames[0] if frames is not None else banner_y + REWARD_FRAMES_TOP
    marked = []
    for i, (x, _) in enumerate(cards):
        x1, x2 = max(0, x + REWARD_THUMB[0]), min(screen.shape[1], x + REWARD_THUMB[1])
        y1, y2 = max(0, top + REWARD_THUMB[2]), min(screen.shape[0], top + REWARD_THUMB[3])
        if x2 <= x1 or y2 <= y1:
            continue
        hsv = cv2.cvtColor(screen[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)
        orange = (hsv[..., 0] >= 5) & (hsv[..., 0] <= 22) & (hsv[..., 1] > 120) & (hsv[..., 2] > 150)
        if orange.mean() >= REWARD_THUMB_SHARE:
            marked.append(i)
    return marked[-1] if marked else None


def reward_choice(game: Game) -> str:
    """Which card this battle's next popup takes (attack.reward_first/second/final,
    put on the game by the battle; "recommended" outside one)."""
    picks = getattr(game, "reward_picks", None) or ("recommended",)
    seen = getattr(game, "rewards_seen", 0)
    return picks[min(seen, len(picks) - 1)]


def _reward_gone(game: Game) -> bool:
    """The popup closed within REWARD_PICK_SETTLE s of the tap (looked at often)."""
    until = game.clock() + REWARD_PICK_SETTLE
    while True:
        game.wait(REWARD_LOOK)
        game.refresh()
        if find_pick_reward(game) is None:
            return True
        if game.clock() >= until:
            return False
