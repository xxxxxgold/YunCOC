"""Flight recorder for AI-assisted debugging and optimization.

Records a single-timeline session bundle (``meta.json``, ``events.jsonl``,
``frames/``, and ``summary.md``) in either ``full`` mode (continuous streaming)
or ``blackbox`` mode (low-memory WebP ring buffer dumped automatically on
errors or on manual snapshot request).

Never imports Qt or Windows-only modules; uses only OpenCV symbols listed in
``farmbot/cvcheck.py`` and writes images via ``farmbot/imagefile.py``.
"""

from __future__ import annotations

import collections
import json
import logging
import os
import queue
import re
import shutil
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import cv2
import numpy as np

from farmbot import __version__, diag, instances, logshare

if TYPE_CHECKING:
    from farmbot.config import Config, TraceConfig

log = logging.getLogger(__name__)

SCHEMA_VERSION = 1
DEDUP_DIFF = 1.5  # mean grayscale absdiff (0-255) below which consecutive frames are treated as identical
DEDUP_SUBTLE_DIFF = 0.05  # tiny change still promoted when an action/error occurs on a deduped frame
DEDUP_MAX_GAP = 2.0  # seconds: save a fresh keyframe at least this often even on a static screen
MAX_PENDING_FRAMES = 24  # drop intermediate frame images past this backlog; never block or drop events
RING_MAX_EVENTS = 5000
RING_MIN_FRAMES = 10
AUTO_DUMP_COOLDOWN = 3.0  # seconds: avoid spamming identical blackbox dumps in a tight failure loop
META_REFRESH_S = 15.0  # seconds: keep live meta.json stats fresh during long full-mode runs
_SAFE_SLUG = re.compile(r"[^a-z0-9_-]+")

_log_lock = threading.Lock()
_debug_users = 0
_saved_farmbot_level: int | None = None
_saved_handler_levels: list[tuple[logging.Handler, int]] = []


def _enable_debug_capture() -> None:
    """Lower ``farmbot`` logger to DEBUG while pinning existing root handlers
    at their current effective level so console/farmbot.log/GUI stay unchanged."""
    global _debug_users, _saved_farmbot_level, _saved_handler_levels
    with _log_lock:
        if _debug_users == 0:
            root = logging.getLogger()
            effective = root.getEffectiveLevel()
            _saved_handler_levels = []
            for handler in list(root.handlers):
                if isinstance(handler, TraceLogHandler):
                    continue
                if handler.level == logging.NOTSET:
                    _saved_handler_levels.append((handler, handler.level))
                    handler.setLevel(effective)
            fb_logger = logging.getLogger("farmbot")
            _saved_farmbot_level = fb_logger.level
            fb_logger.setLevel(logging.DEBUG)
        _debug_users += 1


def _disable_debug_capture() -> None:
    """Restore original logger and handler levels when the last recorder stops."""
    global _debug_users, _saved_farmbot_level, _saved_handler_levels
    with _log_lock:
        if _debug_users <= 0:
            return
        _debug_users -= 1
        if _debug_users == 0:
            if _saved_farmbot_level is not None:
                logging.getLogger("farmbot").setLevel(_saved_farmbot_level)
                _saved_farmbot_level = None
            for handler, old_level in _saved_handler_levels:
                handler.setLevel(old_level)
            _saved_handler_levels = []


def _slug(text: str, limit: int = 28) -> str:
    clean = _SAFE_SLUG.sub("_", (text or "snapshot").lower()).strip("_")
    return (clean[:limit].rstrip("_")) or "snapshot"


def _thumb_gray(image: np.ndarray) -> np.ndarray:
    """Small grayscale thumbnail for fast perceptual frame deduplication."""
    small = cv2.resize(image, (160, 120), interpolation=cv2.INTER_AREA)
    return cv2.cvtColor(small, cv2.COLOR_BGR2GRAY) if small.ndim == 3 else small


def _frame_diff(a: np.ndarray | None, b: np.ndarray) -> float:
    if a is None or a.shape != b.shape:
        return 255.0
    return float(cv2.absdiff(a, b).mean())


def _json_default(obj: Any) -> Any:
    """Serialize numpy scalars/arrays and Paths safely so trace dumps never abort."""
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    return str(obj)


def _encode_image(image: np.ndarray, fmt: str, quality: int) -> bytes | None:
    ext = ".png" if fmt == "png" else ".webp"
    params = [cv2.IMWRITE_WEBP_QUALITY, int(quality)] if ext == ".webp" else []
    ok, data = cv2.imencode(ext, image, params)
    return data.tobytes() if ok else None


def _caller_chain(skip: int = 2, depth: int = 3) -> str:
    """Fast stack walk using ``sys._getframe`` returning innermost farmbot frames."""
    try:
        frame = sys._getframe(skip)
    except (ValueError, AttributeError):
        return ""
    found: list[str] = []
    while frame is not None and len(found) < depth:
        filename = frame.f_code.co_filename
        name = os.path.basename(filename)
        if ("farmbot" in filename.replace("\\", "/")
                and name not in ("trace.py", "game.py")):
            found.append(f"{name}:{frame.f_lineno} {frame.f_code.co_name}")
        frame = frame.f_back
    return " < ".join(found)


def _dir_size(path: Path) -> int:
    total = 0
    for root, _, files in os.walk(path):
        for fname in files:
            try:
                total += (Path(root) / fname).stat().st_size
            except OSError:
                pass
    return total


_ACTIVE_DIRS: set[Path] = set()
_ACTIVE_DIRS_LOCK = threading.Lock()


def _effective_mtime(entry: Path) -> float:
    """Newest mtime of ``entry`` and its metadata/event files (NTFS dir mtime lags file writes)."""
    best = entry.stat().st_mtime
    for child in ("meta.json", "events.jsonl"):
        p = entry / child
        try:
            if p.is_file():
                best = max(best, p.stat().st_mtime)
        except OSError:
            pass
    return best


def prune_recordings(root: Path, max_mb: int, keep_days: int, now: float | None = None,
                     keep: tuple[Path, ...] | set[Path] = ()) -> int:
    """Remove expired or oldest session directories past ``keep_days`` / ``max_mb``."""
    if not root.is_dir():
        return 0
    now = time.time() if now is None else now
    cutoff = now - keep_days * 86400
    with _ACTIVE_DIRS_LOCK:
        protected = set(_ACTIVE_DIRS)
    for p in keep:
        try:
            protected.add(Path(p).resolve())
        except OSError:
            pass
    sessions: list[tuple[float, int, Path]] = []
    for entry in root.iterdir():
        if not entry.is_dir():
            continue
        if not ((entry / "meta.json").is_file() or (entry / "events.jsonl").is_file()):
            continue
        try:
            if entry.resolve() in protected:
                continue
            mtime = _effective_mtime(entry)
        except OSError:
            continue
        sessions.append((mtime, _dir_size(entry), entry))
    sessions.sort(key=lambda item: item[0])  # oldest first
    removed = 0
    kept: list[tuple[float, int, Path]] = []
    for mtime, size, path in sessions:
        if mtime < cutoff:
            shutil.rmtree(path, ignore_errors=True)
            removed += 1
        else:
            kept.append((mtime, size, path))
    budget = max(1, int(max_mb)) * 1024 * 1024
    total = sum(size for _, size, _ in kept)
    for _, size, path in kept:
        if total <= budget:
            break
        shutil.rmtree(path, ignore_errors=True)
        total -= size
        removed += 1
    return removed


def _config_diff(config: Config) -> dict[str, Any]:
    """Changed non-secret settings vs defaults, safe to store in ``meta.json``."""
    defaults = dict(logshare._leaves(type(config)()))
    diff: dict[str, Any] = {}
    for path, value in logshare._leaves(config):
        if value == defaults.get(path):
            continue
        key = path.rsplit(".", 1)[-1]
        if logshare._SECRET_KEYS.search(key):
            diff[path] = logshare.SECRET if value else ""
        elif path in logshare._NAME_KEYS:
            if isinstance(value, (list, tuple)):
                diff[path] = [logshare.PLAYER] * len(value)
            else:
                diff[path] = logshare.PLAYER if value else ""
        else:
            diff[path] = value
    return diff


class TraceLogHandler(logging.Handler):
    """Forwards one farm's DEBUG+ logs into its :class:`TraceRecorder`."""

    def __init__(self, recorder: TraceRecorder, farm: int, owner_tid: int):
        super().__init__(logging.DEBUG)
        self._recorder = recorder
        self._farm = farm
        self._owner_tid = owner_tid

    def emit(self, record: logging.LogRecord) -> None:
        # Never call log.* inside a logging handler (prevents recursion).
        rec_farm = getattr(record, "farm", 0)
        if rec_farm != self._farm and not (rec_farm == 0 and record.thread == self._owner_tid):
            return
        try:
            msg = record.getMessage()
            exc_text = None
            if record.exc_info and record.exc_info[0] is not None:
                exc_text = f"{record.exc_info[0].__name__}: {record.exc_info[1]}"
            self._recorder.record_log(record.levelname, record.name, msg, exc_text)
        except Exception:  # noqa: BLE001
            pass


def _pts_list(points: Any, limit: int = 120) -> list[list[int]]:
    """Serialize a concrete sequence of Point/tuples to compact ``[[x, y], ...]``.

    Intentionally ignores lazy iterators/generators so recording can never hang on an
    infinite generator (like ``spell_points``) or mutate gameplay RNG state.
    """
    if not isinstance(points, (list, tuple, np.ndarray)) or len(points) == 0:
        return []
    raw = [[int(round(p[0])), int(round(p[1]))] for p in points if p is not None and len(p) >= 2]
    if len(raw) <= limit:
        return raw
    step = len(raw) / float(limit)
    return [raw[int(i * step)] for i in range(limit)]


def _pt_pair(pt: Any) -> list[int] | None:
    if pt is None or len(pt) < 2:
        return None
    return [int(round(pt[0])), int(round(pt[1]))]


class _ActionContext:
    """Temporarily attaches template metadata (e.g. from ``Game.click``) to the next tap."""

    def __init__(self, recorder: TraceRecorder, extra: dict[str, Any]):
        self._recorder = recorder
        self._extra = extra
        self._prev: dict[str, Any] | None = None

    def __enter__(self) -> None:
        self._prev = self._recorder._pending_action_meta
        self._recorder._pending_action_meta = dict(self._extra)

    def __exit__(self, *args: Any) -> None:
        self._recorder._pending_action_meta = self._prev


class TraceRecorder:
    """Thread-safe, non-blocking runtime recorder attached to one farm's ``Game`` and ``Bot``."""

    def __init__(
        self,
        config: Config,
        root: Path,
        farm: int = 1,
        device: Any = None,
        clock: Any = time.monotonic,
    ):
        self.config = config
        self.cfg: TraceConfig = config.trace
        self.mode = self.cfg.mode
        self.root = Path(root)
        self.farm = farm
        self.clock = clock
        self._device_info = self._describe_device(device)
        self._config_diff = _config_diff(config)

        self._started_mono = float(clock())
        self._started_at = datetime.now().astimezone().isoformat(timespec="seconds")
        self._owner_tid = threading.get_ident()
        self._state_lock = threading.Lock()
        self._seq = 0
        self._frame_seq = 0
        self._phase = ""
        self._scale_info: dict[str, Any] = {}
        self._pending_action_meta: dict[str, Any] | None = None

        self._last_thumb: np.ndarray | None = None
        self._last_saved_t = -999.0
        self._current_frame_id: str | None = None
        self._latest_deduped_screen: np.ndarray | None = None
        self._latest_deduped_raw: np.ndarray | None = None
        self._latest_deduped_thumb: np.ndarray | None = None
        self._latest_deduped_diff: float = 0.0
        self._latest_deduped_meta: dict[str, Any] = {}
        self._last_auto_dump: dict[str, float] = {}

        self._stats = {
            "events": 0,
            "frames_saved": 0,
            "frames_deduped": 0,
            "frames_dropped": 0,
            "errors": 0,
            "dumps": 0,
        }
        self._pending_frames = 0
        self._pending_lock = threading.Lock()
        self._queue: queue.Queue = queue.Queue()
        self._closed = False
        self._bytes_written = 0
        self._last_flush_t = 0.0
        self._last_meta_t = 0.0
        self._session_cap_bytes = max(5, int(self.cfg.max_mb)) * 1024 * 1024
        self._cap_warned = False
        self._cap_hit = False

        self.session_dir: Path | None = None
        self.last_dump: Path | None = None
        self._jsonl_file: Any = None
        self._ring_events: collections.deque[dict[str, Any]] = collections.deque(maxlen=RING_MAX_EVENTS)
        self._ring_frames: collections.deque[tuple[str, float, bytes, bytes | None]] = collections.deque()

        self._log_handler: TraceLogHandler | None = None
        try:
            if self.mode == "full":
                self.session_dir = self._allocate_dir(f"farm{self.farm}_full")
                with _ACTIVE_DIRS_LOCK:
                    _ACTIVE_DIRS.add(self.session_dir.resolve())
                (self.session_dir / "frames").mkdir(parents=True, exist_ok=True)
                self._jsonl_file = (self.session_dir / "events.jsonl").open("a", encoding="utf-8")
                self._write_meta(self.session_dir, trigger="running")

            self._log_handler = TraceLogHandler(self, farm=self.farm, owner_tid=self._owner_tid)
            _enable_debug_capture()
            logging.getLogger().addHandler(self._log_handler)

            self._worker = threading.Thread(target=self._worker_loop, name=f"trace-farm{self.farm}", daemon=True)
            self._worker.start()
        except Exception:
            if self.session_dir is not None:
                with _ACTIVE_DIRS_LOCK:
                    _ACTIVE_DIRS.discard(self.session_dir.resolve())
            if self._log_handler is not None:
                try:
                    logging.getLogger().removeHandler(self._log_handler)
                except Exception:  # noqa: BLE001
                    pass
                _disable_debug_capture()
            if self._jsonl_file is not None:
                try:
                    self._jsonl_file.close()
                except Exception:  # noqa: BLE001
                    pass
                self._jsonl_file = None
            raise

    @staticmethod
    def _describe_device(device: Any) -> dict[str, Any]:
        if device is None:
            return {}
        serial = getattr(device, "serial", "") or ""
        info: dict[str, Any] = {
            "type": type(device).__name__,
            "serial": serial,
        }
        facts = diag.facts.get(serial)
        if facts:
            info["facts"] = dict(facts)
        return info

    def _allocate_dir(self, suffix: str) -> Path:
        self.root.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        candidate = self.root / f"{stamp}_{suffix}"
        idx = 2
        while True:
            try:
                candidate.mkdir(parents=True, exist_ok=False)
                return candidate
            except FileExistsError:
                candidate = self.root / f"{stamp}_{suffix}_{idx}"
                idx += 1

    def _rel_t(self) -> float:
        return round(max(0.0, float(self.clock()) - self._started_mono), 3)

    def _enqueue_event(self, kind: str, payload: dict[str, Any]) -> dict[str, Any]:
        with self._state_lock:
            self._seq += 1
            event: dict[str, Any] = {
                "seq": self._seq,
                "t": self._rel_t(),
                "ts": datetime.now().astimezone().isoformat(timespec="milliseconds"),
                "type": kind,
            }
            if self._phase:
                event["phase"] = self._phase
            event.update(payload)
            self._stats["events"] += 1
            if kind == "error":
                self._stats["errors"] += 1
        if not self._closed:
            self._queue.put(("event", event))
        return event

    def _submit_frame_image(self, frame_id: str, rel_t: float, screen: np.ndarray,
                            raw: np.ndarray | None = None) -> bool:
        with self._state_lock:
            if self.mode == "full" and self._cap_hit:
                self._stats["frames_dropped"] += 1
                return False
        with self._pending_lock:
            if self._pending_frames >= MAX_PENDING_FRAMES:
                with self._state_lock:
                    self._stats["frames_dropped"] += 1
                return False
            self._pending_frames += 1
        screen_copy = screen.copy()
        raw_copy = raw.copy() if (self.cfg.record_raw_screen and raw is not None) else None
        self._queue.put(("frame", frame_id, rel_t, screen_copy, raw_copy))
        return True

    def _promote_deduped_frame(self) -> str | None:
        """If the latest screen had subtle changes and was deduped, promote it before an action/error."""
        with self._state_lock:
            screen = self._latest_deduped_screen
            raw = self._latest_deduped_raw
            thumb = self._latest_deduped_thumb
            diff = self._latest_deduped_diff
            meta = dict(self._latest_deduped_meta)
            current = self._current_frame_id
            if screen is None or diff <= DEDUP_SUBTLE_DIFF:
                return current
            self._latest_deduped_screen = None
            self._latest_deduped_raw = None
            self._latest_deduped_thumb = None
            self._frame_seq += 1
            frame_id = f"f{self._frame_seq:06d}"
            self._current_frame_id = frame_id
            if thumb is not None:
                self._last_thumb = thumb
            rel_t = self._rel_t()
            self._last_saved_t = rel_t
        if thumb is None:
            computed = _thumb_gray(screen)
            with self._state_lock:
                if self._current_frame_id == frame_id:
                    self._last_thumb = computed
        ext = "png" if self.cfg.image_format == "png" else "webp"
        enqueued = self._submit_frame_image(frame_id, rel_t, screen, raw)
        self._enqueue_event("frame", {
            "frame_id": frame_id,
            "file": f"frames/{frame_id}.{ext}" if enqueued else None,
            "promoted": True,
            **meta,
        })
        return frame_id

    @property
    def current_frame_id(self) -> str | None:
        return self._current_frame_id

    def action_context(self, **extra: Any) -> _ActionContext:
        return _ActionContext(self, extra)

    def record_frame(
        self,
        screen: np.ndarray,
        raw: np.ndarray | None = None,
        *,
        scale: float = 1.0,
        ui_scale: float = 0.0,
        window_scale: float = 0.0,
        bar_shift: tuple[tuple[int, int], ...] = (),
        ms: float = 0.0,
        force: bool = False,
    ) -> str | None:
        if self._closed or screen is None or screen.size == 0:
            return self._current_frame_id
        try:
            thumb = _thumb_gray(screen)
            rel_t = self._rel_t()
            h, w = screen.shape[:2]
            meta = {
                "size": [int(w), int(h)],
                "scale": round(float(scale), 4),
                "ui_scale": round(float(ui_scale), 4),
                "window_scale": round(float(window_scale), 4),
                "bar_shift": [list(p) for p in bar_shift] if bar_shift else [],
                "ms": round(float(ms), 1),
            }
            with self._state_lock:
                if not self._scale_info:
                    self._scale_info = {
                        "size": [int(w), int(h)],
                        "scale": round(float(scale), 4),
                        "ui_scale": round(float(ui_scale), 4),
                        "window_scale": round(float(window_scale), 4),
                    }
                diff = _frame_diff(self._last_thumb, thumb)
                can_dedup = (
                    not force
                    and self._current_frame_id is not None
                    and diff < DEDUP_DIFF
                    and (rel_t - self._last_saved_t) < DEDUP_MAX_GAP
                )
                if can_dedup:
                    self._stats["frames_deduped"] += 1
                    self._latest_deduped_screen = screen
                    self._latest_deduped_raw = raw
                    self._latest_deduped_thumb = thumb
                    self._latest_deduped_diff = diff
                    self._latest_deduped_meta = meta
                    frame_id = self._current_frame_id
                    deduped = True
                else:
                    self._frame_seq += 1
                    frame_id = f"f{self._frame_seq:06d}"
                    self._current_frame_id = frame_id
                    self._last_thumb = thumb
                    self._last_saved_t = rel_t
                    self._latest_deduped_screen = None
                    self._latest_deduped_raw = None
                    self._latest_deduped_thumb = None
                    self._latest_deduped_diff = 0.0
                    deduped = False
            if deduped:
                self._enqueue_event("frame", {
                    "frame_id": frame_id,
                    "deduped": True,
                    "diff": round(diff, 2),
                    "ms": meta["ms"],
                })
                return frame_id
            ext = "png" if self.cfg.image_format == "png" else "webp"
            enqueued = self._submit_frame_image(frame_id, rel_t, screen, raw)
            self._enqueue_event("frame", {
                "frame_id": frame_id,
                "file": f"frames/{frame_id}.{ext}" if enqueued else None,
                "deduped": False,
                "diff": round(diff, 2),
                **meta,
            })
            return frame_id
        except Exception:  # noqa: BLE001 - recorder must never disrupt gameplay
            return self._current_frame_id

    def record_vision(
        self,
        op: str,
        name: str,
        *,
        threshold: float | None = None,
        region: Any = None,
        hits: list[dict[str, Any]] | None = None,
        value: Any = None,
        cached: bool = False,
        ms: float = 0.0,
    ) -> None:
        if self._closed or not self.cfg.capture_vision:
            return
        try:
            reg = ([int(region.x), int(region.y), int(region.w), int(region.h)]
                   if region is not None and hasattr(region, "x") else None)
            payload: dict[str, Any] = {
                "op": op,
                "name": name,
                "frame_id": self._current_frame_id,
                "cached": bool(cached),
                "ms": round(float(ms), 1),
            }
            if threshold is not None:
                payload["threshold"] = round(float(threshold), 3)
            if reg is not None:
                payload["region"] = reg
            if hits is not None:
                payload["hits"] = hits
            if value is not None:
                payload["value"] = value
            self._enqueue_event("vision", payload)
        except Exception:  # noqa: BLE001
            pass

    def record_action(
        self,
        kind: str,
        *,
        ref: Any = None,
        dev: Any = None,
        ms: float = 0.0,
        meta: dict[str, Any] | None = None,
        caller: str | None = None,
    ) -> None:
        if self._closed:
            return
        try:
            frame_id = self._promote_deduped_frame()
            payload: dict[str, Any] = {
                "kind": kind,
                "frame_id": frame_id,
                "ms": round(float(ms), 1),
                "caller": _caller_chain() if caller is None else caller,
            }
            if ref is not None:
                payload["ref"] = ref
            if dev is not None:
                payload["dev"] = dev
            merged_meta: dict[str, Any] = {}
            if self._pending_action_meta:
                merged_meta.update(self._pending_action_meta)
            if meta:
                merged_meta.update(meta)
            if merged_meta:
                payload["meta"] = merged_meta
            self._enqueue_event("action", payload)
        except Exception:  # noqa: BLE001
            pass

    def record_phase(self, status: str, **extra: Any) -> None:
        if self._closed:
            return
        try:
            with self._state_lock:
                self._phase = status
            self._enqueue_event("phase", {"status": status, **extra})
        except Exception:  # noqa: BLE001
            pass

    def record_battle_plan(
        self,
        battle_kind: str,
        *,
        mode: str = "",
        reason: str = "initial",
        center: Any = None,
        outline: Any = None,
        origins: dict[str, str] | None = None,
        sides: list[str] | tuple[str, ...] | None = None,
        spare: list[str] | tuple[str, ...] | None = None,
        edges: dict[str, Any] | None = None,
        troop_edges: dict[str, Any] | None = None,
        spell_spot: Any = None,
        quake_spots: Any = None,
        over_base: Any = None,
        funnel_ends: Any = None,
        targets: dict[str, Any] | None = None,
        strategy: dict[str, Any] | None = None,
        screen: np.ndarray | None = None,
        frame_id: str | None = None,
    ) -> None:
        """Record detected base layout, deploy edges/points, spell spots, and priority targets."""
        if self._closed:
            return
        try:
            if frame_id is None:
                if screen is not None and self._current_frame_id is None:
                    self.record_frame(screen, force=True)
                else:
                    self._promote_deduped_frame()
                frame_id = self._current_frame_id
            payload: dict[str, Any] = {
                "battle_kind": battle_kind,
                "mode": mode,
                "reason": reason,
                "frame_id": frame_id,
            }
            c = _pt_pair(center)
            if c is not None:
                payload["center"] = c
            out = _pts_list(outline, limit=120)
            if out:
                payload["outline"] = out
            if origins:
                payload["origins"] = {str(k): str(v) for k, v in origins.items()}
            if sides:
                payload["sides"] = [str(s) for s in sides]
            if spare:
                payload["spare"] = [str(s) for s in spare]
            if edges:
                payload["edges"] = {str(k): _pts_list(v, limit=60) for k, v in edges.items() if v}
            if troop_edges:
                payload["troop_edges"] = {str(k): _pts_list(v, limit=60) for k, v in troop_edges.items() if v}
            sp = _pt_pair(spell_spot)
            if sp is not None:
                payload["spell_spot"] = sp
            qs = _pts_list(quake_spots, limit=16)
            if qs:
                payload["quake_spots"] = qs
            ob = _pts_list(over_base, limit=24)
            if ob:
                payload["over_base"] = ob
            fe = _pts_list(funnel_ends, limit=4)
            if fe:
                payload["funnel_ends"] = fe
            if targets:
                clean_t: dict[str, Any] = {}
                for key, val in targets.items():
                    if not val:
                        continue
                    if key == "commander_targets":
                        clean_t[key] = val[:16]
                    elif isinstance(val, (list, tuple)) and len(val) == 2 and isinstance(val[0], (int, float)):
                        clean_t[key] = _pt_pair(val)
                    else:
                        clean_t[key] = _pts_list(val, limit=20)
                if clean_t:
                    payload["targets"] = clean_t
            if strategy:
                payload["strategy"] = {str(k): v for k, v in strategy.items() if v not in ("", None)}
            self._enqueue_event("battle_plan", payload)
        except Exception:  # noqa: BLE001 - recorder must never disrupt a battle
            pass

    def record_log(self, level: str, logger_name: str, msg: str, exc_text: str | None = None) -> None:
        if self._closed:
            return
        payload: dict[str, Any] = {
            "level": level,
            "logger": logger_name,
            "msg": msg,
            "frame_id": self._current_frame_id,
        }
        if exc_text:
            payload["exc"] = exc_text
        self._enqueue_event("log", payload)

    def record_error(
        self,
        reason: str,
        detail: str = "",
        *,
        where: str = "",
        screen: np.ndarray | None = None,
        auto_dump: bool = True,
    ) -> Path | None:
        if self._closed:
            return None
        try:
            if screen is not None:
                self.record_frame(screen, force=True)
            else:
                self._promote_deduped_frame()
            payload: dict[str, Any] = {
                "reason": reason,
                "detail": detail[:1000],
                "frame_id": self._current_frame_id,
            }
            if where:
                payload["where"] = where
            self._enqueue_event("error", payload)
            if auto_dump and self.mode == "blackbox":
                return self.trigger_snapshot(reason, detail=detail, manual=False, wait=False)
        except Exception:  # noqa: BLE001
            pass
        return None

    def trigger_snapshot(
        self,
        reason: str = "manual_snapshot",
        *,
        detail: str = "",
        manual: bool = True,
        screen: np.ndarray | None = None,
        wait: bool = True,
    ) -> Path | None:
        """Dump the blackbox ring buffer (or bookmark & flush the active full session)."""
        if self._closed:
            return self.last_dump or self.session_dir
        now_t = float(self.clock())
        if not manual and self.mode == "blackbox":
            with self._state_lock:
                prev = self._last_auto_dump.get(reason, -AUTO_DUMP_COOLDOWN)
                if now_t - prev < AUTO_DUMP_COOLDOWN:
                    return None
                self._last_auto_dump[reason] = now_t
        if screen is not None:
            self.record_frame(screen, force=True)
        else:
            self._promote_deduped_frame()
        if manual:
            self._enqueue_event("marker", {
                "reason": reason,
                "detail": detail,
                "frame_id": self._current_frame_id,
            })
        done = threading.Event()
        box: list[Path | None] = [None]
        with self._state_lock:
            if self._closed:
                return self.last_dump or self.session_dir
            self._queue.put(("dump", reason, detail, done, box))
        if wait:
            done.wait(timeout=8.0)
            return box[0]
        return None

    def close(self) -> Path | None:
        """Flush all pending events/frames, write metadata + summary, and detach logging."""
        with self._state_lock:
            if self._closed:
                return self.last_dump or self.session_dir
            self._closed = True
            self._queue.put(("stop",))
        try:
            if self._log_handler is not None:
                logging.getLogger().removeHandler(self._log_handler)
        except Exception:  # noqa: BLE001
            pass
        _disable_debug_capture()
        if self._worker.is_alive():
            self._worker.join(timeout=10.0)
        if self.session_dir is not None and not self._worker.is_alive():
            with _ACTIVE_DIRS_LOCK:
                _ACTIVE_DIRS.discard(self.session_dir.resolve())
        return self.last_dump or self.session_dir

    # -- worker thread ---------------------------------------------------
    def _worker_loop(self) -> None:
        while True:
            item = self._queue.get()
            kind = item[0]
            try:
                if kind == "event":
                    self._handle_event(item[1])
                elif kind == "frame":
                    _, frame_id, rel_t, screen, raw = item
                    try:
                        self._handle_frame(frame_id, rel_t, screen, raw)
                    finally:
                        with self._pending_lock:
                            self._pending_frames = max(0, self._pending_frames - 1)
                elif kind == "dump":
                    _, reason, detail, done, box = item
                    try:
                        box[0] = self._handle_dump(reason, detail, done=done, box=box)
                    finally:
                        done.set()
                elif kind == "stop":
                    self._handle_stop()
                    return
            except Exception:  # noqa: BLE001 - worker must never crash the farm thread
                pass

    def _handle_event(self, event: dict[str, Any]) -> None:
        if self.mode == "full":
            if self._jsonl_file is not None:
                line = json.dumps(event, ensure_ascii=False, separators=(",", ":"), default=_json_default) + "\n"
                raw_bytes = line.encode("utf-8")
                self._jsonl_file.write(line)
                self._bytes_written += len(raw_bytes)
                now_t = float(event.get("t", 0.0))
                if (event.get("type") in ("error", "battle_plan", "phase", "marker")
                        or now_t - self._last_flush_t >= 1.0):
                    self._jsonl_file.flush()
                    self._last_flush_t = now_t
                if self.session_dir is not None and now_t - self._last_meta_t >= META_REFRESH_S:
                    self._write_meta(self.session_dir, trigger="running")
                    self._last_meta_t = now_t
        else:
            self._ring_events.append(event)
            cutoff = float(event.get("t", 0.0)) - float(self.cfg.ring_seconds)
            while len(self._ring_events) > 20 and float(self._ring_events[0].get("t", 0.0)) < cutoff:
                self._ring_events.popleft()

    def _handle_frame(self, frame_id: str, rel_t: float, screen: np.ndarray, raw: np.ndarray | None) -> None:
        data = _encode_image(screen, self.cfg.image_format, self.cfg.image_quality)
        if data is None:
            return
        raw_data = _encode_image(raw, self.cfg.image_format, self.cfg.image_quality) if raw is not None else None
        ext = "png" if self.cfg.image_format == "png" else "webp"
        if self.mode == "full":
            if self.session_dir is None:
                return
            if self._bytes_written + len(data) > self._session_cap_bytes:
                with self._state_lock:
                    self._cap_hit = True
                    self._cap_warned = True
                    self._stats["frames_dropped"] += 1
                return
            out = self.session_dir / "frames" / f"{frame_id}.{ext}"
            out.write_bytes(data)
            self._bytes_written += len(data)
            if raw_data is not None and self._bytes_written + len(raw_data) <= self._session_cap_bytes:
                raw_out = self.session_dir / "frames" / f"{frame_id}_raw.{ext}"
                raw_out.write_bytes(raw_data)
                self._bytes_written += len(raw_data)
            with self._state_lock:
                self._stats["frames_saved"] += 1
        else:
            self._ring_frames.append((frame_id, rel_t, data, raw_data))
            max_frames = max(RING_MIN_FRAMES, int(self.cfg.ring_max_frames))
            cutoff = rel_t - float(self.cfg.ring_seconds)
            while len(self._ring_frames) > max_frames:
                self._ring_frames.popleft()
            while len(self._ring_frames) > RING_MIN_FRAMES and self._ring_frames[0][1] < cutoff:
                self._ring_frames.popleft()
            with self._state_lock:
                self._stats["frames_saved"] += 1

    def _handle_dump(self, reason: str, detail: str, done: threading.Event | None = None,
                     box: list[Path | None] | None = None) -> Path | None:
        ext = "png" if self.cfg.image_format == "png" else "webp"
        if self.mode == "full":
            if self.session_dir is None:
                return None
            if self._jsonl_file is not None:
                self._jsonl_file.flush()
            self._write_meta(self.session_dir, trigger=reason, detail=detail)
            write_summary(self.session_dir)
            self.last_dump = self.session_dir
            with self._state_lock:
                self._stats["dumps"] += 1
            return self.session_dir

        # Blackbox mode: materialize the buffered WebP frames + events into a new bundle.
        target = self._allocate_dir(f"farm{self.farm}_blackbox_{_slug(reason)}")
        resolved_target = target.resolve()
        with _ACTIVE_DIRS_LOCK:
            _ACTIVE_DIRS.add(resolved_target)
        try:
            frames_dir = target / "frames"
            frames_dir.mkdir(parents=True, exist_ok=True)
            saved_ids: set[str] = set()
            for frame_id, _, data, raw_data in list(self._ring_frames):
                (frames_dir / f"{frame_id}.{ext}").write_bytes(data)
                saved_ids.add(frame_id)
                if raw_data is not None:
                    (frames_dir / f"{frame_id}_raw.{ext}").write_bytes(raw_data)
            with (target / "events.jsonl").open("w", encoding="utf-8") as f:
                for ev in list(self._ring_events):
                    f.write(json.dumps(ev, ensure_ascii=False, separators=(",", ":"), default=_json_default) + "\n")
            self._write_meta(target, trigger=reason, detail=detail, frames_in_bundle=len(saved_ids))
            write_summary(target)
            self.last_dump = target
            with self._state_lock:
                self._stats["dumps"] += 1
            # Unblock caller (e.g. GUI "Save snapshot") once core bundle files are on disk, before slow rendering.
            if box is not None:
                box[0] = target
            if done is not None:
                done.set()
            if self.cfg.annotate_on_close:
                try:
                    from farmbot import trace_report

                    trace_report.render_session(target)
                except Exception:  # noqa: BLE001
                    pass
            prune_recordings(self.root, self.cfg.max_mb, self.cfg.keep_days, keep=(target,))
            return target
        finally:
            with _ACTIVE_DIRS_LOCK:
                _ACTIVE_DIRS.discard(resolved_target)

    def _handle_stop(self) -> None:
        if self.mode == "full" and self.session_dir is not None:
            try:
                if self._jsonl_file is not None:
                    try:
                        self._jsonl_file.flush()
                        self._jsonl_file.close()
                    finally:
                        self._jsonl_file = None
                self._write_meta(self.session_dir, trigger="session_end")
                write_summary(self.session_dir)
                if self.cfg.annotate_on_close:
                    try:
                        from farmbot import trace_report

                        trace_report.render_session(self.session_dir)
                    except Exception:  # noqa: BLE001
                        pass
                prune_recordings(self.root, self.cfg.max_mb, self.cfg.keep_days, keep=(self.session_dir,))
            finally:
                with _ACTIVE_DIRS_LOCK:
                    _ACTIVE_DIRS.discard(self.session_dir.resolve())

    def _write_meta(self, target: Path, *, trigger: str, detail: str = "",
                    frames_in_bundle: int | None = None) -> None:
        device_info = dict(self._device_info)
        serial = device_info.get("serial", "")
        if serial and serial in diag.facts:
            device_info["facts"] = dict(diag.facts[serial])
        with self._state_lock:
            stats = dict(self._stats)
            scale_initial = dict(self._scale_info)
        if frames_in_bundle is not None:
            stats["frames_in_bundle"] = frames_in_bundle
        meta = {
            "schema_version": SCHEMA_VERSION,
            "session_id": target.name,
            "mode": self.mode,
            "trigger": trigger,
            "trigger_detail": detail,
            "farm": self.farm,
            "started_at": self._started_at,
            "ended_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "duration_s": self._rel_t(),
            "app_version": __version__,
            "image_format": self.cfg.image_format,
            "device": device_info,
            "scale_initial": scale_initial,
            "config_diff": self._config_diff,
            "stats": stats,
        }
        meta_path = target / "meta.json"
        temp = target / f".meta.json.tmp{os.getpid()}-{threading.get_ident()}"
        try:
            temp.write_text(json.dumps(meta, ensure_ascii=False, indent=2, default=_json_default) + "\n",
                            encoding="utf-8")
            os.replace(temp, meta_path)
        except OSError:
            temp.unlink(missing_ok=True)
            raise


def read_events(session_dir: Path) -> list[dict[str, Any]]:
    """Read all JSONL events from ``session_dir/events.jsonl`` (skipping malformed lines)."""
    path = Path(session_dir) / "events.jsonl"
    if not path.is_file():
        return []
    out: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict):
            out.append(item)
    return out


def write_summary(session_dir: Path) -> Path:
    """Build ``summary.md`` inside ``session_dir`` for fast AI triage."""
    session_dir = Path(session_dir)
    meta_path = session_dir / "meta.json"
    meta: dict[str, Any] = {}
    if meta_path.is_file():
        try:
            loaded = json.loads(meta_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                meta = loaded
        except (OSError, ValueError):
            meta = {}
    events = read_events(session_dir)

    phases: list[tuple[float, str]] = []
    battles: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    markers: list[dict[str, Any]] = []
    notable_logs: list[dict[str, Any]] = []
    actions_by_idx: list[tuple[int, dict[str, Any]]] = []
    action_ms: dict[str, list[float]] = {}
    vision_ms: dict[str, list[tuple[float, bool]]] = {}
    slow_vision: list[tuple[float, str, int, float, str | None]] = []
    frame_ms: list[float] = []
    miss_streak: dict[str, list[dict[str, Any]]] = {}
    miss_hotspots: list[tuple[str, int, int, int, str | None]] = []
    _NOTABLE_KW = ("couldn't", "didn't", "failed", "refused", "not found", "missed",
                   "off where", "unreadable", "still standing", "playing in the emulator")

    def _flush_streak(name: str) -> None:
        items = miss_streak.pop(name, [])
        if len(items) >= 5:
            miss_hotspots.append((name, len(items), int(items[0].get("seq", 0)),
                                  int(items[-1].get("seq", 0)), items[-1].get("frame_id")))

    for idx, ev in enumerate(events):
        kind = ev.get("type")
        if kind == "phase":
            phases.append((float(ev.get("t", 0.0)), str(ev.get("status", ""))))
        elif kind == "battle_plan":
            battles.append(ev)
        elif kind == "frame":
            if isinstance(ev.get("ms"), (int, float)) and ev["ms"] > 0:
                frame_ms.append(float(ev["ms"]))
        elif kind == "action":
            actions_by_idx.append((idx, ev))
            action_ms.setdefault(str(ev.get("kind", "?")), []).append(float(ev.get("ms", 0.0) or 0.0))
        elif kind == "error":
            errors.append(ev)
        elif kind == "marker":
            markers.append(ev)
        elif kind == "log":
            lvl = ev.get("level")
            if lvl in ("WARNING", "ERROR", "CRITICAL"):
                warnings.append(ev)
            elif lvl == "INFO":
                ml = str(ev.get("msg", "")).lower()
                if any(kw in ml for kw in _NOTABLE_KW):
                    notable_logs.append(ev)
        elif kind == "vision" and ev.get("op") in ("find_all", "find_any_size") and not ev.get("cached"):
            tname = str(ev.get("name", ""))
            vms = float(ev.get("ms", 0.0) or 0.0)
            has_hits = bool(ev.get("hits"))
            vision_ms.setdefault(tname, []).append((vms, has_hits))
            if vms >= 250.0:
                slow_vision.append((vms, tname, len(ev.get("hits") or []),
                                    float(ev.get("t", 0.0)), ev.get("frame_id")))
            if has_hits:
                _flush_streak(tname)
            else:
                miss_streak.setdefault(tname, []).append(ev)
    for tname in list(miss_streak):
        _flush_streak(tname)

    stats = meta.get("stats") or {}
    lines = [
        f"# Trace Summary: {meta.get('session_id', session_dir.name)}",
        "",
        "## Overview",
        f"- Mode: `{meta.get('mode', '?')}` (trigger: `{meta.get('trigger', '?')}`), farm `{meta.get('farm', 1)}`",
        f"- Time: {meta.get('started_at', '?')} -> {meta.get('ended_at', '?')} ({meta.get('duration_s', 0)}s)",
        f"- Version: `{meta.get('app_version', '?')}` | Scale: `{meta.get('scale_initial', {})}`",
        (f"- Stats: events={stats.get('events', len(events))}, frames_saved={stats.get('frames_saved', 0)}, "
         f"deduped={stats.get('frames_deduped', 0)}, dropped={stats.get('frames_dropped', 0)}, "
         f"errors={stats.get('errors', len(errors))}"),
    ]
    if meta.get("device"):
        lines.append(f"- Device: `{json.dumps(meta['device'], ensure_ascii=False)}`")
    if meta.get("trigger_detail"):
        lines.append(f"- Trigger detail: {meta['trigger_detail']}")
    cfg_diff = meta.get("config_diff") or {}
    if cfg_diff:
        shown = ", ".join(f"{k}={v!r}" for k, v in list(cfg_diff.items())[:16])
        if len(cfg_diff) > 16:
            shown += f" (+{len(cfg_diff) - 16} more)"
        lines.append(f"- Config diff: `{shown}`")

    if battles:
        lines += ["", "## Battle Plans & Deploy Layouts"]
        for ev in battles[-20:]:
            sides = "+".join(ev.get("sides") or []) or "-"
            origins = ev.get("origins") or {}
            orig_txt = ", ".join(f"{k}:{v}" for k, v in origins.items()) if origins else "-"
            troop_cnt = sum(len(v) for v in (ev.get("troop_edges") or {}).values())
            out_cnt = len(ev.get("outline") or ())
            extra_bits = []
            if ev.get("center"):
                extra_bits.append(f"center={ev['center']}")
            if ev.get("spell_spot"):
                extra_bits.append(f"spell={ev['spell_spot']}")
            if ev.get("targets"):
                def _tcnt(val: Any) -> int:
                    if isinstance(val, list) and val and isinstance(val[0], (int, float)):
                        return 1
                    return len(val) if isinstance(val, list) else 1

                t_summary = ", ".join(f"{k}:{_tcnt(v)}" for k, v in ev["targets"].items())
                extra_bits.append(f"targets=({t_summary})")
            lines.append(
                f"- `[seq {ev.get('seq')} | t={ev.get('t')}s | {ev.get('frame_id') or '-'}]` "
                f"**{ev.get('battle_kind', '?')}/{ev.get('mode') or ev.get('reason', '')}** "
                f"sides=`{sides}` origins=`{orig_txt}` deploy_pts={troop_cnt} outline_pts={out_cnt}"
                + (f" ({'; '.join(extra_bits)})" if extra_bits else "")
            )

    if errors or markers:
        lines += ["", "## Errors & Snapshots"]
        for ev in [*errors, *markers][:25]:
            seq = ev.get("seq")
            fid = ev.get("frame_id") or "-"
            where = f" ({ev['where']})" if ev.get("where") else ""
            lines.append(f"- `[seq {seq} | t={ev.get('t')}s | {fid}]` **{ev.get('reason', ev.get('type'))}**: "
                         f"{ev.get('detail', '')}{where}")
            # Show up to 3 preceding actions to expose what led directly to the failure.
            prev_acts = [a for _, a in actions_by_idx if int(a.get("seq", 0)) < int(seq or 0)][-3:]
            for act in prev_acts:
                lines.append(f"  - prior action `[seq {act.get('seq')} | {act.get('frame_id')}]`: "
                             f"`{act.get('kind')}` ref={act.get('ref')} dev={act.get('dev')} "
                             f"meta={act.get('meta', {})} caller=`{act.get('caller', '')}`")

    if warnings:
        lines += ["", "## Recent Warnings & Error Logs"]
        for ev in warnings[-20:]:
            lines.append(f"- `[seq {ev.get('seq')} | t={ev.get('t')}s | {ev.get('frame_id') or '-'}]` "
                         f"`{ev.get('level')}` {ev.get('logger')}: {str(ev.get('msg', ''))[:240]}")

    if notable_logs:
        lines += ["", "## Notable Retry & Fallback Logs (last 15)"]
        for ev in notable_logs[-15:]:
            lines.append(f"- `[seq {ev.get('seq')} | t={ev.get('t')}s | {ev.get('frame_id') or '-'}]` "
                         f"{str(ev.get('msg', ''))[:220]}")

    if frame_ms or action_ms or vision_ms:
        lines += ["", "## Performance & Latency Breakdown"]
        if frame_ms:
            sf = sorted(frame_ms)
            lines.append(f"- **Frames (`refresh`)**: {len(sf)} captures, total `{sum(sf) / 1000:.1f}s`, "
                         f"median `{sf[len(sf) // 2]:.0f}ms`, max `{sf[-1]:.0f}ms`")
        if action_ms:
            act_bits = []
            for k, vals in sorted(action_ms.items(), key=lambda kv: -sum(kv[1]))[:6]:
                act_bits.append(f"`{k}` {sum(vals) / 1000:.1f}s (n={len(vals)}, max={max(vals):.0f}ms)")
            lines.append("- **Actions**: " + ", ".join(act_bits))
        if vision_ms:
            total_vms = sum(ms for arr in vision_ms.values() for ms, _ in arr)
            total_vc = sum(len(arr) for arr in vision_ms.values())
            lines.append(f"- **Vision total**: `{total_vms / 1000:.1f}s` across `{total_vc}` uncached calls")
            top_v = sorted(
                ((sum(ms for ms, _ in arr), len(arr), sum(1 for _, h in arr if h), max(ms for ms, _ in arr), n)
                 for n, arr in vision_ms.items()),
                reverse=True,
            )[:8]
            for tot, cnt, hcnt, mx, tname in top_v:
                lines.append(f"  - `{tname}`: `{tot:.0f}ms` (calls={cnt}, hits={hcnt}, max={mx:.0f}ms)")
        if slow_vision:
            lines.append("- **Slow single vision spikes (>=250ms)**: " + ", ".join(
                f"`{n}` {ms:.0f}ms (t={t:.1f}s, {fid or '-'})"
                for ms, n, _, t, fid in sorted(slow_vision, reverse=True)[:8]
            ))

    if miss_hotspots:
        lines += ["", "## Vision Miss Hotspots (>=5 consecutive misses)"]
        for tname, count, s0, s1, fid in sorted(miss_hotspots, key=lambda x: x[1], reverse=True)[:15]:
            lines.append(f"- `{tname}`: {count} misses (seq {s0}..{s1}, last frame `{fid or '-'}`)")

    if phases:
        lines += ["", "## Phase Timeline (last 30)"]
        for t_s, st in phases[-30:]:
            lines.append(f"- `{t_s:7.2f}s` {st}")

    lines += [
        "",
        "## AI Quick Commands",
        f"- Render annotated overlays: `farmbot trace render \"{session_dir.name}\"`",
        f"- Export redacted bundle: `farmbot trace export \"{session_dir.name}\" --redact`",
    ]
    out = session_dir / "summary.md"
    temp = session_dir / f".summary.md.tmp{os.getpid()}-{threading.get_ident()}"
    try:
        temp.write_text("\n".join(lines) + "\n", encoding="utf-8")
        os.replace(temp, out)
    except OSError:
        temp.unlink(missing_ok=True)
        raise
    return out


def list_sessions(root: Path, limit: int = 20) -> list[dict[str, Any]]:
    """Return recent recording bundles under ``root``, newest first."""
    if not root.is_dir():
        return []
    found: list[tuple[float, Path, dict[str, Any]]] = []
    for entry in root.iterdir():
        if not entry.is_dir():
            continue
        meta_path = entry / "meta.json"
        if not meta_path.is_file() and not (entry / "events.jsonl").is_file():
            continue
        try:
            mtime = _effective_mtime(entry)
            loaded = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}
        except (OSError, ValueError):
            continue
        meta = loaded if isinstance(loaded, dict) else {}
        found.append((mtime, entry, meta))
    found.sort(key=lambda item: item[0], reverse=True)
    return [{
        "path": entry,
        "session_id": meta.get("session_id", entry.name),
        "mode": meta.get("mode", "?"),
        "trigger": meta.get("trigger", "?"),
        "farm": meta.get("farm", 1),
        "started_at": meta.get("started_at", ""),
        "duration_s": meta.get("duration_s", 0.0),
        "stats": meta.get("stats", {}),
        "size_bytes": _dir_size(entry),
    } for _, entry, meta in found[:limit]]


def open_recorder(config: Config, farm: int = 1, device: Any = None,
                  folder: Path | None = None, clock: Any = time.monotonic) -> TraceRecorder | None:
    """Create and start a :class:`TraceRecorder` when ``config.trace.mode`` is enabled."""
    if config.trace.mode == "off" or not (config.trace.folder or folder):
        return None
    root = Path(folder) if folder is not None else instances.resolve(config, config.trace.folder)
    try:
        prune_recordings(root, config.trace.max_mb, config.trace.keep_days)
        return TraceRecorder(config, root=root, farm=farm, device=device, clock=clock)
    except OSError as exc:
        log.warning("Could not start trace recorder in %s: %s", root, exc)
        return None

