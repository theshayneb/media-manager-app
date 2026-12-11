"""Start with Windows (the user's request): Media Manager starts in the tray when you sign in.

An entry in the user's Run key (HKCU, no admin needed), written at every start of the installed app so it always
points at this exe (also after an update or after moving the folder), and removed when it's turned off (tray menu
› Start with Windows). Windows' own Settings › Apps › Startup can also switch it off.
"""

from __future__ import annotations

import sys

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "Media Manager"
TRAY_ARG = "--tray"


def command(exe: str | None = None) -> str:
    return f'"{exe or sys.executable}" {TRAY_ARG}'


def available() -> bool:
    """Only the installed (frozen) app on Windows: from source there's no exe to start."""
    return sys.platform == "win32" and bool(getattr(sys, "frozen", False))


def is_on() -> bool:
    if not available():
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _type = winreg.QueryValueEx(key, NAME)
        return bool(value)
    except OSError:
        return False


def apply(on: bool) -> None:
    """Write (or remove) the Run entry. Errors are ignored: it's only a convenience."""
    if not available():
        return
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if on:
                winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, command())
            else:
                try:
                    winreg.DeleteValue(key, NAME)
                except FileNotFoundError:
                    pass
    except OSError:
        pass
