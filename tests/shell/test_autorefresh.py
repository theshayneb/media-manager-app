import time
from types import SimpleNamespace

from PIL import Image
from PySide6.QtWidgets import QApplication


def _wait(cond, seconds=8.0):
    end = time.time() + seconds
    while time.time() < end:
        QApplication.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return cond()


def test_reload_keeps_what_is_known(tmp_path):
    QApplication.instance() or QApplication([])
    from photo_manager.core.metadata import Meta
    from photo_manager.ui.grid import PhotoModel

    for name in ("a.jpg", "b.jpg"):
        Image.new("RGB", (10, 10)).save(tmp_path / name)
    model = PhotoModel(tmp_path / "thumbs")
    model.load_folder(str(tmp_path))
    for item in model.all_items:
        item.meta = Meta(date_taken=__import__("datetime").datetime(2026, 11, 26, 14, 35))
    Image.new("RGB", (64, 48), "red").save(tmp_path / "b.jpg")  # changed (other size and time): read again
    later = (tmp_path / "b.jpg").stat().st_mtime + 5
    __import__("os").utime(tmp_path / "b.jpg", (later, later))
    model.load_folder(str(tmp_path))  # F5
    metas = {i.name: i.meta for i in model.all_items}
    assert metas["a.jpg"] is not None and metas["b.jpg"] is None


def test_no_missing_marks_in_the_print_folder(tmp_path):
    from photo_manager.core.metadata import Meta
    from photo_manager.ui import grid

    item = SimpleNamespace(name="IMG_1 - 3x4 Border.jpg", kind="image", meta=Meta(),
                           path=str(tmp_path / "Project Life" / "IMG_1 - 3x4 Border.jpg"))
    assert grid.missing_data(item, None)
    old = grid.MISSING_SKIP
    try:
        grid.MISSING_SKIP = lambda: [str(tmp_path / "Project Life")]
        assert grid.missing_data(item, None) == []
    finally:
        grid.MISSING_SKIP = old


def test_music_shows_new_songs_by_itself(tmp_path):
    QApplication.instance() or QApplication([])
    import shutil
    import subprocess

    import pytest

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("needs ffmpeg")
    from media_manager.app import build_window
    from music_manager.core.settings import Settings as MusicSettings

    for name in ("Review", "Library"):
        (tmp_path / name).mkdir()
    m = MusicSettings.load()
    m.review_folder, m.library_folder = str(tmp_path / "Review"), str(tmp_path / "Library")
    m.save()

    def song(name):
        subprocess.run([ffmpeg, "-y", "-v", "error", "-f", "lavfi", "-i", "sine=duration=1", "-c:a", "libmp3lame",
                        str(tmp_path / "Library" / name)], check=True)

    song("One.mp3")
    win = build_window()
    win.show_kind("music")
    win._clicked(win._item("music", "library"))
    assert _wait(lambda: len(win.music.model.tracks) == 1)
    song("Two.mp3")
    win.autorefresh.check()  # (what the watcher or the 30 s look does)
    assert _wait(lambda: len(win.music.model.tracks) == 2, 15)
    win.close()
