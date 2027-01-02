"""Bug 39: the printer and its Preferences are kept between runs (printer_setup)."""
from types import SimpleNamespace

import pytest

from media_manager import printer_setup


@pytest.fixture(autouse=True)
def not_windows(monkeypatch):
    """As off Windows, also on the user's PC: these tests made their pretend Preferences its real printer's default."""
    monkeypatch.setattr(printer_setup, "sys", SimpleNamespace(platform="linux"))


def _devmode(extra: bytes = b"canon") -> bytes:
    head = bytearray(220)
    head[:14] = "Canon".encode("utf-16-le") + b"\0" * 4
    head[68:70] = (220).to_bytes(2, "little")
    head[70:72] = len(extra).to_bytes(2, "little")
    return bytes(head) + extra


def test_devmode_saved_and_read_back():
    dm = _devmode()
    assert printer_setup.devmode_size(dm) == len(dm)
    assert printer_setup.unpack(printer_setup.pack(dm)) == dm
    assert printer_setup.unpack("") == b"" and printer_setup.unpack("not base64!") == b""
    assert printer_setup.unpack(printer_setup.pack(dm[:-1])) == b""  # cut short: not used


def test_off_windows_nothing_happens(tmp_path):
    from PySide6.QtPrintSupport import QPrinter
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    printer = QPrinter()
    assert printer_setup.capture(printer) == b""
    assert printer_setup.restore(printer, "Canon iP8700 series", _devmode()) is False


def test_ok_in_the_print_dialog_saves_the_printer(monkeypatch):
    from PySide6.QtPrintSupport import QPrintDialog, QPrinter
    from PySide6.QtWidgets import QApplication, QDialog

    from media_manager import print_sheet_window

    QApplication.instance() or QApplication([])
    saved = []
    media = SimpleNamespace(printer_name="", printer_setup="", save=lambda: saved.append(1))
    printer = QPrinter()
    monkeypatch.setattr(QPrinter, "printerName", lambda self: "Canon iP8700 series")
    monkeypatch.setattr(QPrinter, "outputFormat", lambda self: QPrinter.OutputFormat.NativeFormat)
    monkeypatch.setattr(printer_setup, "capture", lambda p: _devmode())
    monkeypatch.setattr(QPrintDialog, "exec", lambda self: QDialog.DialogCode.Rejected)
    assert not print_sheet_window.ask_printer(printer, None, media) and not saved  # Cancel: nothing kept
    monkeypatch.setattr(QPrintDialog, "exec", lambda self: QDialog.DialogCode.Accepted)
    assert print_sheet_window.ask_printer(printer, None, media)
    assert media.printer_name == "Canon iP8700 series" and saved
    assert printer_setup.unpack(media.printer_setup) == _devmode()


def test_making_the_preferences_the_default_is_harmless_off_windows():
    """Bug 43: the Preferences also become the user's Windows default for the printer (a no-op here)."""
    assert printer_setup.save_as_default("Canon iP8700 series", _devmode()) is False
    assert printer_setup.save_as_default("", b"") is False
