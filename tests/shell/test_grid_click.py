"""Bug 35: a click on the first photo of a group sometimes did nothing (no selection) until something else was
done. A plain click now always selects the shown photo under it, whatever Qt's own hit test says."""

import os
import time

from PIL import Image
from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication


def _settle(app, seconds=0.3):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


def test_a_click_selects_the_first_photo_of_a_group(tmp_path):
    app = QApplication.instance() or QApplication([])
    from photo_manager.ui.grid import GroupHeader, Item, PhotoModel, ThumbGrid

    for sub in ("A", "B"):
        (tmp_path / "pics" / sub).mkdir(parents=True)
        for n in range(3):
            Image.new("RGB", (40, 30)).save(tmp_path / "pics" / sub / f"{sub}{n}.jpg")
    model = PhotoModel(tmp_path / "thumbs")
    model.group_by = "folder"
    grid = ThumbGrid(model)
    grid.resize(700, 600)
    grid.show()
    model.load_folder(str(tmp_path / "pics"))
    _settle(app)
    firsts = [row for row in range(1, len(model.rows))
              if isinstance(model.rows[row], Item) and isinstance(model.rows[row - 1], GroupHeader)]
    assert len(firsts) == 2
    grid.indexAt = lambda pos: QModelIndex()  # Qt's hit test missing the photo
    for row in firsts:
        centre = grid.visualRect(model.index(row)).center()
        QTest.mouseClick(grid.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, centre)
        assert grid.selected_paths() == [model.rows[row].path] and grid.current_path() == model.rows[row].path
    # Ctrl+click still adds; a click on a group's heading still folds it
    del grid.indexAt
    first = grid.visualRect(model.index(firsts[0])).center()
    QTest.mouseClick(grid.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier, first)
    assert len(grid.selected_paths()) == 2
    heading = grid.visualRect(model.index(0)).center()
    QTest.mouseClick(grid.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, heading)
    assert model.rows[0].title in model.collapsed
    assert os.path.basename(model.rows[firsts[0]].path) == "A0.jpg"
    grid.close()
