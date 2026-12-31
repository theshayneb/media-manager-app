"""Opening a file in its Windows program (the button says "Open in External Editor": the user's request, 0.7.87), or in
another one chosen from Windows' own "Open with" list."""

from __future__ import annotations

import os
import sys


def app_name(path: str) -> str:
    """The name of the program Windows opens this kind of file in ("PhotoCraft"); "" if unknown."""
    if sys.platform != "win32":
        return ""
    import ctypes
    from ctypes import wintypes

    ext = os.path.splitext(path)[1] or path
    try:
        query = ctypes.windll.shlwapi.AssocQueryStringW
        query.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPWSTR,
                          ctypes.POINTER(wintypes.DWORD)]
        size = wintypes.DWORD(512)
        buffer = ctypes.create_unicode_buffer(size.value)
        if query(0, 4, ext, None, buffer, ctypes.byref(size)) != 0:  # 4 = ASSOCSTR_FRIENDLYAPPNAME
            return ""
        return buffer.value.strip()
    except (OSError, AttributeError):
        return ""


def open_label(_path: str) -> str:
    return "Open"  # (the user's request, 0.7.96: just "Open", with the top bar's Open icon; no program named)


def open_file(path: str) -> None:
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices

    QDesktopServices.openUrl(QUrl.fromLocalFile(path))


def open_with(path: str) -> None:
    """Windows' "Open with" list for this file."""
    if sys.platform == "win32":
        from photo_manager.core.winshell import open_with as windows_open_with

        windows_open_with(path)  # (Windows' own dialog; 0.7.154)
    else:
        open_file(path)
