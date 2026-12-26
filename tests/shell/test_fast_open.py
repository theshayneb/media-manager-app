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
