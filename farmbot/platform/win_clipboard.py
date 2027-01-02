"""The Windows PC's clipboard, which the emulator passes the game's copies
on to (``farmbot/tasks/export.py`` reads the village export from it).

Its Windows APIs are only loaded when it's used (``ctypes.windll``), so
importing this module is safe anywhere; off Windows it's never available.
"""

from __future__ import annotations

import contextlib
import sys
import time
from typing import Iterator

CLIPBOARD_RETRY = 0.05  # another program may have the clipboard open for a moment


class WindowsClipboard:
    """The PC's clipboard (text only)."""

    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002

    def available(self) -> bool:
        """On Windows only."""
        return sys.platform == "win32"

    _cached_api: tuple | None = None

    def _api(self):
        if WindowsClipboard._cached_api is not None:
            return WindowsClipboard._cached_api
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        user32.OpenClipboard.argtypes = [wintypes.HWND]
        user32.OpenClipboard.restype = wintypes.BOOL
        user32.CloseClipboard.argtypes = []
        user32.CloseClipboard.restype = wintypes.BOOL
        user32.EmptyClipboard.argtypes = []
        user32.EmptyClipboard.restype = wintypes.BOOL
        user32.GetClipboardData.restype = wintypes.HANDLE
        user32.GetClipboardData.argtypes = [wintypes.UINT]
        user32.SetClipboardData.restype = wintypes.HANDLE
        user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
        user32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
        user32.IsClipboardFormatAvailable.restype = wintypes.BOOL
        kernel32.GlobalLock.restype = ctypes.c_void_p
        kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
        kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
        kernel32.GlobalUnlock.restype = wintypes.BOOL
        kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
        kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
        kernel32.GlobalFree.restype = wintypes.HGLOBAL
        kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
        WindowsClipboard._cached_api = (ctypes, user32, kernel32)
        return WindowsClipboard._cached_api

    @contextlib.contextmanager
    def _open(self, user32) -> Iterator[bool]:
        for _ in range(20):  # another program may have it open for a moment
            if user32.OpenClipboard(None):
                try:
                    yield True
                finally:
                    user32.CloseClipboard()
                return
            time.sleep(CLIPBOARD_RETRY)
        yield False

    def text(self) -> str | None:
        """The clipboard's text (None: no text on it, or it stayed busy for about a second)."""
        if not self.available():
            return None
        ctypes, user32, kernel32 = self._api()
        with self._open(user32) as opened:
            if not opened or not user32.IsClipboardFormatAvailable(self.CF_UNICODETEXT):
                return None
            handle = user32.GetClipboardData(self.CF_UNICODETEXT)
            if not handle:
                return None
            pointer = kernel32.GlobalLock(handle)
            if not pointer:
                return None
            try:
                return ctypes.wstring_at(pointer)
            finally:
                kernel32.GlobalUnlock(handle)

    def set_text(self, text: str) -> bool:
        """Replaces what's on the clipboard with ``text``. False if it stayed busy or memory ran out."""
        if not self.available():
            return False
        ctypes, user32, kernel32 = self._api()
        data = ctypes.create_unicode_buffer(text)
        size = ctypes.sizeof(data)
        with self._open(user32) as opened:
            if not opened:
                return False
            handle = kernel32.GlobalAlloc(self.GMEM_MOVEABLE, size)
            if not handle:
                return False
            pointer = kernel32.GlobalLock(handle)
            if not pointer:
                kernel32.GlobalFree(handle)
                return False
            try:
                ctypes.memmove(pointer, data, size)
            finally:
                kernel32.GlobalUnlock(handle)
            if not user32.EmptyClipboard() or not user32.SetClipboardData(self.CF_UNICODETEXT, handle):
                kernel32.GlobalFree(handle)
                return False
            return True
