import os
import time

from PIL import Image
from PySide6.QtCore import QItemSelectionModel
from PySide6.QtWidgets import QApplication

from media_manager import combine
from media_manager.combine import Combine


def _photo(path, size, colour, exif_date=None, orientation=None):
    im = Image.new("RGB", size, colour)
    exif = Image.Exif()
    if exif_date:
        exif.get_ifd(0x8769)[0x9003] = exif_date  # DateTimeOriginal
    if orientation:
        exif[0x0112] = orientation
    im.save(path, quality=95, exif=exif.tobytes())
    return str(path)


def test_layouts_keep_whole_photos_and_never_enlarge():
    a, b, c = Image.new("RGB", (300, 400), "red"), Image.new("RGB", (400, 300), "blue"), Image.new("RGB", (200, 200))
    side = combine.combine([a, b], Combine("side", 10))
    assert side.size == (225 + 10 + 400, 300)  # the taller one made the same height (smaller, not bigger)
    assert side.getpixel((5, 150)) == (255, 0, 0) and side.getpixel((230, 150)) == (255, 255, 255)
    assert side.getpixel((300, 150)) == (0, 0, 255)
    stacked = combine.combine([a, b], Combine("stacked", 0, (0, 0, 0)))
    assert stacked.size == (300, 400 + 225)
    grid = combine.combine([a, b, c], Combine("grid", 10))
    assert grid.size == (150 + 10 + 267, 200 + 10 + 200)  # all 200 high; the lone third centred underneath
    assert grid.getpixel((5, 300)) == (255, 255, 255) and grid.getpixel((213, 300)) == (0, 0, 0)
    assert combine.combine([a, b], Combine("grid", 10)).size == side.size  # (2 photos: side by side)


def test_save_beside_the_first_upright_with_its_date(tmp_path):
    first = _photo(tmp_path / "IMG_1.jpg", (400, 300), "red", "2026:12:12 10:15:00", orientation=6)  # shown tall
    second = _photo(tmp_path / "IMG_2.jpg", (300, 400), "blue")
    dest = combine.save([first, second], Combine("side", 20))
    assert dest == str(tmp_path / "IMG_1 - combined.jpg") and os.path.exists(first) and os.path.exists(second)
    with Image.open(dest) as out:
        assert out.size == (300 + 20 + 300, 400)  # the first one turned upright
        exif = out.getexif()
        assert exif.get(0x0112) == 1 and exif.get_ifd(0x8769).get(0x9003) == "2026:12:12 10:15:00"
    assert combine.save([first, second], Combine()) == str(tmp_path / "IMG_1 - combined_1.jpg")  # never over one


def test_preview_is_small_and_the_same_shape(tmp_path):
    a = _photo(tmp_path / "a.jpg", (3000, 4000), "red")
    b = _photo(tmp_path / "b.jpg", (4000, 3000), "blue")
    small = combine.preview([a, b], Combine("side", 40), side=400)
    full = combine.combine([Image.open(a), Image.open(b)], Combine("side", 40))
    assert max(small.size) <= 800 and abs(small.width / small.height - full.width / full.height) < 0.02


def _wait(cond, seconds=8.0):
    end = time.time() + seconds
    while time.time() < end:
        QApplication.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return cond()


def test_combine_in_the_window(tmp_path):
    QApplication.instance() or QApplication([])
    from media_manager.app import build_window

    from .test_window import _music_folders

    _music_folders(tmp_path)
    pics = tmp_path / "Pics"
    pics.mkdir()
    a = _photo(pics / "a.jpg", (300, 400), "red", "2026:12:12 10:15:00")
    b = _photo(pics / "b.jpg", (400, 300), "blue")
    c = _photo(pics / "c.jpg", (300, 300), "green")
    win = build_window()
    win.show()
    _wait(lambda: False, 0.5)  # (the window opens its own folder first)
    photos = win.photos
    win.show_kind("photos")
    photos.open_folder(str(pics))
    assert _wait(lambda: photos.model.row_of(c) >= 0 and photos.model.row_of(a) >= 0)
    grid = photos.grid
    action = photos.combine_action
    assert not action.isEnabled()

    def pick(path, flag):
        grid.selectionModel().select(photos.model.index(photos.model.row_of(path)), flag)

    pick(b, QItemSelectionModel.SelectionFlag.ClearAndSelect)  # b first, then a: that order (not the grid's)
    pick(a, QItemSelectionModel.SelectionFlag.Select)
    QApplication.processEvents()
    assert action.isEnabled() and win.combine.selected() == [b, a]
    assert any(item[0] == "Combine…" and item[3] for item in photos.extra_menu_items([b, a]))

    action.trigger()
    combine_mode = win.combine
    assert combine_mode.active and photos.stack.currentWidget() is combine_mode.view
    assert combine_mode.dock.isVisible() and not win.folders_dock.isVisible()
    assert combine_mode.panel.paths() == [b, a]
    assert not combine_mode.panel.layouts.buttons()[2].isEnabled()  # (Grid: for 3 or more)
    assert _wait(lambda: not combine_mode.view.image.isNull())
    assert combine_mode.view.image.width() > combine_mode.view.image.height()  # side by side

    combine_mode.panel.layouts.buttons()[1].click()  # Stacked
    assert _wait(lambda: combine_mode.view.image.height() > combine_mode.view.image.width())
    combine_mode.panel._swap()
    assert combine_mode.panel.paths() == [a, b]

    combine_mode.panel.done.emit(False)  # Cancel: back to the grid, nothing made
    assert not combine_mode.active and photos.stack.currentWidget() is grid and win.folders_dock.isVisible()
    assert sorted(os.listdir(pics)) == ["a.jpg", "b.jpg", "c.jpg"]

    combine_mode.start([a, b])
    assert combine_mode.panel.layouts.checkedButton().text() == "Stacked"  # (the last choice kept)
    combine_mode.panel.layouts.buttons()[0].click()
    combine_mode.panel.done.emit(True)  # Combine: saved, then opened in Edit
    dest = str(pics / "a - combined.jpg")
    assert _wait(lambda: os.path.exists(dest) and win.edit.active)
    assert os.path.normcase(win.edit.view.path) == os.path.normcase(dest)
    assert not combine_mode.dock.isVisible()
    with Image.open(dest) as out:
        assert out.size == (225 + 40 + 400, 300)  # (a, b after the swap)
    win.edit.leave()
    win.close()
