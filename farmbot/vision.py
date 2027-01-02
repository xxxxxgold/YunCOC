"""Template matching and glyph-based number reading.

Templates are PNG crops of game UI taken from your own screenshots
(see ``farmbot crop``). A template is addressed by its path relative to
the template root without the extension, e.g. ``buttons/attack``. A
directory name addresses every PNG in it, e.g. ``troops``.
"""

from __future__ import annotations

import math
import os
import threading
import time
import weakref
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from farmbot import imagefile
from farmbot.geometry import Rect
from farmbot.text import Font, TextStyle


@dataclass(frozen=True)
class Match:
    name: str
    x: int  # centre, screen coordinates
    y: int
    score: float
    w: int
    h: int

    @property
    def point(self) -> tuple[int, int]:
        """Where the match is, as a point."""
        return (self.x, self.y)


class TemplateLibrary:
    RECHECK = 1.0  # s between looks at a picture's files in a Vision's searches (several asks of the disk each)

    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.recheck = 0.0  # looked at every time, unless a Vision searches with it
        self._cache: dict[Path, tuple[float, np.ndarray, np.ndarray | None]] = {}
        self._got: dict[str, tuple[float, list[tuple[str, np.ndarray]]]] = {}  # name -> when, its pictures
        self._there: dict[str, tuple[float, bool]] = {}
        self._masks: dict[str, tuple[float, np.ndarray | None]] = {}
        self._lock = threading.RLock()

    def _read(self, path: Path) -> tuple[np.ndarray, np.ndarray | None]:
        # Keyed on the file's time stamp so a picture re-captured in the
        # GUI is picked up by a bot that is already running.
        stamp = path.stat().st_mtime
        with self._lock:
            cached = self._cache.get(path)
            if cached is not None and cached[0] == stamp:
                return cached[1], cached[2]
        image = imagefile.read(str(path), cv2.IMREAD_UNCHANGED)
        if image is None:
            raise FileNotFoundError(f"cannot read template {path}")
        mask = None
        if image.ndim == 2:
            image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
        elif image.shape[2] == 4:
            # A see-through picture (an object cut out of the ground) is
            # matched on its solid pixels only: what's behind it differs.
            alpha = image[..., 3]
            if (alpha < 255).any():
                mask = np.where(alpha > 0, 255, 0).astype(np.uint8)
            image = np.ascontiguousarray(image[..., :3])
        with self._lock:
            self._cache[path] = cached = (stamp, image, mask)
        return cached[1], cached[2]

    def _load(self, path: Path) -> np.ndarray:
        return self._read(path)[0]

    def mask(self, name: str) -> np.ndarray | None:
        """The solid pixels of picture ``name`` (a relative path without
        suffix, as ``get`` names them), or ``None`` for a plain picture."""
        now = time.monotonic()
        with self._lock:
            kept = self._masks.get(name)
            if kept is not None and now - kept[0] < self.recheck:
                return kept[1]
        loaded = self._read(self.root / f"{name}.png")[1]  # (a name may hold a dot)
        with self._lock:
            self._masks[name] = (now, loaded)
        return loaded

    def paths(self, name: str) -> list[Path]:
        """The picture files for ``name``: ``name.png`` and any in a ``name/``
        folder (other looks of the same thing)."""
        target = self.root / name
        # ``name.png``, and any other looks of it in a ``name/`` directory
        # (a button drawn a little differently on another emulator or theme).
        file = self.root / f"{name}.png"
        found = [file] if file.exists() else []
        if target.is_dir():
            found += sorted(target.glob("*.png"))
        return found

    def has(self, name: str) -> bool:
        """Whether there's any picture for ``name``."""
        now = time.monotonic()
        with self._lock:
            kept = self._there.get(name)
            if kept is not None and now - kept[0] < self.recheck:
                return kept[1]
        present = bool(self.paths(name))
        with self._lock:
            self._there[name] = (now, present)
        return present

    def get(self, name: str) -> list[tuple[str, np.ndarray]]:
        """``(name, image)`` pairs; names are relative paths without suffix."""
        now = time.monotonic()
        with self._lock:
            kept = self._got.get(name)
            if kept is not None and now - kept[0] < self.recheck:
                return list(kept[1])
        found = self.paths(name)
        if not found:
            raise FileNotFoundError(f"no template named {name!r} under {self.root}")
        got = [(p.relative_to(self.root).with_suffix("").as_posix(), self._load(p)) for p in found]
        with self._lock:
            self._got[name] = (now, got)
        return list(got)


def _crop(screen: np.ndarray, region: Rect | None) -> tuple[np.ndarray, int, int]:
    if region is None:
        return screen, 0, 0
    h, w = screen.shape[:2]
    x0, y0 = max(region.x, 0), max(region.y, 0)
    x1, y1 = min(region.x + region.w, w), min(region.y + region.h, h)
    return screen[y0:y1, x0:x1], x0, y0


def match_template(
    screen: np.ndarray,
    template: np.ndarray,
    threshold: float,
    region: Rect | None = None,
    name: str = "",
    min_distance: int | None = None,
    mask: np.ndarray | None = None,
    quarter: float | None = None,
    *,
    _ephemeral: bool = False,
) -> list[Match]:
    """All matches of one template above ``threshold``, best first.

    Overlapping hits are collapsed: a hit closer than ``min_distance``
    (default: half the template's smaller side) to a better one is dropped.
    ``mask``: only its non-zero pixels of the template are compared.
    ``quarter``: only places scoring this at quarter size are looked at
    (None: worked out from ``threshold``; see QUARTER_DROP).
    """
    area, ox, oy = _crop(screen, region)
    th, tw = template.shape[:2]
    if area.shape[0] < th or area.shape[1] < tw:
        return []
    if mask is not None:
        hits = _masked_coarse_hits(area, template, mask, threshold)
        if hits is None:
            scores = _masked_scores(area, template, mask)
            if scores is None:
                cv_mask = mask if area.ndim == 2 else cv2.merge([mask] * 3)
                scores = cv2.matchTemplate(area, template, cv2.TM_CCOEFF_NORMED, mask=cv_mask)
                scores[~np.isfinite(scores)] = -1  # flat spots divide by zero
            ys, xs = np.where(scores >= threshold)
            hits = [(float(scores[y, x]), int(x), int(y)) for y, x in zip(ys, xs)]
    else:
        hits = _coarse_hits(area, template, threshold, quarter, _ephemeral=_ephemeral)
    if hits is None:
        scores = _full_scores(area, template)
        ys, xs = np.where(scores >= threshold)
        hits = [(float(scores[y, x]), int(x), int(y)) for y, x in zip(ys, xs)]
    hits.sort(key=lambda h: -h[0])
    spacing = min_distance if min_distance is not None else max(1, min(tw, th) // 2)
    kept: list[Match] = []
    for score, x, y in hits:
        cx, cy = x + ox + tw // 2, y + oy + th // 2
        if all(abs(cx - m.x) >= spacing or abs(cy - m.y) >= spacing for m in kept):
            kept.append(Match(name, cx, cy, score, tw, th))
    return kept


# Coarse to fine: a picture is looked for on a half-size screen first (about
# a sixth of the work), and only the spots that come near are scored at full
# size, so the scores (and what passes) are the full-size ones. A picture
# that's there scores well above COARSE_DROP below the threshold at half
# size; small pictures (blurred to nothing at half size) are matched in full.
#
# The half-size look is itself in two steps: in grey first (a third of a
# colour match's work), then in colour at the grey spots only. On real
# screens a picture that's there scores the same in grey as in colour to
# within a few hundredths, so grey is given GREY_DROP more room; a picture
# with little light and dark in it (told apart by its colours) skips grey.
# (14: a picture 16 px high is 15 at a window size of 0.94, and a full match costs ten times the coarse one)
COARSE_MIN = 14  # px: a picture's smaller side for the coarse look
COARSE_DROP = 0.2
COARSE_PAD = 3  # px around a coarse spot (full size) searched again in full
COARSE_MAX_SPOTS = 150  # more than this near: match in full (each spot is a tiny match, so many are still quicker)
GREY_DROP = 0.07  # below the colour look's bar
GREY_MIN_CONTRAST = 12.0  # a half-size picture's grey levels (standard deviation) for the grey look
GREY_ONE_BY_ONE = 100  # more grey spots than this: their colours from one look over the whole screen (sooner)
GREY_MAX_SPOTS = 400  # more grey spots than this: the colour look over the whole half-size screen instead
_KERNEL = np.ones((3, 3), np.uint8)

# Before those, a look at quarter size in grey (a sixteenth of the screen's
# pixels) rules most of the screen out; only the places it leaves are looked
# at as above, so what passes is still decided at full size. How much of its
# score a picture has left there goes by how much of itself is (``keeps``):
# of 13,812 finds on 417 saved screens, none had less than 0.81 of its full
# score x keeps. (With one bar for all, a Super Wizard Tower was missed.)
QUARTER_MIN = 26  # px: a picture's smaller side for it (smaller ones start at half size)
QUARTER_KEEPS = 0.6  # a picture scoring less against itself, moved by 0-3 px, starts at half size too
QUARTER_ROOM = 0.12  # the bar is at least this far below that score
QUARTER_SHARE = 0.72  # ...and at most this share of the score asked for x that score
QUARTER_DROP = 0.10  # below the half-size look's bar
QUARTER_FROM = 0.6  # the lowest half-size bar it's used for by itself (below: too much comes near)
QUARTER_NEAR = 0.50  # ...and its bar for "is it nearly there?" at the window size (see Vision._find_picture)
QUARTER_MAX_SPOTS = 120  # more than this near: the half-size look over the whole screen instead
_KERNEL5 = np.ones((5, 5), np.uint8)

# The half-size screen (colour and grey) of the areas looked at lately: a
# screen check looks at one screenshot for dozens of pictures. Kept by the
# area's memory and shape, with the array itself (so its memory can't be
# reused) and a sprinkling of its pixels (so one drawn on since is seen).
#
# The screenshot is held weakly: once nothing else has it (the bot has moved
# on to the next), it can't be looked at again, so its entries go with it
# rather than keeping up to a dozen old screenshots alive (~50 MB). Its
# memory can't be reused while an entry is kept: the entry goes first.
_HALVES_KEPT = 24
_halves: dict[tuple, tuple[object, bytes, tuple[_Level, _Level, _Level]]] = {}
_fulls: dict[tuple, tuple[object, bytes, _Level]] = {}  # the same at full size, for the few pictures that need it
_FULLS_KEPT = 4  # (holds concurrent worker screens without thrashing)
_halves_lock = threading.RLock()  # RLock: a screenshot freed while it's held drops its entries


def _halved(image: np.ndarray) -> np.ndarray:
    h, w = image.shape[:2]
    h2, w2 = max(h // 2, 1), max(w // 2, 1)
    # Trim a trailing odd row/column so INTER_AREA uses OpenCV's exact 2x2
    # fast path (~4x faster) with zero sub-pixel phase drift across odd crops.
    src = image[:h2 * 2 if h >= 2 else h, :w2 * 2 if w >= 2 else w]
    return cv2.resize(src, (w2, h2), interpolation=cv2.INTER_AREA)


class _Level:
    """The screen at one of the coarse looks' sizes. A look over all of it
    gives matchTemplate's TM_CCOEFF_NORMED scores for a third to half of its
    time: more than half of that goes on how much the screen varies under
    the picture, which is the same for every picture of a size (the buttons'
    folders, a building's levels at the window's size) and so kept here."""

    WORTH = 8000  # px: a smaller screen (a region) is done sooner by matchTemplate itself

    def __init__(self, image: np.ndarray):
        self.image: np.ndarray | None = image
        self.shape = image.shape
        self._planes: list[np.ndarray] | None = None
        self._squares: np.ndarray | None = None
        self._spread: dict[tuple[int, int], np.ndarray] = {}
        self._lock = threading.Lock()

    def _made(self) -> list[np.ndarray]:
        if self._planes is None:
            with self._lock:
                if self._planes is None:
                    planes = [self.image] if self.image.ndim == 2 else cv2.split(self.image)
                    planes = [p.astype(np.float32) - 128 for p in planes]  # (about 0: small numbers keep their decimals)
                    self._squares = sum(p * p for p in planes)
                    self._planes = planes
        return self._planes

    def _varies(self, h: int, w: int) -> np.ndarray:
        """At each place, the root of the summed squares off the mean of the
        ``h`` x ``w`` px from there on."""
        kept = self._spread.get((h, w))
        if kept is None:
            planes = self._made()
            with self._lock:
                kept = self._spread.get((h, w))
                if kept is None:
                    rows, cols = self.shape[0] - h + 1, self.shape[1] - w + 1

                    def mean(plane: np.ndarray) -> np.ndarray:
                        return cv2.blur(plane, (w, h), anchor=(0, 0))[:rows, :cols]

                    varies = mean(self._squares)
                    for plane in planes:
                        under = mean(plane)
                        varies = varies - under * under
                    kept = np.sqrt(np.maximum(varies, FLAT) * (h * w))
                    if self.image is not None:
                        self._spread[(h, w)] = kept
        return kept

    def look(self, picture: np.ndarray, zeroed: _Zeroed) -> tuple[np.ndarray, np.ndarray | float]:
        """Two maps for ``picture``: the first divided by the second is its score at each place."""
        h, w = picture.shape[:2]
        if self.shape[0] * self.shape[1] < self.WORTH:
            return cv2.matchTemplate(self.image, picture, cv2.TM_CCOEFF_NORMED), 1.0
        planes = self._made()
        same = cv2.matchTemplate(planes[0], zeroed.planes[0], cv2.TM_CCORR)
        for plane, part in zip(planes[1:], zeroed.planes[1:]):
            same += cv2.matchTemplate(plane, part, cv2.TM_CCORR)
        return same, self._varies(h, w)


FLAT = 0.05  # squared grey levels: ground varying less than this is flat (and matches nothing)


class _Zeroed:
    """A picture less its mean and to a length of 1, channel by channel."""

    def __init__(self, picture: np.ndarray):
        planes = [picture] if picture.ndim == 2 else cv2.split(picture)
        planes = [p.astype(np.float32) - np.float32(p.mean()) for p in planes]
        length = math.sqrt(sum(float((p * p).sum()) for p in planes))
        self.planes = [p / np.float32(length or 1.0) for p in planes]


def _full_scores(area: np.ndarray, template: np.ndarray) -> np.ndarray:
    """``template``'s score at each place of ``area``, at full size (to within 0.00002 of matchTemplate's, which
    takes twice as long and, for a whole screen, 50 MB while it works)."""
    if area.shape[0] * area.shape[1] < FULL_WORTH or area.ndim != template.ndim:
        return cv2.matchTemplate(area, template, cv2.TM_CCOEFF_NORMED)
    same, varies = _full_level(area).look(template, _keep_made(template, "full", lambda: _Zeroed(template)))
    return same / varies


FULL_WORTH = 200_000  # px of screen


@dataclass(frozen=True)
class _MaskedTemplate:
    mask_ref: weakref.ReferenceType[np.ndarray]
    zeroed: tuple[np.ndarray, np.ndarray, np.ndarray]
    mask_f32: np.ndarray
    inv_n: np.float32
    t_norm: np.float32
    flat_var: np.float32


_NON_BINARY_MASK = object()
_FLAT_MASK = object()


def _masked_prep(template: np.ndarray, mask: np.ndarray) -> _MaskedTemplate | object:
    def make() -> _MaskedTemplate | object:
        if ((mask != 0) & (mask != 255)).any():
            return _NON_BINARY_MASK
        m = (mask > 0).astype(np.float32)
        n = float(m.sum())
        if n < 1.0:
            return _FLAT_MASK
        tpl_planes = [p.astype(np.float32) - np.float32(128.0) for p in cv2.split(template)]
        norm_sq = 0.0
        zeroed = []
        for tp in tpl_planes:
            mean_t = float((tp * m).sum()) / n
            zt = (tp - np.float32(mean_t)) * m
            norm_sq += float((zt * zt).sum())
            zeroed.append(zt)
        if norm_sq <= 1e-6:
            return _FLAT_MASK
        return _MaskedTemplate(weakref.ref(mask), (zeroed[0], zeroed[1], zeroed[2]),
                               m, np.float32(1.0 / n), np.float32(math.sqrt(norm_sq)),
                               np.float32(FLAT * n))

    return _keep_made_pair(template, "masked", mask, make)


MASKED_WORTH = 15_000  # px of area where FFT beats OpenCV's scalar masked loop (2.4-3.2x faster on event regions)
MASKED_TPL_MIN = 100  # template px below which scalar masked matching is already negligible


def _masked_scores_on_level(level: _Level, prep: _MaskedTemplate) -> np.ndarray:
    planes = level._made()
    num = cv2.matchTemplate(planes[0], prep.zeroed[0], cv2.TM_CCORR)
    num += cv2.matchTemplate(planes[1], prep.zeroed[1], cv2.TM_CCORR)
    num += cv2.matchTemplate(planes[2], prep.zeroed[2], cv2.TM_CCORR)
    var = cv2.matchTemplate(level._squares, prep.mask_f32, cv2.TM_CCORR)
    for plane in planes:
        s = cv2.matchTemplate(plane, prep.mask_f32, cv2.TM_CCORR)
        var -= (s * s) * prep.inv_n
    valid = var > prep.flat_var
    denom = np.sqrt(np.maximum(var, prep.flat_var)) * prep.t_norm
    return np.where(valid, np.minimum(num / denom, np.float32(1.0)), np.float32(-1.0))


def _masked_scores(area: np.ndarray, template: np.ndarray, mask: np.ndarray) -> np.ndarray | None:
    """Exact ``TM_CCOEFF_NORMED`` for a binary-masked BGR template via FFT ``TM_CCORR``
    (~3x faster than OpenCV's scalar masked loop, identical on hits). Returns ``None``
    for tiny regions/templates, grayscale images or non-binary masks so OpenCV handles them."""
    if (area.shape[0] * area.shape[1] < MASKED_WORTH or template.shape[0] * template.shape[1] < MASKED_TPL_MIN
            or area.ndim != 3 or template.ndim != 3
            or area.shape[2] != 3 or template.shape[2] != 3 or mask.ndim != 2
            or mask.shape != template.shape[:2] or mask.dtype != np.uint8):
        return None
    prep = _masked_prep(template, mask)
    if prep is _NON_BINARY_MASK:
        return None
    if prep is _FLAT_MASK:
        return np.full((area.shape[0] - template.shape[0] + 1, area.shape[1] - template.shape[1] + 1),
                       -1.0, dtype=np.float32)
    return _masked_scores_on_level(_full_level(area), prep)


@dataclass(frozen=True)
class _MaskedCoarse:
    mask_ref: weakref.ReferenceType[np.ndarray]
    half_tpl: np.ndarray
    half_mask: np.ndarray
    half_prep: _MaskedTemplate
    grey_zt: np.ndarray
    grey_mask: np.ndarray
    grey_inv_n: np.float32
    grey_norm: np.float32
    grey_flat_var: np.float32
    keep_rgb: float
    keep_grey: float
    contrast: float


_NO_MASKED_COARSE = object()
MASKED_COARSE_WORTH = FULL_WORTH  # px of screen where half-res masked prefiltering beats full-res FFT
MASKED_COARSE_MIN_PX = 40  # eroded 3x3 interior foreground pixels required at half size
MASKED_COARSE_KEEPS = 0.78  # worst 4-shift half-res self-correlation required to trust coarse pruning
MASKED_COARSE_GREY_ONE_BY_ONE = 20  # grey spots checked one-by-one before running one half-res colour pass
MASKED_COARSE_MAX_SPOTS = 30  # colour spots refined at full size before falling back to full-res FFT


def _masked_patch_scores(patch: np.ndarray, prep: _MaskedTemplate) -> np.ndarray:
    """Exact masked ``TM_CCOEFF_NORMED`` on a small BGR patch via ``TM_CCORR`` (faster than OpenCV's scalar mask loop)."""
    p0, p1, p2 = [c.astype(np.float32) - np.float32(128.0) for c in cv2.split(patch)]
    sq = p0 * p0 + p1 * p1 + p2 * p2
    num = cv2.matchTemplate(p0, prep.zeroed[0], cv2.TM_CCORR)
    num += cv2.matchTemplate(p1, prep.zeroed[1], cv2.TM_CCORR)
    num += cv2.matchTemplate(p2, prep.zeroed[2], cv2.TM_CCORR)
    var = cv2.matchTemplate(sq, prep.mask_f32, cv2.TM_CCORR)
    for plane in (p0, p1, p2):
        s = cv2.matchTemplate(plane, prep.mask_f32, cv2.TM_CCORR)
        var -= (s * s) * prep.inv_n
    valid = var > prep.flat_var
    denom = np.sqrt(np.maximum(var, prep.flat_var)) * prep.t_norm
    return np.where(valid, np.minimum(num / denom, np.float32(1.0)), np.float32(-1.0))


def _masked_coarse_prep(template: np.ndarray, mask: np.ndarray) -> _MaskedCoarse | object:
    """Half-size eroded-mask data for coarse-to-fine masked matching (cached per template+mask).
    Using a 3x3 erosion of the binary mask guarantees every kept half-res pixel is 100% inside
    the foreground for all 4 even/odd alignments, preventing background bleed across mask edges."""
    def make() -> _MaskedCoarse | object:
        if (template.ndim != 3 or template.shape[2] != 3 or mask.ndim != 2
                or mask.shape != template.shape[:2] or mask.dtype != np.uint8
                or ((mask != 0) & (mask != 255)).any()):
            return _NO_MASKED_COARSE
        th, tw = template.shape[:2]
        hh, hw = th // 2, tw // 2
        if hh * hw < MASKED_TPL_MIN or min(hh, hw) < 8:
            return _NO_MASKED_COARSE
        eroded = cv2.erode(mask, _KERNEL, borderType=cv2.BORDER_CONSTANT, borderValue=0)
        hm = eroded[:2 * hh:2, :2 * hw:2]
        n = float((hm == 255).sum())
        if n < MASKED_COARSE_MIN_PX:
            return _NO_MASKED_COARSE
        htpl = _halved(template)
        hprep = _masked_prep(htpl, hm)
        if not isinstance(hprep, _MaskedTemplate):
            return _NO_MASKED_COARSE
        gtpl = cv2.cvtColor(htpl, cv2.COLOR_BGR2GRAY)
        m3 = cv2.merge([hm, hm, hm])

        def worst_shift(grey: bool) -> float:
            worst = 1.0
            for dy in (0, 1):
                for dx in (0, 1):
                    canvas = np.zeros((th + 6, tw + 6, 3), np.uint8)
                    canvas[2 + dy:2 + dy + th, 2 + dx:2 + dx + tw] = template
                    small = _halved(canvas)
                    if grey:
                        small = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
                    sc = cv2.matchTemplate(small, gtpl if grey else htpl, cv2.TM_CCOEFF_NORMED,
                                           mask=hm if grey else m3)
                    sc[~np.isfinite(sc)] = -1.0
                    worst = min(worst, float(sc.max()))
            return worst

        keep_rgb = worst_shift(False)
        if keep_rgb < MASKED_COARSE_KEEPS:
            return _NO_MASKED_COARSE
        keep_grey = worst_shift(True)
        contrast = float(gtpl[hm > 0].std())
        m = (hm > 0).astype(np.float32)
        tp = gtpl.astype(np.float32) - np.float32(128.0)
        zt = (tp - np.float32(float((tp * m).sum()) / n)) * m
        norm_sq = float((zt * zt).sum())
        t_norm = np.float32(math.sqrt(norm_sq)) if norm_sq > 1e-6 else np.float32(0.0)
        return _MaskedCoarse(weakref.ref(mask), htpl, hm, hprep, zt, m,
                             np.float32(1.0 / n), t_norm, np.float32(FLAT * n),
                             keep_rgb, keep_grey, contrast)

    return _keep_made_pair(template, "masked_coarse", mask, make)


def _masked_coarse_hits(area: np.ndarray, template: np.ndarray, mask: np.ndarray,
                        threshold: float) -> list[tuple[float, int, int]] | None:
    """Coarse-to-fine exact masked matches on large BGR areas (2-11x faster on misses);
    returns ``None`` when full-res matching should run instead."""
    if (area.shape[0] * area.shape[1] < MASKED_COARSE_WORTH or area.ndim != 3 or area.shape[2] != 3
            or min(area.shape[:2]) < 2 * min(template.shape[:2])):
        return None
    coarse = _masked_coarse_prep(template, mask)
    if not isinstance(coarse, _MaskedCoarse):
        return None
    full_prep = _masked_prep(template, mask)
    if not isinstance(full_prep, _MaskedTemplate):
        return None
    th, tw = template.shape[:2]
    hh, hw = coarse.half_tpl.shape[:2]
    small, grey, _ = _half(area)
    rgb_bar = min(threshold - COARSE_DROP, threshold * coarse.keep_rgb - 0.10)
    spots: list[tuple[int, int]] | None = None
    if (coarse.contrast >= GREY_MIN_CONTRAST and coarse.keep_grey >= MASKED_COARSE_KEEPS
            and coarse.grey_norm > 0 and grey is not small):
        grey_bar = min(rgb_bar - GREY_DROP, threshold * coarse.keep_grey - 0.12)
        gp = grey._made()[0]
        num = cv2.matchTemplate(gp, coarse.grey_zt, cv2.TM_CCORR)
        var = cv2.matchTemplate(grey._squares, coarse.grey_mask, cv2.TM_CCORR)
        s = cv2.matchTemplate(gp, coarse.grey_mask, cv2.TM_CCORR)
        var -= (s * s) * coarse.grey_inv_n
        valid = var > coarse.grey_flat_var
        denom = np.sqrt(np.maximum(var, coarse.grey_flat_var)) * coarse.grey_norm
        sc = np.where(valid, np.minimum(num / denom, np.float32(1.0)), np.float32(-1.0))
        ys, xs = np.nonzero((sc >= grey_bar) & (sc == cv2.dilate(sc, _KERNEL)))
        if len(xs) <= MASKED_COARSE_GREY_ONE_BY_ONE:
            found_half = set()
            for gx, gy in zip(xs.tolist(), ys.tolist()):
                x0, y0 = max(gx - 1, 0), max(gy - 1, 0)
                patch = small.image[y0:gy + 2 + hh, x0:gx + 2 + hw]
                rs = _masked_patch_scores(patch, coarse.half_prep)
                _, best, _, (bx, by) = cv2.minMaxLoc(rs)
                if best >= rgb_bar:
                    found_half.add((x0 + bx, y0 + by))
            spots = sorted(found_half)
    if spots is None:
        sc = _masked_scores_on_level(small, coarse.half_prep)
        ys, xs = np.nonzero((sc >= rgb_bar) & (sc == cv2.dilate(sc, _KERNEL)))
        spots = list(zip(xs.tolist(), ys.tolist()))
    if len(spots) > MASKED_COARSE_MAX_SPOTS:
        return None
    if not spots:
        return []
    found: dict[tuple[int, int], float] = {}
    h, w = area.shape[:2]
    for sx, sy in spots:
        x0, y0 = max(2 * sx - COARSE_PAD, 0), max(2 * sy - COARSE_PAD, 0)
        x1, y1 = min(2 * sx + COARSE_PAD + 2 + tw, w), min(2 * sy + COARSE_PAD + 2 + th, h)
        rs = _masked_patch_scores(area[y0:y1, x0:x1], full_prep)
        for y, x in zip(*np.nonzero(rs >= threshold)):
            found[(x0 + int(x), y0 + int(y))] = float(rs[y, x])
    return [(score, x, y) for (x, y), score in found.items()]


def _places(level: _Level, picture: np.ndarray, zeroed: _Zeroed, bar: float, kernel: np.ndarray,
            ) -> tuple[np.ndarray, np.ndarray]:
    """``(ys, xs)`` on ``level`` where ``picture`` scores ``bar`` or more and best within ``kernel``."""
    same, varies = level.look(picture, zeroed)
    near = same >= bar * varies
    if not near.any():
        return np.empty(0, int), np.empty(0, int)
    scores = same / varies
    return np.nonzero(near & (scores == cv2.dilate(scores, kernel)))


@dataclass(frozen=True)
class _Small:
    """A picture made ready for the coarse looks."""
    half: np.ndarray
    grey: np.ndarray | None  # half size in grey (None: it isn't in colour)
    contrast: float  # its grey levels' standard deviation
    tiny: np.ndarray | None  # quarter size in grey (None: too little of it is left at that size)
    keeps: float  # what it scores against itself there, at worst
    zeroed: tuple[_Zeroed, _Zeroed | None, _Zeroed | None]  # half, grey and tiny for _Level.look


# What's made from a picture (its small sizes, the picture at the window's
# size), kept while the picture is: the library hands out the same arrays.
_MADE_MOST = 2048
_made: dict[tuple, tuple[object, object]] = {}
_made_lock = threading.RLock()  # (as _halves_lock: a picture freed while it's held drops its entries)


def _keep_made(image: np.ndarray, what: object, make: Callable[[], object]) -> object:
    """``make()`` for ``image``, made once per ``what``."""
    key = (id(image), what)
    with _made_lock:
        kept = _made.get(key)
        if kept is not None and kept[0]() is image:
            _made[key] = _made.pop(key)  # promote to MRU so hot HUD templates stay resident
            return kept[1]
    value = make()

    def forget(ref, key=key, made=_made, lock=_made_lock) -> None:  # (named here: Python closing clears the module)
        with lock:
            entry = made.get(key)
            if entry is not None and entry[0] is ref:
                del made[key]

    with _made_lock:
        _made.pop(key, None)
        while len(_made) >= _MADE_MOST:
            del _made[next(iter(_made))]
        _made[key] = (weakref.ref(image, forget), value)
    return value


def _keep_made_pair(image: np.ndarray, tag: str, mask: np.ndarray, make: Callable[[], object]) -> object:
    """Like ``_keep_made``, keyed on both ``image`` and ``mask`` object identity."""
    key = (id(image), (tag, id(mask), mask.shape))
    with _made_lock:
        kept = _made.get(key)
        if kept is not None and kept[0]() is image:
            mask_ref, val = kept[1]
            if mask_ref() is mask:
                _made[key] = _made.pop(key)
                return val
    val = make()

    def forget_img(ref, key=key, made=_made, lock=_made_lock) -> None:
        with lock:
            entry = made.get(key)
            if entry is not None and entry[0] is ref:
                del made[key]

    def forget_mask(ref, key=key, made=_made, lock=_made_lock) -> None:
        with lock:
            entry = made.get(key)
            if entry is not None and entry[1][0] is ref:
                del made[key]

    with _made_lock:
        _made.pop(key, None)
        while len(_made) >= _MADE_MOST:
            del _made[next(iter(_made))]
        _made[key] = (weakref.ref(image, forget_img), (weakref.ref(mask, forget_mask), val))
    return val


def _smaller(template: np.ndarray) -> _Small:
    def make() -> _Small:
        half = _halved(template)
        if half.ndim != 3 or half.shape[2] != 3:
            return _Small(half, None, 0.0, None, 0.0, (_Zeroed(half), None, None))
        grey = cv2.cvtColor(half, cv2.COLOR_BGR2GRAY)
        tiny = _halved(grey)
        keeps = _shifted_score(template, tiny) if min(template.shape[:2]) >= QUARTER_MIN else 0.0
        kept = tiny if keeps >= QUARTER_KEEPS else None
        return _Small(half, grey, float(grey.std()), kept, keeps,
                      (_Zeroed(half), _Zeroed(grey), None if kept is None else _Zeroed(kept)))
    return _keep_made(template, "small", make)


def _shifted_score(template: np.ndarray, tiny: np.ndarray) -> float:
    """How well ``tiny`` still matches its own picture at quarter size, at
    the worst of the 16 ways it can lie across the screen's 4 px blocks:
    fine detail comes out differently in each."""
    worst = 1.0
    for dy in range(4):
        for dx in range(4):
            moved = cv2.copyMakeBorder(template, 4 + dy, 8 - dy, 4 + dx, 8 - dx, cv2.BORDER_REPLICATE)
            grey = _halved(cv2.cvtColor(_halved(moved), cv2.COLOR_BGR2GRAY))
            worst = min(worst, cv2.minMaxLoc(cv2.matchTemplate(grey, tiny, cv2.TM_CCOEFF_NORMED))[1])
    return worst


def _owner(area: np.ndarray) -> np.ndarray:
    while isinstance(area.base, np.ndarray):
        area = area.base
    return area


def _half(area: np.ndarray) -> tuple[_Level, _Level, _Level]:
    """``area`` at half size, in colour and in grey, and at quarter size in grey."""
    def make() -> tuple[_Level, _Level, _Level]:
        half = _halved(area)
        small = _Level(half)
        grey = _Level(cv2.cvtColor(half, cv2.COLOR_BGR2GRAY)) if half.ndim == 3 and half.shape[2] == 3 else small
        return small, grey, _Level(_halved(grey.image))
    return _keep_seen(area, _halves, _HALVES_KEPT, make)


def _full_level(area: np.ndarray) -> _Level:
    """``area`` itself, made ready for looks over all of it."""
    def make() -> _Level:
        level = _Level(area)
        level._made()
        level.image = None  # (held, the screenshot would never be let go of)
        return level
    return _keep_seen(area, _fulls, _FULLS_KEPT, make)


def _keep_seen(area: np.ndarray, kept_in: dict, most: int, make: Callable[[], object]) -> object:
    """``make()`` for ``area``, made once while its screenshot is alive."""
    key = (area.__array_interface__["data"][0], area.shape, area.strides)
    sample = area[::53, ::59].tobytes()
    with _halves_lock:
        kept = kept_in.get(key)
        if kept is not None and kept[1] == sample:
            return kept[2]
    made = make()

    def forget(_ref, key=key) -> None:
        with _halves_lock:
            entry = kept_in.get(key)
            if entry is not None and entry[0] is _ref:
                del kept_in[key]

    try:
        holder: object = weakref.ref(_owner(area), forget)
    except TypeError:  # memory not owned by an array: held as before
        holder = area
    with _halves_lock:
        kept_in.pop(key, None)
        while len(kept_in) >= most:
            del kept_in[next(iter(kept_in))]
        kept_in[key] = (holder, sample, made)
    return made


def _quarter_spots(small: _Level, grey: _Level, tiny: _Level, picture: _Small, bar: float,
                   quarter: float) -> list[tuple[int, int]] | None:
    """``_coarse_spots``, looking only where the picture scores ``quarter``
    at quarter size; ``None`` for too many such places."""
    ys, xs = _places(tiny, picture.tiny, picture.zeroed[2], quarter, _KERNEL5)
    if len(xs) > QUARTER_MAX_SPOTS:
        return None
    h, w = picture.half.shape[:2]
    in_grey = bar - GREY_DROP  # (a bar looser than the quarter-size look's rules next to nothing out: not looked at)
    found = set()
    for qx, qy in zip(xs.tolist(), ys.tolist()):
        # (give or take 2 px at half size: a quarter-size position covers 2, and the best may be the next one)
        x0, y0 = max(2 * qx - 2, 0), max(2 * qy - 2, 0)
        there = slice(y0, 2 * qy + 4 + h), slice(x0, 2 * qx + 4 + w)
        if in_grey > quarter and \
                cv2.minMaxLoc(cv2.matchTemplate(grey.image[there], picture.grey, cv2.TM_CCOEFF_NORMED))[1] < in_grey:
            continue
        _, best, _, (bx, by) = cv2.minMaxLoc(cv2.matchTemplate(small.image[there], picture.half, cv2.TM_CCOEFF_NORMED))
        if best >= bar:
            found.add((x0 + bx, y0 + by))
    return sorted(found)


def _coarse_spots(small: _Level, grey: _Level, tiny: _Level, picture: _Small, bar: float,
                  quarter: float | None = None) -> list[tuple[int, int]] | None:
    """Half-size positions ``(x, y)`` where ``picture`` scores ``bar`` or
    more in colour, one per neighbourhood; ``None`` for too many."""
    tsmall = picture.half
    spots: list[tuple[int, int]] | None = None
    if picture.grey is not None and grey is not small and picture.contrast >= GREY_MIN_CONTRAST:
        if quarter is None and bar >= QUARTER_FROM:
            quarter = bar - QUARTER_DROP
        if quarter is not None and picture.tiny is not None:
            spots = _quarter_spots(small, grey, tiny, picture, bar, min(
                quarter, picture.keeps - QUARTER_ROOM, QUARTER_SHARE * (bar + COARSE_DROP) * picture.keeps))
            if spots is not None:
                return None if len(spots) > COARSE_MAX_SPOTS else spots
        ys, xs = _places(grey, picture.grey, picture.zeroed[1], bar - GREY_DROP, _KERNEL)
        if GREY_ONE_BY_ONE < len(xs) <= GREY_MAX_SPOTS:
            spots = _best_beside(small, picture, xs, ys, bar)
        elif len(xs) <= GREY_MAX_SPOTS:
            # Each grey spot in colour, with its neighbours: the best of them, if it passes.
            h, w = tsmall.shape[:2]
            found = set()
            for gx, gy in zip(xs.tolist(), ys.tolist()):
                x0, y0 = max(gx - 1, 0), max(gy - 1, 0)
                scores = cv2.matchTemplate(small.image[y0:gy + 2 + h, x0:gx + 2 + w], tsmall, cv2.TM_CCOEFF_NORMED)
                _, best, _, (bx, by) = cv2.minMaxLoc(scores)
                if best >= bar:
                    found.add((x0 + bx, y0 + by))
            spots = sorted(found)
    if spots is None:  # the colour look over all of it
        # One spot per neighbourhood: the best of each 3 x 3 block of coarse positions.
        ys, xs = _places(small, tsmall, picture.zeroed[0], bar, _KERNEL)
        spots = list(zip(xs.tolist(), ys.tolist()))
    return None if len(spots) > COARSE_MAX_SPOTS else spots


def _best_beside(small: _Level, picture: _Small, xs: np.ndarray, ys: np.ndarray, bar: float) -> list[tuple[int, int]]:
    """For each of these places, the best in colour of it and its neighbours,
    if it scores ``bar``: from one look over the whole screen."""
    same, varies = small.look(picture.half, picture.zeroed[0])
    scores = cv2.copyMakeBorder(same / varies, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=-2)
    beside = np.stack([scores[ys + dy, xs + dx] for dy in range(3) for dx in range(3)])
    best = beside.argmax(axis=0)
    passes = beside.max(axis=0) >= bar
    dy, dx = np.divmod(best[passes], 3)
    return sorted(set(zip((xs[passes] + dx - 1).tolist(), (ys[passes] + dy - 1).tolist())))


def _smaller_ephemeral(template: np.ndarray) -> _Small:
    """One-shot half-size prep for throwaway resizes (skips 16x _shifted_score & _made churn)."""
    half = _halved(template)
    if half.ndim != 3 or half.shape[2] != 3:
        return _Small(half, None, 0.0, None, 0.0, (_Zeroed(half), None, None))
    grey = cv2.cvtColor(half, cv2.COLOR_BGR2GRAY)
    return _Small(half, grey, float(grey.std()), None, 0.0, (_Zeroed(half), _Zeroed(grey), None))


def _coarse_hits(area: np.ndarray, template: np.ndarray, threshold: float,
                 quarter: float | None = None, *, _ephemeral: bool = False) -> list[tuple[float, int, int]] | None:
    """``(score, x, y)`` of every full-size position scoring ``threshold``
    or more (top-left corners in ``area``), found coarse to fine; ``None``
    when the picture is too small for it, or too much comes near."""
    th, tw = template.shape[:2]
    if min(th, tw) < COARSE_MIN or min(area.shape[:2]) < 2 * min(th, tw):
        return None
    small, grey, tiny = _half(area)
    pic = _smaller_ephemeral(template) if _ephemeral else _smaller(template)
    spots = _coarse_spots(small, grey, tiny, pic, threshold - COARSE_DROP, quarter)
    if not spots:
        return spots
    found: dict[tuple[int, int], float] = {}
    h, w = area.shape[:2]
    for sx, sy in spots:
        x0, y0 = max(2 * sx - COARSE_PAD, 0), max(2 * sy - COARSE_PAD, 0)
        x1, y1 = min(2 * sx + COARSE_PAD + 2 + tw, w), min(2 * sy + COARSE_PAD + 2 + th, h)
        scores = cv2.matchTemplate(area[y0:y1, x0:x1], template, cv2.TM_CCOEFF_NORMED)
        for y, x in zip(*np.nonzero(scores >= threshold)):
            found[(x0 + int(x), y0 + int(y))] = float(scores[y, x])
    return [(score, x, y) for (x, y), score in found.items()]


# Most buttons are drawn at the HUD's scale, but some windows (such as the
# army screen) keep their own size, so on a screen whose UI scale isn't 1
# they come out smaller than the HUD. A template that doesn't match at the
# HUD's scale is tried at the window size too, and whichever matches is
# remembered for it. Only these two sizes are tried, so a window caught
# mid-animation can't lock in a wrong one.
def _resized(image: np.ndarray, scale: float) -> np.ndarray:
    if scale == 1.0:
        return image
    return cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_LINEAR)


def _at_size(image: np.ndarray, scale: float) -> np.ndarray:
    """``_resized``, kept: a picture's window size is asked for on nearly every look."""
    return image if scale == 1.0 else _keep_made(image, scale, lambda: _resized(image, scale))


ADAPTIVE_NEAR = 0.15  # a picture this close to matching at the window size gets the fine size search
FINE_PAD = 8  # px round a near match the fine size search looks in
FINE_PLACES = 3  # near matches it looks at, the best first
ADAPTIVE_REST = 20  # misses before a fine size search that found nothing is tried again


def _score(screen: np.ndarray, template: np.ndarray, region: Rect | None = None) -> float:
    """Best match score of ``template`` anywhere in ``screen`` (or ``region``)."""
    area, _, _ = _crop(screen, region)
    if template.shape[0] > area.shape[0] or template.shape[1] > area.shape[1] or min(template.shape[:2]) < 4:
        return 0.0
    return float(cv2.minMaxLoc(cv2.matchTemplate(area, template, cv2.TM_CCOEFF_NORMED))[1])


def _sizes_near(sizes: list[float]) -> list[float]:
    return sorted({round(size + 0.01 * i, 2) for size in sizes for i in range(-3, 4)})


def passing_scale(screen: np.ndarray, template: np.ndarray, sizes: list[float], region: Rect | None,
                   threshold: float, skip: tuple[np.ndarray, ...] = ()) -> tuple[float, float]:
    """``best_scale`` for a caller that only wants a size passing
    ``threshold``: each size gets ``match_template``'s quick look instead of
    a full match. ``(1.0, 0.0)`` when none passes."""
    unique: list[tuple[float, np.ndarray]] = []
    seen: list[np.ndarray] = list(skip)
    for s in _sizes_near(sizes):
        resized = _resized(template, s)
        if any(resized.shape == prev.shape and np.array_equal(resized, prev) for prev in seen):
            continue
        seen.append(resized)
        unique.append((s, resized))
    if not unique:
        return (1.0, 0.0)

    def score(pair: tuple[float, np.ndarray]) -> float:
        return max((m.score for m in match_template(screen, pair[1], threshold, region, _ephemeral=True)), default=0.0)

    area = _crop(screen, region)[0]
    if min(area.shape[:2]) >= COARSE_MIN:
        _half(area)  # (once, for all of them)
    if area.shape[0] * area.shape[1] >= FULL_WORTH and any(min(t.shape[:2]) < COARSE_MIN for _, t in unique):
        _full_level(area)  # (once, before worker threads hit _full_scores concurrently)
    scores = list(_scale_pool().map(score, unique)) if len(unique) > 1 else [score(unique[0])]
    i = max(range(len(unique)), key=lambda k: (scores[k], -k))
    return (unique[i][0], scores[i]) if scores[i] else (1.0, 0.0)


def best_scale(screen: np.ndarray, template: np.ndarray, sizes: list[float], region: Rect | None = None) -> tuple[float, float]:
    """``(scale, score)`` of the template size near one of ``sizes`` that
    matches ``screen`` best."""
    area, _, _ = _crop(screen, region)
    unique: list[tuple[float, np.ndarray]] = []
    for scale in _sizes_near(sizes):
        resized = _resized(template, scale)
        if any(resized.shape == prev.shape and np.array_equal(resized, prev) for _, prev in unique):
            continue
        unique.append((scale, resized))
    if not unique:
        return (1.0, 0.0)
    if area.shape[0] * area.shape[1] >= FULL_WORTH and len(unique) > 1:
        _full_level(area)  # (once, before worker threads hit _full_scores concurrently)

    def score(pair: tuple[float, np.ndarray]) -> float:
        resized = pair[1]
        if resized.shape[0] > area.shape[0] or resized.shape[1] > area.shape[1] or min(resized.shape[:2]) < 4:
            return 0.0
        return float(cv2.minMaxLoc(_full_scores(area, resized))[1])

    # matchTemplate lets go of the GIL: the sizes are tried side by side.
    scores = list(_scale_pool().map(score, unique)) if len(unique) > 1 else [score(unique[0])]
    i = max(range(len(unique)), key=lambda k: (scores[k], -k))  # the first of equal bests, as max() gives
    return unique[i][0], scores[i]


SCALE_THREADS = max(2, min(8, (os.cpu_count() or 2) // 2))
_scale_executor: ThreadPoolExecutor | None = None
_scale_lock = threading.Lock()


def _scale_pool() -> ThreadPoolExecutor:
    """Threads for ``best_scale``'s sizes (apart from the game's find
    threads, which call it: a pool waiting on itself could stall)."""
    global _scale_executor
    with _scale_lock:
        if _scale_executor is None:
            _scale_executor = ThreadPoolExecutor(SCALE_THREADS, thread_name_prefix="farmbot-scale")
        return _scale_executor


# A name with a folder of pictures (the Air Defense at each level, the dark elixir
# storage) is looked for picture by picture; over much of a screen that is a third
# of a second, so they are looked for side by side. Threads of their own: Game's
# (game.find_pool) wait for these, and these for _scale_pool's, never the other way.
SIDE_BY_SIDE = 2  # pictures at least (2-3 pic button folders like return_home/end_battle/continue run ~2x faster)
SIDE_BY_SIDE_AREA = 200_000  # px looked at, at least: a small region is done sooner than handed out
_picture_executor: ThreadPoolExecutor | None = None


def picture_pool() -> ThreadPoolExecutor:
    global _picture_executor
    with _scale_lock:
        if _picture_executor is None:
            _picture_executor = ThreadPoolExecutor(SCALE_THREADS, thread_name_prefix="farmbot-picture")
        return _picture_executor


class Vision:
    def __init__(self, library: TemplateLibrary, default_threshold: float = 0.85, adaptive: bool = True):
        self.library = library
        if isinstance(library, TemplateLibrary):
            library.recheck = TemplateLibrary.RECHECK
        self.default_threshold = default_threshold
        self._fonts: dict[str, Font] = {}
        # Window size relative to the HUD (1 / UI scale; see ``best_scale``),
        # and template name -> the size it matched at.
        self.adaptive = adaptive
        self.window_scale = 1.0
        self.scales: dict[str, float] = {}
        self.fixed_scales: set[str] = set()  # set in the config: never second-guessed
        self._rest: dict[str, int] = {}  # template name -> misses left before its next fine size search
        self._nearly: set[str] = set()  # resting after a near miss (a button popping in, say)
        # Pictures (or directories) shown at both sizes, such as the Okay of a
        # small window and of a big one: on a miss the other size is always tried.
        self.two_sizes: set[str] = set()

    def font(self, name: str) -> Font:
        """The digit font in the folder ``name`` (loaded once). Raises
        FileNotFoundError if there's no such folder."""
        if name not in self._fonts:
            directory = self.library.root / name
            if not directory.is_dir():
                raise FileNotFoundError(f"no font directory {directory}; see 'farmbot learn-digits'")
            self._fonts[name] = Font.load(directory)
        return self._fonts[name]

    def find_all(
        self,
        screen: np.ndarray,
        name: str,
        threshold: float | None = None,
        region: Rect | None = None,
    ) -> list[Match]:
        """Every place ``name``'s pictures match ``screen`` (within ``region``),
        best first. Each picture is looked for at the size it was last seen
        at, then its own, then the window's."""
        threshold = self.default_threshold if threshold is None else threshold
        pictures = self.library.get(name)
        area = _crop(screen, region)[0]
        if len(pictures) < SIDE_BY_SIDE or area.shape[0] * area.shape[1] < SIDE_BY_SIDE_AREA:
            found = [self._find_picture(screen, tname, image, threshold, region) for tname, image in pictures]
        else:
            mask_of = getattr(self.library, "mask", lambda _: None)
            _half(area)  # (once, for both unmasked and coarse-to-fine masked pictures)
            if any((m := mask_of(tname)) is not None and _masked_coarse_prep(img, m) is _NO_MASKED_COARSE
                   for tname, img in pictures):
                _full_level(area)  # (only when at least one masked picture skips coarse)
            found = list(picture_pool().map(
                lambda p: self._find_picture(screen, p[0], p[1], threshold, region), pictures))
        return sorted((m for hits in found for m in hits), key=lambda m: -m.score)

    # Unmasked map objects stay at map zoom (1.0), never UI window_scale.
    MAP_FIXED = frozenset({"collectors/gravestone"})

    def _find_picture(self, screen: np.ndarray, tname: str, image: np.ndarray, threshold: float,
                      region: Rect | None) -> list[Match]:
        """Where one of a name's pictures matches (what is kept from look to look is kept
        per picture, so several can be looked for at once)."""
        mask = getattr(self.library, "mask", lambda _: None)(tname)
        if mask is not None or (tname in self.MAP_FIXED and tname not in self.fixed_scales):
            # A cut-out or map-scale-only picture (seen at the map's one size): its own size only.
            return match_template(screen, image, threshold, region, tname, mask=mask)
        cached = self.scales.get(tname, 1.0)
        found = match_template(screen, _at_size(image, cached), threshold, region, tname)
        if found and tname not in self.scales:
            # Seen at its own size: later misses mean it isn't there, so
            # they skip the look at the window size below (half the work).
            self.scales[tname] = 1.0
        if not found and cached != 1.0 and tname not in self.fixed_scales:
            # A size learned once (say, mid-animation) can be wrong for
            # good: fall back to the picture's own size.
            found = match_template(screen, image, threshold, region, tname)
            if found:
                self.scales[tname] = 1.0
        if not found and self.scales.get(tname) == 1.0 and self.window_scale != 1.0 and self._two_sizes(tname):
            found = match_template(screen, _at_size(image, self.window_scale), threshold, region, tname)
            if found:
                self.scales[tname] = self.window_scale
        # Seen at its own size once, it may still really be the window size: a
        # button that only just passes at its own size (the Next button on an
        # 860 x 672 screen, popping in) mustn't lock that size in. Looked at
        # again now and then (each look costs a match).
        relook = self.scales.get(tname) == 1.0 and tname not in self.fixed_scales
        if not found and self.adaptive and (tname not in self.scales or relook) and self.window_scale != 1.0:
            if self._ready(tname):
                nearly = match_template(screen, _at_size(image, self.window_scale), threshold - ADAPTIVE_NEAR, region,
                                        quarter=QUARTER_NEAR if threshold - COARSE_DROP >= QUARTER_FROM else None)
            elif there := self._there_now(screen, image, tname, threshold, region):
                self.scales[tname] = self.window_scale
                self._rest.pop(tname, None)
                self._nearly.discard(tname)
                return there
            else:
                nearly = []
            if nearly:
                # Most misses are buttons that simply aren't on screen: one
                # look at the window size rules them out before the fine search.
                scale, score = self._fine_size(screen, image, threshold, region, nearly)
                if score >= threshold:
                    self.scales[tname] = scale
                    found = match_template(screen, _at_size(image, scale), threshold, region, tname)
                else:
                    self._rest[tname] = ADAPTIVE_REST
                    self._nearly.add(tname)
            elif relook:
                self._rest[tname] = ADAPTIVE_REST
        return found

    def _fine_size(self, screen: np.ndarray, image: np.ndarray, threshold: float, region: Rect | None,
                   nearly: list[Match]) -> tuple[float, float]:
        """``best_scale`` where the picture nearly matched; if it doesn't pass
        there, any size that passes elsewhere in ``region``."""
        sizes = [1.0, self.window_scale]
        if threshold - COARSE_DROP < QUARTER_FROM:  # so loose a bar passes at more than one size: the best of all
            return best_scale(screen, image, sizes, region)
        x0, y0 = (region.x, region.y) if region is not None else (0, 0)
        x1, y1 = (x0 + region.w, y0 + region.h) if region is not None else (screen.shape[1], screen.shape[0])
        reach = max(sizes) + 0.03
        half_w, half_h = round(image.shape[1] * reach / 2) + FINE_PAD, round(image.shape[0] * reach / 2) + FINE_PAD
        best = (1.0, 0.0)
        for m in nearly[:FINE_PLACES]:
            left, top = max(m.x - half_w, x0), max(m.y - half_h, y0)
            place = Rect(left, top, min(m.x + half_w, x1) - left, min(m.y + half_h, y1) - top)
            found = best_scale(screen, image, sizes, place)
            best = max(best, found, key=lambda f: f[1])
        return best if best[1] >= threshold else passing_scale(screen, image, sizes, region, threshold, skip=(image,))

    def likeness(self, screen: np.ndarray, image: np.ndarray) -> float:
        """Best score of ``image`` at its own size or the window's."""
        return max(_score(screen, _at_size(image, s)) for s in {1.0, self.window_scale})

    def _two_sizes(self, tname: str) -> bool:
        return any(tname == n or tname.startswith(n + "/") for n in self.two_sizes)

    def _there_now(self, screen: np.ndarray, image: np.ndarray, tname: str, threshold: float,
                   region: Rect | None) -> list[Match]:
        """Resting after a near miss, whether the picture now passes at the
        window size: a button caught popping in mustn't go unseen for the
        whole rest (the search's Next is only waited for so long)."""
        if tname not in self._nearly:
            return []
        return match_template(screen, _at_size(image, self.window_scale), threshold, region, tname)

    def _ready(self, tname: str) -> bool:
        """Whether a fine size search for ``tname`` may run now (after one
        found nothing, it rests for a number of misses)."""
        left = self._rest.get(tname, 0)
        if left:
            self._rest[tname] = left - 1
        else:
            self._nearly.discard(tname)
        return not left

    def find(
        self,
        screen: np.ndarray,
        name: str,
        threshold: float | None = None,
        region: Rect | None = None,
    ) -> Match | None:
        """The best place ``name`` matches ``screen``, or None."""
        matches = self.find_all(screen, name, threshold, region)
        return matches[0] if matches else None

    def read_number(
        self,
        screen: np.ndarray,
        region: Rect,
        font: str,
        style: TextStyle = TextStyle(),
    ) -> int | None:
        """Read the number in ``region`` with the digit glyphs in ``font/``
        (made by ``farmbot learn-digits``). ``None`` if it can't be read
        with confidence."""
        return self.font(font).read_number(screen, region, style)
