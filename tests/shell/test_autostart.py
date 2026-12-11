"""Start with Windows: a Run entry for the installed app, switched in the tray menu."""

import sys
import types

from PySide6.QtWidgets import QApplication

from media_manager import autostart
from media_manager.settings import MediaSettings
from tests.shell.test_window import _music_folders, _wait


class FakeWinreg(types.SimpleNamespace):
    def __init__(self):
        super().__init__(HKEY_CURRENT_USER=1, KEY_SET_VALUE=2, REG_SZ=1, values={})

    def OpenKey(self, *_a):  # noqa: N802
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False

    def SetValueEx(self, _key, name, _r, _t, value):  # noqa: N802
        self.values[name] = value

    def DeleteValue(self, _key, name):  # noqa: N802
        if name not in self.values:
            raise FileNotFoundError
        del self.values[name]

    def QueryValueEx(self, _key, name):  # noqa: N802
        if name not in self.values:
            raise FileNotFoundError
        return self.values[name], 1


def test_run_entry(monkeypatch):
    reg = FakeWinreg()
    monkeypatch.setitem(sys.modules, "winreg", reg)
    monkeypatch.setattr(autostart, "available", lambda: True)
    monkeypatch.setattr(sys, "executable", r"C:\Apps\Media Manager\MediaManager.exe")
    autostart.apply(True)
    assert reg.values["Media Manager"] == r'"C:\Apps\Media Manager\MediaManager.exe" --tray'
    assert autostart.is_on()
    autostart.apply(False)
    assert "Media Manager" not in reg.values and not autostart.is_on()
    autostart.apply(False)  # already off: fine


def test_tray_menu_switch(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    _music_folders(tmp_path)
    applied = []
    monkeypatch.setattr(autostart, "apply", applied.append)
    from media_manager.app import build_window

    win = build_window()
    assert win.media.start_with_windows and applied == [True]  # on by default, written at start
    assert not win.autostart_toggle.isVisible()  # running from source: nothing to start
    win.autostart_toggle.setChecked(False)
    assert applied[-1] is False and MediaSettings.load().start_with_windows is False
    _wait(lambda: False, 0.3)
    win.close()
