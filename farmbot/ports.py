"""Which program is listening on a port (Windows).

An emulator picks its ADB port itself: LDPlayer's instance N always uses
5555 + 2N, and BlueStacks takes 5555 when it's free. With two emulators
open, the one that started first holds the port and the other has no
connection, so before connecting the bot looks at who holds its port.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from farmbot.device import CONSOLE_TEXT, NO_WINDOW

_kernel32 = None


def _k32():
    global _kernel32
    if _kernel32 is None:
        import ctypes
        from ctypes import wintypes

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                   ctypes.POINTER(wintypes.DWORD)]
        k32.QueryFullProcessImageNameW.restype = wintypes.BOOL
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        k32.CloseHandle.restype = wintypes.BOOL
        _kernel32 = k32
    return _kernel32


def listening_pid(port: int, netstat: str | None = None) -> int | None:
    """The process listening on TCP ``port``, from ``netstat -ano``."""
    if netstat is None:
        if sys.platform != "win32":
            return None
        try:
            netstat = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, **CONSOLE_TEXT,
                                     timeout=15, check=False, creationflags=NO_WINDOW).stdout
        except (OSError, subprocess.SubprocessError):
            return None
    suffix = f":{port}"
    for line in netstat.splitlines():
        parts = line.split()
        # TCP  0.0.0.0:5555  0.0.0.0:0  LISTENING  38652
        # The state is in Windows' language ("ABHÖREN", "IN ASCOLTO"), so a
        # listening port is told by its remote end: port 0, which a connection never has.
        if (len(parts) >= 5 and parts[0].upper() == "TCP" and parts[1].endswith(suffix)
                and parts[2].endswith(":0") and parts[-1].isdigit()):
            pid = int(parts[-1])
            if pid > 0:
                return pid
    return None


def process_path(pid: int) -> Path | None:
    """The program file of process ``pid``."""
    if sys.platform != "win32" or pid <= 0:
        return None
    import ctypes
    from ctypes import wintypes

    kernel32 = _k32()
    handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        buf_len = 1024
        for _ in range(3):
            size = wintypes.DWORD(buf_len)
            buffer = ctypes.create_unicode_buffer(buf_len)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
                return Path(buffer.value) if buffer.value else None
            if ctypes.get_last_error() != 122:  # ERROR_INSUFFICIENT_BUFFER
                return None
            buf_len *= 4
        return None
    finally:
        kernel32.CloseHandle(handle)


def owner(port: int) -> Path | None:
    """The program listening on ``port``, or ``None`` if nothing is (or it
    can't be told)."""
    pid = listening_pid(port)
    return process_path(pid) if pid else None
