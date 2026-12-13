"""The Print sheet basket (the user's approved mock-up): * puts the selected photos in (or takes them out), from any
folder; Print shows how many wait and Print sheet opens with them; only the photos that go on a printed or saved
sheet leave it, the left-over ones stay (the user's rule)."""

import os
import time

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication


def _wait(cond, seconds=5.0):
    end = time.time() + seconds
    while time.time() < end:
        QApplication.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return cond()


def _window(tmp_path):
    QApplication.instance() or QApplication([])
    from music_manager.core.settings import Settings as MusicSettings

    m = MusicSettings.load()
    for name in ("Review", "Library"):
        (tmp_path / name).mkdir()
    m.review_folder, m.library_folder = str(tmp_path / "Review"), str(tmp_path / "Library")
    m.save()
    from media_manager.app import build_window

    win = build_window()
    win.show()
    _wait(lambda: False, 0.3)
    return win


def test_the_basket_keeps_photos_from_two_folders_until_they_are_printed(tmp_path, monkeypatch):
    pl, cam = tmp_path / "Project Life", tmp_path / "Camera Roll"
    for folder in (pl, cam):
        folder.mkdir()
    for p in (pl / "a - 3x4 No.jpg", pl / "b - 3x4 No.jpg", cam / "c.jpg"):
        Image.new("RGB", (1800, 2400)).save(p)  # 3 × 4 in at 600 DPI
    win = _window(tmp_path)
    photos, basket = win.photos, win.basket
    win.media.print_folder = str(pl)
    photos.open_folder(str(pl))
    assert _wait(lambda: len(photos.model.all_items) == 2)
    photos.grid.select_paths([str(pl / "a - 3x4 No.jpg")])
    QTest.keyClick(photos.grid, Qt.Key.Key_Asterisk)
    assert basket.has(str(pl / "a - 3x4 No.jpg")) and photos.print_action.iconText() == "Print (1)"
    photos.open_folder(str(cam))  # another folder: the basket keeps it
    assert _wait(lambda: len(photos.model.all_items) == 1)
    photos.grid.select_paths([str(cam / "c.jpg")])
    QTest.keyClick(photos.grid, Qt.Key.Key_Asterisk, Qt.KeyboardModifier.ShiftModifier)  # (Shift+8)
    assert photos.print_action.iconText() == "Print (2)" and win.media.print_basket == [
        str(pl / "a - 3x4 No.jpg"), str(cam / "c.jpg")]
    QTest.keyClick(photos.grid, Qt.Key.Key_Asterisk)  # * again: out
    assert not basket.has(str(cam / "c.jpg")) and photos.print_action.iconText() == "Print (1)"
    QTest.keyClick(photos.grid, Qt.Key.Key_Asterisk)
    photos.grid.viewport().grab()  # (the basket mark draws)

    # Print sheet opens with the basket's photos (from both folders) and the selected one
    from media_manager import print_sheet_window

    opened = []
    monkeypatch.setattr(print_sheet_window.PrintSheetWindow, "exec", lambda self: opened.append(self) or 0)
    photos.grid.clearSelection()
    print_sheet_window.open_print_sheet(photos, win.media)
    sheet = opened[0]
    assert sorted(os.path.basename(p.path) for p in sheet.pieces) == ["a - 3x4 No.jpg", "c.jpg"]
    # only what went on the sheet leaves the basket: one left over stays
    sheet.sheets[0].placed = [p for p in sheet.sheets[0].placed if p.piece.path.endswith("c.jpg")]
    sheet._out_of_basket()
    assert win.media.print_basket == [str(pl / "a - 3x4 No.jpg")] and photos.print_action.iconText() == "Print (1)"

    # moved or renamed, it stays in the basket
    photos.open_folder(str(pl))
    assert _wait(lambda: len(photos.model.all_items) == 2)
    from photo_manager.core import fileops

    changed, _f = fileops.move([str(pl / "a - 3x4 No.jpg")], str(cam))
    assert _wait(lambda: win.media.print_basket == [str(cam / "a - 3x4 No.jpg")])
    photos.model.rename_paths({str(cam / "a - 3x4 No.jpg"): str(cam / "z.jpg")})
    assert win.media.print_basket == [str(cam / "z.jpg")]
    # a photo deleted elsewhere is let go
    assert basket.paths() == [] and photos.print_action.iconText() == "Print"
    win.close()
