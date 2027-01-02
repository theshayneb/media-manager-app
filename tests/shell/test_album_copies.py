"""The blue album mark: a photo whose print copy is in the Project Life folder (the user's approved mock-up, B)."""
from PIL import Image
from PySide6.QtCore import QRect
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

from media_manager.album_copies import copies_in, originals


def test_originals_from_copy_names():
    assert originals("IMG_2041 - 3x4 Border.jpg") == {"img_2041"}
    assert originals("PXL_1 - 3x4 Border - 4x4 No.jpg") == {"pxl_1", "pxl_1 - 3x4 border"}
    assert originals("3x4 - Joy - 12-06-2026.jpg") == set()  # a card
    assert originals("Beach.jpg") == set()
    assert originals("IMG_1 - 1.5x1.5 No.jpg") == {"img_1"}  # Print size's Free


def test_copies_in_the_folder_and_one_level_down(tmp_path):
    (tmp_path / "Week 50").mkdir()
    (tmp_path / "Week 50" / "deeper").mkdir()
    for p in ("IMG_1 - 3x4 Border.jpg", "Week 50/IMG_2 - 4x4 No.jpg", "Week 50/deeper/IMG_3 - 4x4 No.jpg"):
        (tmp_path / p).write_bytes(b"")
    assert copies_in(str(tmp_path)) == {"img_1", "img_2"}
    assert copies_in(str(tmp_path / "missing")) == set()


def test_marked_in_the_grid(tmp_path):
    QApplication.instance() or QApplication([])
    from media_manager.app import build_window
    from photo_manager.ui.grid import paint_flags
    from tests.shell.test_window import _music_folders, _wait

    _music_folders(tmp_path)
    pics, pl = tmp_path / "Camera Roll", tmp_path / "Project Life"
    pics.mkdir()
    pl.mkdir()
    for name in ("IMG_1.jpg", "IMG_2.jpg"):
        Image.new("RGB", (40, 30), "white").save(pics / name)
    Image.new("RGB", (40, 30), "white").save(pl / "IMG_1 - 3x4 Border.jpg")
    win = build_window()
    win.media.print_folder = str(pl)
    win.show()
    copies = win.album_copies
    copies.look()
    assert _wait(lambda: copies.names == {"img_1"}, 5)
    assert copies.has(str(pics / "IMG_1.jpg")) and not copies.has(str(pics / "IMG_2.jpg"))
    assert not copies.has(str(pl / "IMG_1.jpg"))  # the Project Life folder's own photos: not marked
    assert win.photos.grid.delegate.in_album == copies.has
    (pl / "IMG_2 - 4x4 No.jpg").write_bytes(b"x")  # a new copy: seen by itself
    copies.look()
    assert _wait(lambda: copies.has(str(pics / "IMG_2.jpg")), 5)
    image = QImage(100, 100, QImage.Format.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    paint_flags(painter, QRect(0, 0, 100, 100), None, in_album=True)  # drawn with no other marks
    painter.end()
    assert image.pixelColor(100 - 4 - 12, 100 - 4 - 12).blue() > 150  # the blue circle
    win.close()
