"""Photos' status bar says how far the tag reading has got (0.7.109, the user's request)."""
from PySide6.QtWidgets import QApplication

from tests.shell.test_window import _music_folders, _wait


def test_reading_status(tmp_path):
    from PIL import Image

    QApplication.instance() or QApplication([])
    from media_manager.app import build_window

    _music_folders(tmp_path)
    pics = tmp_path / "pics"
    pics.mkdir()
    for n in range(5):
        Image.new("RGB", (8, 8)).save(pics / f"p{n}.png")
    win = build_window()
    win.show()
    win.show_kind("photos")
    _wait(lambda: False, 0.5)
    status = win.reading_status
    assert status.label.parent() is not None and status.label in win.photos.statusBar().findChildren(type(status.label))
    win.photos.open_folder(str(pics))
    assert _wait(lambda: status.label.text() == "All tags read", 10)
    assert status.total == 5 and status.done == 5
    # while reading: "Reading tags… N of M"; online-only photos are counted when it's done
    status.done = 2
    assert status.text() == "Reading tags… 2 of 5"
    status.done = 5
    win.photos.model.skip_reading = lambda path: path.endswith("p1.png")
    assert status.text() == "All tags read · 1 online-only not read"
    win.photos.model.skip_reading = None
    win.close()
