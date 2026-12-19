"""The printer and its Preferences (paper, colour correction off…) kept between runs of the app (Bug 39).

Windows keeps what's chosen in the print dialog's Preferences in a DEVMODE that Qt holds in memory only, so after a
restart (an update, Windows starting) every print began from Windows' defaults again. Qt's Windows print engine
exports `globalDevMode` / `setGlobalDevMode` (what its own print dialog uses): after the dialog the DEVMODE is copied
out and saved (settings.printer_name / printer_setup, base64), and handed back to a new printer at the next start,
checked first by the printer's own driver (DocumentProperties) so a changed driver can't get a bad one.
No Qt widgets here; everything is a no-op off Windows or if anything is missing."""

from __future__ import annotations

import base64
import sys

GET = "?globalDevMode@QWin32PrintEngine@@QEAAPEAXXZ"
SET = "?setGlobalDevMode@QWin32PrintEngine@@QEAAXPEAX0@Z"
DM_OUT_BUFFER, DM_IN_BUFFER = 2, 8
SIZE_AT = 68  # DEVMODEW: dmDeviceName (32 wide chars), dmSpecVersion, dmDriverVersion, then dmSize, dmDriverExtra


def devmode_size(head: bytes) -> int:
    """A DEVMODEW's whole size from its first bytes: dmSize + dmDriverExtra (the driver's own settings after it)."""
    if len(head) < SIZE_AT + 4:
        return 0
    return int.from_bytes(head[SIZE_AT:SIZE_AT + 2], "little") + int.from_bytes(head[SIZE_AT + 2:SIZE_AT + 4], "little")


def pack(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def unpack(text: str) -> bytes:
    try:
        data = base64.b64decode(text.encode("ascii"), validate=True)
    except (ValueError, UnicodeEncodeError):
        return b""
    return data if devmode_size(data) == len(data) and data else b""


def _engine(printer):  # type: ignore[no-untyped-def]
    """The address of the printer's QWin32PrintEngine (its paint engine: QAlphaPaintEngine is its first base)."""
    from PySide6.QtGui import QPaintEngine
    from shiboken6 import Shiboken

    engine = printer.paintEngine()
    if engine is None or engine.type() != QPaintEngine.Type.Windows:
        return None
    return Shiboken.getCppPointer(engine)[0]


def _functions():  # type: ignore[no-untyped-def]
    import ctypes
    import os

    import PySide6

    folder = os.path.dirname(PySide6.__file__)
    dll = ctypes.WinDLL(os.path.join(folder, "Qt6PrintSupport.dll"))
    get = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p)((GET, dll))
    put = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)((SET, dll))
    return get, put


def _kernel():  # type: ignore[no-untyped-def]
    import ctypes
    from ctypes import wintypes

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.GlobalLock.restype = ctypes.c_void_p
    k.GlobalLock.argtypes = [ctypes.c_void_p]
    k.GlobalUnlock.argtypes = [ctypes.c_void_p]
    k.GlobalAlloc.restype = ctypes.c_void_p
    k.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    k.GlobalFree.argtypes = [ctypes.c_void_p]
    return k


def capture(printer) -> bytes:  # type: ignore[no-untyped-def]
    """The DEVMODE the printer uses now (after the print dialog), or b"" if it can't be had."""
    if sys.platform != "win32":
        return b""
    try:
        import ctypes

        address = _engine(printer)
        if not address:
            return b""
        get, _put = _functions()
        handle = get(address)
        if not handle:
            return b""
        k = _kernel()
        p = k.GlobalLock(handle)
        if not p:
            return b""
        try:
            size = devmode_size(ctypes.string_at(p, SIZE_AT + 4))
            return ctypes.string_at(p, size) if size else b""
        finally:
            k.GlobalUnlock(handle)
    except Exception:  # noqa: BLE001 - never stop a print over this
        return b""


def _checked(name: str, data: bytes) -> bytes:
    """The saved DEVMODE merged by the printer's driver into one it accepts now (b"" if it won't)."""
    import ctypes
    from ctypes import wintypes

    w = ctypes.WinDLL("winspool.drv", use_last_error=True)
    w.OpenPrinterW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.HANDLE), ctypes.c_void_p]
    w.DocumentPropertiesW.argtypes = [wintypes.HWND, wintypes.HANDLE, wintypes.LPCWSTR,
                                      ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD]
    w.DocumentPropertiesW.restype = wintypes.LONG
    w.ClosePrinter.argtypes = [wintypes.HANDLE]
    handle = wintypes.HANDLE()
    if not w.OpenPrinterW(name, ctypes.byref(handle), None):
        return b""
    try:
        size = w.DocumentPropertiesW(None, handle, name, None, None, 0)
        if size <= 0:
            return b""
        out = ctypes.create_string_buffer(size)
        given = ctypes.create_string_buffer(data, len(data))
        if w.DocumentPropertiesW(None, handle, name, out, given, DM_IN_BUFFER | DM_OUT_BUFFER) < 0:
            return b""
        return out.raw[:devmode_size(out.raw)] or b""
    finally:
        w.ClosePrinter(handle)


def restore(printer, name: str, data: bytes) -> bool:  # type: ignore[no-untyped-def]
    """The saved printer chosen again with its saved Preferences; False if it isn't there or anything fails."""
    if sys.platform != "win32" or not name:
        return False
    try:
        import ctypes

        from PySide6.QtPrintSupport import QPrinterInfo

        if name not in QPrinterInfo.availablePrinterNames():
            _log(f"at start: {name!r} isn't installed")
            return False
        printer.setPrinterName(name)
        if not data:
            return True
        good = _checked(name, data)
        address = _engine(printer)
        if not good or not address:
            _log(f"at start: {name!r}, driver took the Preferences: {bool(good)}, engine: {bool(address)}")
            return True
        k = _kernel()
        handle = k.GlobalAlloc(0x0042, len(good))  # GHND; Qt keeps it from now on (as its print dialog's)
        if not handle:
            return True
        p = k.GlobalLock(handle)
        ctypes.memmove(p, good, len(good))
        k.GlobalUnlock(handle)
        _get, put = _functions()
        put(address, None, handle)
        _log(f"at start: {name!r}, Preferences {len(good)} bytes given back")
        return True
    except Exception as exc:  # noqa: BLE001 - the printer as Windows sets it up, as before
        _log(f"at start: {name!r} not given back: {exc}")
        return False


def _log(text: str) -> None:
    """What happened to the printer's Preferences, kept in cache_dir()/printer.log (for finding out why they didn't
    stick on a PC: Windows printers can't be tried here)."""
    try:
        import time

        from .settings import cache_dir

        path = cache_dir() / "printer.log"
        path.parent.mkdir(parents=True, exist_ok=True)
        old = path.read_text(encoding="utf-8").splitlines()[-200:] if path.exists() else []
        path.write_text("\n".join([*old, time.strftime("%Y-%m-%d %H:%M:%S ") + text]) + "\n", encoding="utf-8")
    except OSError:
        pass


def save_as_default(name: str, data: bytes) -> bool:
    """The Preferences made this user's own default for the printer (Windows' Printing preferences, PRINTER_INFO_9:
    no admin needed), so a new print starts from them even where Qt's own copy isn't taken back (Bug 43)."""
    if sys.platform != "win32" or not name or not data:
        return False
    try:
        import ctypes
        from ctypes import wintypes

        good = _checked(name, data) or data
        w = ctypes.WinDLL("winspool.drv", use_last_error=True)
        w.OpenPrinterW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.HANDLE), ctypes.c_void_p]
        w.SetPrinterW.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
        w.ClosePrinter.argtypes = [wintypes.HANDLE]
        handle = wintypes.HANDLE()
        if not w.OpenPrinterW(name, ctypes.byref(handle), None):
            return False
        try:
            buffer = ctypes.create_string_buffer(good, len(good))
            info = ctypes.c_void_p(ctypes.addressof(buffer))  # PRINTER_INFO_9 = { DEVMODEW *pDevMode }
            return bool(w.SetPrinterW(handle, 9, ctypes.byref(info), 0))
        finally:
            w.ClosePrinter(handle)
    except Exception:  # noqa: BLE001 - never stop a print over this
        return False


def remember(printer, media) -> None:  # type: ignore[no-untyped-def]
    """After the print dialog's OK: the printer and its Preferences saved for the next time the app starts."""
    from PySide6.QtPrintSupport import QPrinter

    name = printer.printerName()
    if not name or printer.outputFormat() != QPrinter.OutputFormat.NativeFormat:
        return  # (a PDF isn't a printer)
    data = capture(printer)
    default = save_as_default(name, data)
    _log(f"after the dialog: {name!r}, Preferences {len(data)} bytes, made the default: {default}")
    media.printer_name = name
    media.printer_setup = pack(data) if data else ""
    try:
        media.save()
    except (OSError, AttributeError):
        pass
