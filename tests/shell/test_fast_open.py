"""Bug 53 (0.7.141): stand-in dates (the Library's online-only files dated by name, Card library's cards by their note)
were kept in the meta cache as if read, so a folder could open grouped by them, then regroup when its tags came."""

import time

from PIL import Image
from PySide6.QtWidgets import QApplication


def _wait(cond, secs=10.0):
    end = time.time() + secs
    while time.time() < end:
        QApplication.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    return cond()


def test_a_folder_opens_grouped_by_what_was_read(tmp_path):
    QApplication.instance() or QApplication([])
    from tests.shell.test_window import _music_folders

    _music_folders(tmp_path)
    from media_manager.app import build_window
    from photo_manager.core.metadata import Meta
    from photo_manager.ui.grid import GroupHeader

    pl = tmp_path / "Project Life"
    pl.mkdir()
    for n in range(6):
        ex = Image.Exif()
        ex.get_ifd(0x8769)[0x9003] = f"2026:{n + 1:02d}:10 10:00:00"
        Image.new("RGB", (60, 80)).save(pl / f"p{n}.jpg", exif=ex.tobytes())
    other = tmp_path / "Other"
    other.mkdir()
    win = build_window()
    win.show()
    _wait(lambda: False, 2)
    photos = win.photos
    asked: list[str] = []
    read = photos._read_meta

    def counting(paths, generation=None):  # type: ignore[no-untyped-def]
        asked.extend(paths)
        return read(paths, generation)

    photos._read_meta = counting
    photos.open_folder(str(pl))
    photos.set_group("month")
    heads = lambda: [r.title for r in photos.model.rows if isinstance(r, GroupHeader)]  # noqa: E731
    assert _wait(lambda: "No date taken" not in heads() and len(heads()) == 6)
    assert len(asked) >= 6
    photos.open_folder(str(other))
    asked.clear()
    photos.open_folder(str(pl))
    assert len(heads()) == 6 and "No date taken" not in heads()  # grouped at once
    model = photos.model
    path = str(pl / "p1.jpg")
    model.set_meta({path: Meta(date_source="name")})  # a stand-in: not kept
    st = (pl / "p1.jpg").stat()
    kept = model.meta_cache.get(path, st.st_size, st.st_mtime)
    assert kept is not None and kept.date_source != "name"
    win.close()


def test_open_log_notes_what_happens(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    from tests.shell.test_window import _music_folders

    _music_folders(tmp_path)
    from media_manager import settings
    from media_manager.app import build_window

    monkeypatch.setattr(settings, "cache_dir", lambda: tmp_path / "cache")
    pl = tmp_path / "PL"
    pl.mkdir()
    ex = Image.Exif()
    ex.get_ifd(0x8769)[0x9003] = "2026:03:10 10:00:00"
    Image.new("RGB", (60, 80)).save(pl / "a.jpg", exif=ex.tobytes())
    win = build_window()
    win.show()
    _wait(lambda: False, 2)
    photos = win.photos
    photos.open_folder(str(pl))
    photos.set_group("month")
    log = tmp_path / "cache" / "open.log"
    assert _wait(lambda: log.exists() and "changed 1" in log.read_text(encoding="utf-8"))
    text = log.read_text(encoding="utf-8")
    assert f"=== open {pl}" in text and "a.jpg (not in the cache)" in text
    assert "unread → 2026-03-10 10:00 (EXIF)" in text
    photos.open_folder(str(pl))
    assert "listed 1, known 1" in log.read_text(encoding="utf-8")
    win.close()


def test_edit_panel_not_back_at_start(tmp_path):
    """Bug 55 (0.7.147): the window's layout saved while editing brought the Edit panel back at the next start."""
    QApplication.instance() or QApplication([])
    from tests.shell.test_window import _music_folders

    _music_folders(tmp_path)
    from media_manager.app import build_window

    win = build_window()
    win.show()
    win.edit.dock.show()  # (as if saved while editing)
    win.folders_dock.hide()
    win.close()
    again = build_window()
    again.show()
    _wait(lambda: False, 0.5)
    assert not again.edit.dock.isVisible() and not again.combine.dock.isVisible()
    assert again.media.window_state  # (a layout was saved and read back)
    again.close()


def test_edit_panel_goes_with_the_grid(tmp_path):
    """Bug 55 (0.7.147): the grid shown while Edit still thought it was open left its panel under Folders."""
    QApplication.instance() or QApplication([])
    from tests.shell.test_window import _music_folders

    _music_folders(tmp_path)
    pics = tmp_path / "pics"
    pics.mkdir()
    Image.new("RGB", (300, 400), "white").save(pics / "a.jpg")
    from media_manager.app import build_window

    win = build_window()
    win.show()
    _wait(lambda: False, 0.5)
    win.show_kind("photos")
    win.photos.open_folder(str(pics))
    _wait(lambda: win.photos.model.item(str(pics / "a.jpg")) is not None, 5)
    win.edit.enter(str(pics / "a.jpg"))
    assert win.edit.dock.isVisible() and not win.folders_dock.isVisible()
    win.photos.stack.setCurrentWidget(win.photos.grid)  # (back to the grid some other way than Edit's buttons)
    assert not win.edit.active
    assert not win.edit.dock.isVisible() and win.folders_dock.isVisible()
    win.close()
