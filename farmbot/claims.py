"""What each COCFARM program on this PC plays: an emulator instance or a
Clash of Clans account is claimed by one program at a time.

Within one COCFARM, farms never share an instance or an account
(farmbot.instances). Two COCFARM programs open at once (a downloaded copy
and another, say) don't see each other's farms, so each claim is also a
small file in one folder for the whole PC, holding the claiming program's
process id and start time: a claim whose program has ended is taken over
(also when Windows has since given its id to another program).
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import re
import sys
import threading
import time
from pathlib import Path

from farmbot.config import DeviceConfig

log = logging.getLogger(__name__)

FOLDER = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "COCFARM" / "claims"
_kernel32 = None


def _k32():
    global _kernel32
    if _kernel32 is None:
        import ctypes
        from ctypes import wintypes

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        k32.GetExitCodeProcess.restype = wintypes.BOOL
        k32.GetProcessTimes.argtypes = [wintypes.HANDLE, ctypes.POINTER(ctypes.c_ulonglong),
                                        ctypes.POINTER(ctypes.c_ulonglong), ctypes.POINTER(ctypes.c_ulonglong),
                                        ctypes.POINTER(ctypes.c_ulonglong)]
        k32.GetProcessTimes.restype = wintypes.BOOL
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        k32.CloseHandle.restype = wintypes.BOOL
        _kernel32 = k32
    return _kernel32


def _as_int(value, default: int = 0) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return default


def _alive(pid: int) -> bool:
    """True if a program with this process id runs."""
    if pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        kernel = _k32()
        handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = wintypes.DWORD()
            return bool(kernel.GetExitCodeProcess(handle, ctypes.byref(code))) and code.value == 259  # STILL_ACTIVE
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _started(pid: int) -> int | None:
    """When the program with this process id started (Windows' creation
    time), or None when it can't be told."""
    if sys.platform != "win32" or pid <= 0:
        return None
    import ctypes

    kernel = _k32()
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        return None
    try:
        created, ended, kernel_time, user_time = (ctypes.c_ulonglong() for _ in range(4))
        if not kernel.GetProcessTimes(handle, ctypes.byref(created), ctypes.byref(ended),
                                      ctypes.byref(kernel_time), ctypes.byref(user_time)):
            return None
        return created.value
    finally:
        kernel.CloseHandle(handle)


def _holder(held: dict, pid: int) -> bool:
    """True if the claim ``held`` is another program's that still runs."""
    holder = _as_int(held.get("pid"))
    if not holder or holder == pid or not _alive(holder):
        return False
    started = held.get("started")
    return started is None or _started(holder) in (None, started)


def instance_name(cfg: DeviceConfig) -> str:
    """The claim's name for the emulator instance ``cfg`` plays."""
    from farmbot.instances import key_of

    which = cfg.ldplayer if cfg.mode == "ldplayer" else ""
    return f"instance {cfg.mode} {which} {key_of(cfg)}".lower()


def account_name(account: str) -> str:
    """The claim's name for ``account`` (so two farms never play it at once)."""
    return f"account {account}".lower()


def _path(name: str, folder: Path) -> Path:
    return folder / (re.sub(r"[^\w.-]+", "_", name).strip("_") + ".json")


def _read(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


@contextlib.contextmanager
def _claim_lock(path: Path):
    """Short cross-process lock around claim read-check-replace (2s wait, 30s stale expiry)."""
    lock_path = path.with_suffix(".lock")
    deadline = time.monotonic() + 2.0
    fd = None
    while True:
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            try:
                if time.time() - lock_path.stat().st_mtime > 30.0:
                    lock_path.unlink(missing_ok=True)
                    continue
            except OSError:
                pass
            if time.monotonic() >= deadline:
                break
            time.sleep(0.02)
        except OSError:
            break
    try:
        yield
    finally:
        if fd is not None:
            with contextlib.suppress(OSError):
                os.close(fd)
            with contextlib.suppress(OSError):
                lock_path.unlink(missing_ok=True)


def claim(name: str, farm: int, folder: Path | None = None, pid: int | None = None) -> int | None:
    """Claim ``name`` for this program's farm ``farm``. Returns the farm of
    another running COCFARM program that holds it (and claims nothing), or
    None once it's this program's."""
    folder = folder or FOLDER
    pid = os.getpid() if pid is None else pid
    path = _path(name, folder)
    try:
        folder.mkdir(parents=True, exist_ok=True)
        with _claim_lock(path):
            held = _read(path)
            if _holder(held, pid):
                return _as_int(held.get("farm"))
            temp = path.with_name(f".{path.name}.tmp{os.getpid()}-{threading.get_ident()}")
            try:
                temp.write_text(json.dumps({"pid": pid, "started": _started(pid), "farm": farm, "name": name}),
                                encoding="utf-8")
                os.replace(temp, path)
            except OSError:
                temp.unlink(missing_ok=True)
                raise
    except OSError as exc:  # (claims are a safety net: never stop a farm over one)
        log.info("Couldn't claim %s: %s", name, exc, extra={"file_only": True})
    return None


def release(name: str, folder: Path | None = None, pid: int | None = None) -> None:
    """Let go of ``name``, if this program holds it."""
    path = _path(name, folder or FOLDER)
    pid = os.getpid() if pid is None else pid
    if _as_int(_read(path).get("pid")) == pid:
        try:
            path.unlink()
        except OSError as exc:
            log.debug("Couldn't let go of %s (%s): %s", name, path, exc)


def played_elsewhere(mode: str, folder: Path | None = None, pid: int | None = None) -> int | None:
    """The farm of another running COCFARM program playing an instance of
    emulator ``mode`` ("mumu", "bluestacks", "ldplayer"), or None."""
    folder = folder or FOLDER
    pid = os.getpid() if pid is None else pid
    try:
        paths = [p for p in folder.glob(f"instance_{mode}*.json")
                 if p.stem == f"instance_{mode}" or p.stem.startswith(f"instance_{mode}_")]
    except OSError:
        return None
    for path in paths:
        held = _read(path)
        if _holder(held, pid):
            return _as_int(held.get("farm"))
    return None


def holder_elsewhere(name: str, folder: Path | None = None, pid: int | None = None) -> int | None:
    """The farm of another running COCFARM program holding ``name``, or None."""
    pid = os.getpid() if pid is None else pid
    held = _read(_path(name, folder or FOLDER))
    return _as_int(held.get("farm")) if _holder(held, pid) else None


def held_elsewhere(name: str, folder: Path | None = None, pid: int | None = None) -> bool:
    """True if another running COCFARM program holds ``name``."""
    return holder_elsewhere(name, folder, pid) is not None
