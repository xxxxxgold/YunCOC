"""Offline overlay rendering and privacy-redacted export for trace bundles.

Uses only OpenCV symbols verified in ``farmbot/cvcheck.py`` (no ``arrowedLine``,
``addWeighted``, or ``getTextSize``) and reads/writes images through
``farmbot/imagefile.py`` for full non-ASCII Windows path safety.
"""

from __future__ import annotations

import json
import os
import threading
import zipfile
from collections import defaultdict, deque
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from farmbot import imagefile, logshare, redact as redact_mod, trace
from farmbot.vision import TemplateLibrary

COLOR_VISION = (60, 215, 60)  # green (BGR)
COLOR_TAP = (40, 40, 240)  # red (BGR)
COLOR_SWIPE = (20, 165, 255)  # orange (BGR)
COLOR_ERROR = (220, 50, 230)  # magenta (BGR)
COLOR_OUTLINE = (230, 220, 40)  # cyan-teal base outline (BGR)
COLOR_EDGE_DIM = (150, 120, 80)  # inactive deploy edges
COLOR_DEPLOY = (255, 220, 0)  # bright cyan active deploy edges
COLOR_CENTER = (0, 235, 255)  # yellow base center & priority targets
COLOR_SPELL = (235, 110, 210)  # violet spell / quake / funnel spots
COLOR_TEXT = (245, 245, 245)


def _find_frame_file(frames_dir: Path, frame_id: str) -> Path | None:
    for ext in (".webp", ".png", ".jpg"):
        path = frames_dir / f"{frame_id}{ext}"
        if path.is_file():
            return path
    return None


def _clamp_pt(pt: list[Any] | tuple[Any, ...], w: int, h: int) -> tuple[int, int]:
    x = max(0, min(w - 1, int(round(float(pt[0])))))
    y = max(0, min(h - 1, int(round(float(pt[1])))))
    return x, y


def _draw_label(
    canvas: np.ndarray,
    text: str,
    x: int,
    y: int,
    color: tuple[int, int, int],
    used: list[tuple[int, int]],
    *,
    banner_h: int,
    scale: float = 0.44,
) -> None:
    """Draw readable haloed text while avoiding collisions with nearby labels."""
    h, w = canvas.shape[:2]
    lx = max(4, min(w - 110, x))
    ly = max(banner_h + 14, min(h - 6, y))
    for _ in range(8):
        if all(abs(lx - ux) > 58 or abs(ly - uy) > 14 for ux, uy in used):
            break
        ly = min(h - 6, ly + 15)
    used.append((lx, ly))
    cv2.putText(canvas, text, (lx, ly), cv2.FONT_HERSHEY_SIMPLEX, scale, (16, 16, 16), 3)
    cv2.putText(canvas, text, (lx, ly), cv2.FONT_HERSHEY_SIMPLEX, scale, color, 1)


def _draw_battle_plan(
    canvas: np.ndarray,
    ev: dict[str, Any],
    w: int,
    h: int,
    banner_h: int,
    used_labels: list[tuple[int, int]],
) -> None:
    """Draw base outline, center, active/inactive deploy edges, spell spots, and targets."""
    outline = ev.get("outline") or []
    if len(outline) >= 2:
        pts = [_clamp_pt(p, w, h) for p in outline if isinstance(p, (list, tuple)) and len(p) >= 2]
        for p1, p2 in zip(pts, pts[1:] + pts[:1]):
            cv2.line(canvas, p1, p2, COLOR_OUTLINE, 1)

    active_sides = set(ev.get("sides") or [])
    origins = ev.get("origins") or {}
    for side, raw_pts in (ev.get("edges") or {}).items():
        if side in active_sides:
            continue
        for raw in raw_pts or ():
            if isinstance(raw, (list, tuple)) and len(raw) >= 2:
                cv2.circle(canvas, _clamp_pt(raw, w, h), 3, COLOR_EDGE_DIM, -1)

    for side, raw_pts in (ev.get("troop_edges") or {}).items():
        pts = [_clamp_pt(p, w, h) for p in (raw_pts or ()) if isinstance(p, (list, tuple)) and len(p) >= 2]
        if not pts:
            continue
        for p1, p2 in zip(pts, pts[1:]):
            cv2.line(canvas, p1, p2, COLOR_DEPLOY, 2)
        for pt in pts:
            cv2.circle(canvas, pt, 4, COLOR_DEPLOY, -1)
        mid = pts[len(pts) // 2]
        origin = origins.get(side)
        label = f"{side.upper()}({origin})" if origin else side.upper()
        _draw_label(canvas, label[:24], mid[0] + 6, mid[1] - 8, COLOR_DEPLOY, used_labels, banner_h=banner_h)

    center = ev.get("center")
    if isinstance(center, (list, tuple)) and len(center) >= 2:
        cpt = _clamp_pt(center, w, h)
        cv2.drawMarker(canvas, cpt, COLOR_CENTER, cv2.MARKER_CROSS, 14, 2)
        _draw_label(canvas, "C", cpt[0] + 8, cpt[1] - 4, COLOR_CENTER, used_labels, banner_h=banner_h, scale=0.48)

    spell = ev.get("spell_spot")
    if isinstance(spell, (list, tuple)) and len(spell) >= 2:
        spt = _clamp_pt(spell, w, h)
        cv2.circle(canvas, spt, 10, COLOR_SPELL, 2)
        _draw_label(canvas, "SPELL", spt[0] + 10, spt[1], COLOR_SPELL, used_labels, banner_h=banner_h, scale=0.42)

    for idx, raw in enumerate(ev.get("quake_spots") or (), start=1):
        if isinstance(raw, (list, tuple)) and len(raw) >= 2:
            qpt = _clamp_pt(raw, w, h)
            cv2.circle(canvas, qpt, 8, COLOR_SPELL, 2)
            _draw_label(canvas, f"EQ{idx}", qpt[0] + 8, qpt[1], COLOR_SPELL, used_labels, banner_h=banner_h, scale=0.4)

    for idx, raw in enumerate(ev.get("funnel_ends") or (), start=1):
        if isinstance(raw, (list, tuple)) and len(raw) >= 2:
            fpt = _clamp_pt(raw, w, h)
            cv2.drawMarker(canvas, fpt, COLOR_SPELL, cv2.MARKER_TILTED_CROSS, 10, 2)
            _draw_label(canvas, f"F{idx}", fpt[0] + 8, fpt[1], COLOR_SPELL, used_labels, banner_h=banner_h, scale=0.4)

    targets = ev.get("targets") or {}
    tag_map = {"air_defenses": "AD", "drills": "DE", "storage": "DES", "castle": "CC"}
    for key, short in tag_map.items():
        val = targets.get(key)
        if not isinstance(val, (list, tuple)) or not val:
            continue
        pts = [val] if isinstance(val[0], (int, float)) else val
        for raw in pts:
            if isinstance(raw, (list, tuple)) and len(raw) >= 2:
                tpt = _clamp_pt(raw, w, h)
                cv2.drawMarker(canvas, tpt, COLOR_CENTER, cv2.MARKER_TILTED_CROSS, 12, 2)
                _draw_label(canvas, short, tpt[0] + 8, tpt[1] + 4, COLOR_CENTER, used_labels,
                            banner_h=banner_h, scale=0.42)
    for item in targets.get("commander_targets") or ():
        at = item.get("at") if isinstance(item, dict) else None
        if isinstance(at, (list, tuple)) and len(at) >= 2:
            tpt = _clamp_pt(at, w, h)
            cv2.drawMarker(canvas, tpt, COLOR_CENTER, cv2.MARKER_TILTED_CROSS, 10, 2)
            tname = str(item.get("name", "T")).replace("_", "")[:8]
            _draw_label(canvas, tname, tpt[0] + 8, tpt[1] + 4, COLOR_CENTER, used_labels,
                        banner_h=banner_h, scale=0.38)


def annotate_frame(image: np.ndarray, events: list[dict[str, Any]], *, frame_id: str = "") -> np.ndarray:
    """Draw battle layouts, vision match boxes, tap markers, swipe paths, and error banner."""
    canvas = image.copy()
    h, w = canvas.shape[:2]
    banner_h = min(30, h)
    canvas[:banner_h] = (canvas[:banner_h].astype(np.float32) * 0.28).astype(np.uint8)

    vision_hits = 0
    action_idx = 0
    plan_count = 0
    error_labels: list[str] = []
    phase = ""
    used_label_pos: list[tuple[int, int]] = []

    # Draw battle plan layers first so taps/matches render cleanly on top.
    for ev in events:
        if ev.get("type") == "battle_plan":
            plan_count += 1
            _draw_battle_plan(canvas, ev, w, h, banner_h, used_label_pos)

    for ev in events:
        if ev.get("phase"):
            phase = str(ev["phase"])
        kind = ev.get("type")
        if kind == "vision":
            for hit in ev.get("hits") or ():
                vision_hits += 1
                cx, cy = int(hit.get("x", 0)), int(hit.get("y", 0))
                bw, bh = max(4, int(hit.get("w", 20))), max(4, int(hit.get("h", 20)))
                x1, y1 = max(0, cx - bw // 2), max(0, cy - bh // 2)
                x2, y2 = min(w - 1, cx + bw // 2), min(h - 1, cy + bh // 2)
                cv2.rectangle(canvas, (x1, y1), (x2, y2), COLOR_VISION, 2)
                short = str(ev.get("name", "")).rsplit("/", 1)[-1]
                score = hit.get("score")
                label = f"{short} {score:.2f}" if isinstance(score, (int, float)) else short
                ty = max(banner_h + 14, y1 - 4)
                cv2.putText(canvas, label[:34], (x1, ty), cv2.FONT_HERSHEY_SIMPLEX, 0.45, COLOR_VISION, 1)
        elif kind == "action":
            akind = str(ev.get("kind", ""))
            ref = ev.get("ref")
            meta = ev.get("meta") or {}
            if akind in ("tap", "tap_once", "hold") and isinstance(ref, (list, tuple)) and len(ref) == 2:
                action_idx += 1
                pt = _clamp_pt(ref, w, h)
                cv2.circle(canvas, pt, 12, COLOR_TAP, 2)
                cv2.drawMarker(canvas, pt, COLOR_TAP, cv2.MARKER_CROSS, 10, 2)
                tag = f"#{action_idx} {akind}"
                if meta.get("template"):
                    tag += f" {str(meta['template']).rsplit('/', 1)[-1]}"
                _draw_label(canvas, tag[:36], pt[0] + 14, pt[1] + 4, COLOR_TAP, used_label_pos, banner_h=banner_h)
            elif akind == "tap_many" and isinstance(ref, list):
                for idx, raw_pt in enumerate(ref[:80], start=1):
                    if not isinstance(raw_pt, (list, tuple)) or len(raw_pt) != 2:
                        continue
                    pt = _clamp_pt(raw_pt, w, h)
                    cv2.circle(canvas, pt, 6, COLOR_TAP, 2)
                    if idx == 1 or idx == len(ref) or idx % 5 == 0:
                        cv2.putText(canvas, str(idx), (pt[0] + 7, max(banner_h + 12, pt[1])),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.4, COLOR_TAP, 1)
                action_idx += 1
            elif akind in ("swipe", "slide") and isinstance(ref, list) and len(ref) >= 2:
                action_idx += 1
                pts = [_clamp_pt(p, w, h) for p in ref if isinstance(p, (list, tuple)) and len(p) == 2]
                for p1, p2 in zip(pts, pts[1:]):
                    cv2.line(canvas, p1, p2, COLOR_SWIPE, 2)
                if pts:
                    cv2.circle(canvas, pts[0], 7, COLOR_SWIPE, -1)
                    cv2.circle(canvas, pts[-1], 11, COLOR_SWIPE, 2)
                    _draw_label(canvas, f"#{action_idx} {akind}", pts[-1][0] + 12, pts[-1][1],
                                COLOR_SWIPE, used_label_pos, banner_h=banner_h)
        elif kind in ("error", "marker"):
            error_labels.append(str(ev.get("reason", kind)))

    header = f"{frame_id} | acts={action_idx} hits={vision_hits}"
    if plan_count:
        header += f" plans={plan_count}"
    if phase:
        header += f" | {phase[:42]}"
    if error_labels:
        cv2.rectangle(canvas, (0, 0), (w - 1, h - 1), COLOR_ERROR, 3)
        header += f" | !{','.join(error_labels[:2])}"
    cv2.putText(canvas, header[:110], (8, min(20, max(12, banner_h - 8))),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, COLOR_ERROR if error_labels else COLOR_TEXT, 1)
    return canvas


def render_session(session_dir: Path, *, max_frames: int = 200) -> list[Path]:
    """Render annotated overlay images for interesting frames in ``session_dir``."""
    if max_frames <= 0:
        return []
    session_dir = Path(session_dir)
    frames_dir = session_dir / "frames"
    if not frames_dir.is_dir():
        return []
    events = trace.read_events(session_dir)
    by_frame: dict[str, list[dict[str, Any]]] = defaultdict(list)
    priority: dict[str, int] = defaultdict(int)
    order: list[str] = []
    seen: set[str] = set()
    for ev in events:
        fid = ev.get("frame_id")
        if not fid or not isinstance(fid, str):
            continue
        kind = ev.get("type")
        if kind in ("vision", "action", "battle_plan", "error", "marker"):
            by_frame[fid].append(ev)
            if fid not in seen:
                seen.add(fid)
                order.append(fid)
            if kind in ("error", "marker", "battle_plan"):
                priority[fid] = max(priority[fid], 3)
            elif kind == "action":
                priority[fid] = max(priority[fid], 2)
            elif ev.get("hits"):
                priority[fid] = max(priority[fid], 1)

    # Strictly prioritize tier 3 (error/marker/battle_plan) before tier 2 (actions) and tier 1 (vision).
    picked: list[str] = []
    for tier in (3, 2, 1):
        for fid in order:
            if priority[fid] == tier:
                picked.append(fid)
                if len(picked) >= max_frames:
                    break
        if len(picked) >= max_frames:
            break
    if not picked:
        return []

    out_dir = session_dir / "annotated"
    out_dir.mkdir(parents=True, exist_ok=True)

    def _render_one(fid: str) -> Path | None:
        src = _find_frame_file(frames_dir, fid)
        if src is None:
            return None
        img = imagefile.read(src, cv2.IMREAD_COLOR)
        if img is None:
            return None
        overlay = annotate_frame(img, by_frame[fid], frame_id=fid)
        dst = out_dir / f"{fid}.webp"
        return dst if imagefile.write(dst, overlay, [cv2.IMWRITE_WEBP_QUALITY, 85]) else None

    workers = min(4, os.cpu_count() or 2, len(picked))
    if workers > 1:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            written = [p for p in pool.map(_render_one, picked) if p is not None]
    else:
        written = [p for fid in picked if (p := _render_one(fid)) is not None]
    return written


def export_bundle(
    session_dir: Path,
    *,
    out: Path | None = None,
    redact: bool = True,
    templates: str | Path | None = None,
    render: bool = False,
    names: Iterable[str] = (),
    titles: Iterable[str] = (),
) -> Path:
    """Export ``session_dir`` to a zip archive, redacting text and screenshots by default."""
    session_dir = Path(session_dir).resolve()
    if not session_dir.is_dir():
        raise FileNotFoundError(f"trace session not found: {session_dir}")
    if not (session_dir / "summary.md").is_file():
        trace.write_summary(session_dir)
    if render:
        render_session(session_dir)

    suffix = "_redacted.zip" if redact else "_export.zip"
    target = Path(out).resolve() if out is not None else session_dir.parent / f"{session_dir.name}{suffix}"
    target.parent.mkdir(parents=True, exist_ok=True)

    scrub_names = list(names)
    scrub_titles = list(titles)
    scrub_words = logshare.private_words() if redact else []
    events_path = session_dir / "events.jsonl"
    parsed_events: list[tuple[str, Any]] | None = None
    if redact and events_path.is_file():
        parsed_events = []
        log_texts: list[str] = []
        for raw_line in events_path.read_text(encoding="utf-8", errors="replace").splitlines():
            if not raw_line.strip():
                continue
            try:
                obj = json.loads(raw_line)
            except ValueError:
                parsed_events.append((raw_line, None))
                log_texts.append(raw_line)
            else:
                parsed_events.append((raw_line, obj))
                if isinstance(obj, dict):
                    for field in ("msg", "message", "detail"):
                        val = obj.get(field)
                        if isinstance(val, str) and val:
                            log_texts.append(val)
        said_names, said_titles = logshare.names_in_log(log_texts)
        scrub_names.extend(said_names)
        scrub_titles.extend(said_titles)

    library = TemplateLibrary(str(templates)) if (redact and templates and Path(templates).is_dir()) else None
    prepared = redact_mod.prepare(library) if library is not None else None

    scrubber = (logshare.make_scrubber(names=scrub_names, words=scrub_words, titles=scrub_titles)
                if redact else None)

    def _scrub_str(content: str) -> str:
        return scrubber(content) if scrubber is not None else content

    def _scrub_obj(obj: Any) -> Any:
        if isinstance(obj, str):
            return _scrub_str(obj)
        if isinstance(obj, list):
            return [_scrub_obj(v) for v in obj]
        if isinstance(obj, dict):
            return {k: _scrub_obj(v) for k, v in obj.items()}
        return obj

    temp = target.with_name(f".{target.name}.tmp{os.getpid()}-{threading.get_ident()}")
    try:
        with zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for text_name in ("meta.json", "summary.md", "events.jsonl"):
                p = session_dir / text_name
                if not p.is_file():
                    continue
                if text_name == "events.jsonl" and redact and parsed_events is not None:
                    out_lines = [
                        json.dumps(_scrub_obj(obj), ensure_ascii=False) if obj is not None else _scrub_str(raw_line)
                        for raw_line, obj in parsed_events
                    ]
                    payload = ("\n".join(out_lines) + "\n") if out_lines else ""
                    zf.writestr(f"{session_dir.name}/{text_name}", payload.encode("utf-8"))
                    continue
                raw_text = p.read_text(encoding="utf-8", errors="replace")
                if text_name == "meta.json" and redact:
                    try:
                        data = _scrub_obj(json.loads(raw_text))
                        if isinstance(data, dict):
                            data["redacted"] = True
                        payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
                        zf.writestr(f"{session_dir.name}/{text_name}", payload.encode("utf-8"))
                        continue
                    except ValueError:
                        pass
                zf.writestr(f"{session_dir.name}/{text_name}", _scrub_str(raw_text).encode("utf-8"))

            areas_by_stem: dict[str, list[Any]] = {}
            workers = min(4, os.cpu_count() or 2)

            def _encode(img_path: Path, safe_img: np.ndarray) -> bytes | None:
                ext = img_path.suffix.lower() or ".webp"
                params = [cv2.IMWRITE_WEBP_QUALITY, 82] if ext == ".webp" else []
                ok, encoded = cv2.imencode(ext, safe_img, params)
                return encoded.tobytes() if ok else None

            def _process_frame(img_path: Path) -> tuple[str, str, list[Any], bytes] | None:
                img = imagefile.read(img_path, cv2.IMREAD_COLOR)
                if img is None:
                    return None
                blocked = redact_mod.block(img, prepared)
                areas = blocked.areas
                safe_img = blocked.image if isinstance(blocked.image, np.ndarray) else redact_mod.cover(img, areas)
                payload = _encode(img_path, safe_img)
                if payload is None:
                    return None
                return f"{session_dir.name}/frames/{img_path.name}", img_path.stem, areas, payload

            def _process_annotated(img_path: Path) -> tuple[str, bytes] | None:
                img = imagefile.read(img_path, cv2.IMREAD_COLOR)
                if img is None:
                    return None
                areas = areas_by_stem.get(img_path.stem)
                if areas is not None:
                    safe_img = redact_mod.cover(img, areas)
                else:
                    blocked = redact_mod.block(img, prepared)
                    safe_img = (blocked.image if isinstance(blocked.image, np.ndarray)
                                else redact_mod.cover(img, blocked.areas))
                payload = _encode(img_path, safe_img)
                return (f"{session_dir.name}/annotated/{img_path.name}", payload) if payload is not None else None

            def _write_item(sub: str, item: Any) -> None:
                if item is None:
                    return
                if sub == "frames":
                    arcname, stem, areas, payload = item
                    areas_by_stem[stem] = areas
                else:
                    arcname, payload = item
                zf.writestr(arcname, payload, compress_type=zipfile.ZIP_STORED)

            for sub in ("frames", "annotated"):
                folder = session_dir / sub
                if not folder.is_dir():
                    continue
                files = [p for p in sorted(folder.iterdir()) if p.is_file()]
                if not files:
                    continue
                if not redact:
                    for img_path in files:
                        zf.write(img_path, f"{session_dir.name}/{sub}/{img_path.name}",
                                 compress_type=zipfile.ZIP_STORED)
                    continue
                fn = _process_frame if sub == "frames" else _process_annotated
                if workers > 1 and len(files) > 1:
                    max_workers = min(workers, len(files))
                    max_in_flight = max_workers * 2
                    with ThreadPoolExecutor(max_workers=max_workers) as pool:
                        pending: deque = deque()
                        it = iter(files)
                        for _ in range(min(max_in_flight, len(files))):
                            pending.append(pool.submit(fn, next(it)))
                        while pending:
                            _write_item(sub, pending.popleft().result())
                            nxt = next(it, None)
                            if nxt is not None:
                                pending.append(pool.submit(fn, nxt))
                else:
                    for img_path in files:
                        _write_item(sub, fn(img_path))
        os.replace(temp, target)
    except Exception:
        temp.unlink(missing_ok=True)
        raise
    return target
