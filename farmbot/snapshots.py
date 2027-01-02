"""Settings as they were before a copy, a paste or a setup load: kept a week, to go back to.

Kept in ``settings_history.json`` beside the settings file, by profile:
``{"version": 1, "profiles": {name: [{"time": epoch, "label": text,
"values": {"section.key": old value}}]}}``. A snapshot holds only the
settings the action changed, so a restore puts back only those: a setting
changed by hand since stays. A profile with no name (no profiles yet) is
kept under "".
"""

from __future__ import annotations

import copy
import json
import logging
import os
import tempfile
import math
import time
import typing
from dataclasses import asdict, dataclass, fields, is_dataclass
from pathlib import Path
from typing import Any

from farmbot.config import Config, _merge, _two_spell_choices

log = logging.getLogger(__name__)

FILE = "settings_history.json"
KEEP_DAYS = 7
VERSION = 1
# This PC's own settings, every account's: never copied, so never compared or put back.
PC_SECTIONS = ("device", "regions", "notify", "profiles", "ai", "web", "storage")


def pc_only(path: str) -> bool:
    """Whether ``section.key`` is one of this PC's own settings (never compared, never put back)."""
    from farmbot.sharing import NOT_SHARED

    section, _, key = path.partition(".")
    return section in PC_SECTIONS or key in NOT_SHARED.get(section, ())


@dataclass
class Change:
    path: str  # "section.key"
    old: Any  # plain data (a nested setting as a table)
    new: Any


@dataclass
class Snapshot:
    time: float
    label: str
    values: dict[str, Any]  # "section.key" -> the value before


def _plain(value: Any) -> Any:
    return asdict(value) if is_dataclass(value) else copy.deepcopy(value)


def changes(old: Config, new: Config) -> list[Change]:
    """Each setting (``section.key``) whose value differs from ``old`` to ``new``."""
    found = []
    for section in fields(Config):
        before, after = getattr(old, section.name), getattr(new, section.name)
        for key in fields(before):
            if pc_only(f"{section.name}.{key.name}"):
                continue
            a, b = _plain(getattr(before, key.name)), _plain(getattr(after, key.name))
            if a != b:
                found.append(Change(f"{section.name}.{key.name}", a, b))
    return found


def path_for(config_path: str | Path) -> Path:
    """The history file for the settings file ``config_path``: beside the
    profiles, so every farm's window shares it."""
    from farmbot.accounts import Profiles

    return Profiles.beside(config_path).folder.parent / FILE


def _read(file: Path) -> dict[str, list[dict]]:
    try:
        data = json.loads(Path(file).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        log.warning("Settings history %s can't be read (%s): starting it again", file, exc)
        return {}
    profiles = data.get("profiles") if isinstance(data, dict) else None
    if not isinstance(profiles, dict):
        return {}
    return {name: [e for e in entries if _valid(e)] for name, entries in profiles.items()
            if isinstance(name, str) and isinstance(entries, list)}


def _valid(entry: Any) -> bool:
    return (isinstance(entry, dict) and isinstance(entry.get("time"), (int, float))
            and not isinstance(entry.get("time"), bool) and math.isfinite(entry["time"])
            and 0 <= entry["time"] <= time.time() + 86400
            and isinstance(entry.get("label"), str) and isinstance(entry.get("values"), dict))


def _pruned(profiles: dict[str, list[dict]], now: float) -> dict[str, list[dict]]:
    oldest = now - KEEP_DAYS * 86400
    kept = {name: [e for e in entries if e["time"] >= oldest] for name, entries in profiles.items()}
    return {name: entries for name, entries in kept.items() if entries}


def _write(file: Path, profiles: dict[str, list[dict]]) -> None:
    file = Path(file)
    text = json.dumps({"version": VERSION, "profiles": profiles}, ensure_ascii=False, indent=1)
    handle, temp = tempfile.mkstemp(prefix=file.name, suffix=".tmp", dir=file.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(text)
        os.replace(temp, file)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


def record(file: Path, profile: str, label: str, changed: list[Change], now: float | None = None) -> None:
    """Keeps the settings ``changed`` as they were before, for ``profile``. Raises OSError."""
    now = time.time() if now is None else now
    profiles = _read(file)
    profiles.setdefault(profile, []).append(
        {"time": now, "label": label, "values": {c.path: c.old for c in changed}})
    _write(file, _pruned(profiles, now))


def load(file: Path, profile: str, now: float | None = None) -> list[Snapshot]:
    """``profile``'s snapshots of the last week, newest first."""
    now = time.time() if now is None else now
    entries = _pruned(_read(file), now).get(profile, [])
    return [Snapshot(e["time"], e["label"], e["values"]) for e in sorted(entries, key=lambda e: -e["time"])]


def restored(config: Config, snap: Snapshot) -> tuple[Config, list[str]]:
    """``config`` with the snapshot's settings put back (a copy), and the
    settings it couldn't put back: gone, of another kind, or a value no
    longer allowed since an update. Interdependent settings are validated
    together first so cross-field pairs (e.g. ``bot.mode`` + ``stop_when_full``,
    or ``*_min`` + ``*_max``) restore cleanly; if the batch fails, each is
    checked on its own with a retry pass for cross-field pairs."""
    from farmbot.sharing import _as, _checked

    new = copy.deepcopy(config)
    skipped: list[str] = []
    hints_cache: dict[type, dict] = {}
    parsed: list[tuple[str, str, str, object]] = []

    def _apply_one(target_cfg: Config, section: str, key: str, path: str, value) -> None:
        current = getattr(getattr(target_cfg, section), key)
        if is_dataclass(current):
            if not isinstance(value, dict):
                raise ValueError(f"{path} isn't a table")
            put = copy.deepcopy(current)
            _merge(put, _checked(current, value, f"{path}."), f"{path}.")
        else:
            hints = hints_cache[type(getattr(target_cfg, section))]
            put = _as(hints[key], copy.deepcopy(value), path)
        setattr(getattr(target_cfg, section), key, put)

    batch = copy.deepcopy(new)
    for path, value in snap.values.items():
        section, _, key = path.partition(".")
        target = getattr(new, section, None)
        if is_dataclass(target):
            t_cls = type(target)
            if t_cls not in hints_cache:
                hints_cache[t_cls] = typing.get_type_hints(t_cls)
            hints = hints_cache[t_cls]
        else:
            hints = {}
        if pc_only(path) or key not in hints:
            log.info("Restore: %s skipped (not a setting now)", path)
            skipped.append(path)
            continue
        try:
            _apply_one(batch, section, key, path, value)
        except (ValueError, TypeError) as exc:
            log.info("Restore: %s skipped (%s)", path, exc)
            skipped.append(path)
            continue
        parsed.append((path, section, key, value))
    if not parsed:
        return new, skipped
    try:
        _two_spell_choices(batch.attack)
        batch.validate()
        return batch, skipped
    except (ValueError, TypeError):
        pass
    # Batch validation failed: isolate bad fields while retrying cross-field pairs after the rest apply.
    deferred: list[tuple[str, str, str, object, Exception]] = []
    for path, section, key, value in parsed:
        trial = copy.deepcopy(new)
        try:
            _apply_one(trial, section, key, path, value)
            _two_spell_choices(trial.attack)
            trial.validate()
        except (ValueError, TypeError) as exc:
            deferred.append((path, section, key, value, exc))
            continue
        new = trial
    for path, section, key, value, first_exc in deferred:
        trial = copy.deepcopy(new)
        try:
            _apply_one(trial, section, key, path, value)
            _two_spell_choices(trial.attack)
            trial.validate()
        except (ValueError, TypeError):
            log.info("Restore: %s skipped (%s)", path, first_exc)
            skipped.append(path)
            continue
        new = trial
    return new, skipped


def rename(file: Path, old: str, new: str) -> None:
    profiles = _read(file)
    if old not in profiles:
        return
    profiles[new] = profiles.get(new, []) + profiles.pop(old)
    _write(file, profiles)


def forget(file: Path, profile: str) -> None:
    profiles = _read(file)
    if profiles.pop(profile, None) is not None:
        _write(file, profiles)
