import time

from PIL import Image
from PySide6.QtWidgets import QApplication

from photo_manager.core.metadata import Meta


def _wait(cond, seconds=5.0):
    end = time.time() + seconds
    while time.time() < end:
        QApplication.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return cond()


def test_label_view_is_its_own_folder(tmp_path):
    """A label saved as a Folders-list entry: only its photos, its own grouping and sort; the folder's own
    Filter, grouping and sort come back when you leave (the user's approved mock-up)."""
    QApplication.instance() or QApplication([])
    from music_manager.core.settings import Settings as MusicSettings

    m = MusicSettings.load()
    for name in ("Review", "Library"):
        (tmp_path / name).mkdir()
    m.review_folder, m.library_folder = str(tmp_path / "Review"), str(tmp_path / "Library")
    m.save()
    from media_manager.app import build_window
    from media_manager.photo_views import KEY

    pl = tmp_path / "Project Life"
    pl.mkdir()
    for name in ("a.jpg", "b.jpg", "c.jpg"):
        Image.new("RGB", (10, 10)).save(pl / name)
    win = build_window()
    win.show()
    photos = win.photos
    _wait(lambda: False, 0.5)
    photos.open_folder(str(pl))
    assert _wait(lambda: len(photos.model.all_items) == 3)
    for item in photos.model.all_items:  # (as if read by ExifTool)
        item.meta = Meta(label="Red" if item.name != "c.jpg" else "Blue")
    photos.set_group("none")
    photos.filters["labels"] = {"Blue"}  # the folder's own Filter
    photos.apply_filter()
    main_sort = photos.settings.sort_by

    view = {"id": "v1", "name": "Mini album", "folder": str(pl), "label": "Red", "group": "type", "sort": "name"}
    win.media.photo_views.append(view)
    photos.settings.favorites.append(str(pl))
    win.fill()
    item = win._item("photos", KEY + "v1")
    assert item is not None and item.text().strip() == "Mini album"
    win._clicked(item)
    QApplication.processEvents()
    for i in photos.model.all_items:
        i.meta = Meta(label="Red" if i.name != "c.jpg" else "Blue")
    photos.apply_filter()
    assert sorted(i.name for i in photos.model.items) == ["a.jpg", "b.jpg"]
    assert photos.model.group_by == "type" and not photos.filters["labels"]
    photos.set_group("week")  # the view's own
    assert view["group"] == "week"
    assert photos.settings.folder_groups.get(__import__("os").path.normcase(str(pl))) == "none"
    photos.sort_combo.setCurrentIndex(photos.sort_combo.findData("date") if photos.sort_combo.findData("date") >= 0
                                      else 1)
    assert view["sort"] == photos.sort_combo.currentData() and photos.settings.sort_by == main_sort

    fav = next(k for k, _l, _t in win.entries()["photos"] if k.startswith("fav:"))
    win._clicked(win._item("photos", fav))  # the folder itself: its own Filter, grouping and sort again
    QApplication.processEvents()
    assert photos.filters["labels"] == {"Blue"} and photos.model.group_by == "none"
    assert photos.model.sort_by == main_sort
    win.close()


def test_no_icons_on_movie_entries():
    QApplication.instance() or QApplication([])
    import inspect

    from media_manager import shell

    assert "🎞" not in inspect.getsource(shell.MediaWindow.entries)


def test_december_daily_shows_every_day(tmp_path):
    """A view named December Daily: grouped by day, every day of December shown (the empty ones "nothing yet"),
    and the strip of days above the grid (the user's approved mock-up)."""
    from datetime import datetime

    QApplication.instance() or QApplication([])
    from music_manager.core.settings import Settings as MusicSettings

    m = MusicSettings.load()
    for name in ("Review", "Library"):
        (tmp_path / name).mkdir()
    m.review_folder, m.library_folder = str(tmp_path / "Review"), str(tmp_path / "Library")
    m.save()
    from media_manager.app import build_window
    from media_manager.photo_views import KEY
    from photo_manager.ui.grid import GroupHeader

    pl = tmp_path / "Print"
    pl.mkdir()
    for name in ("a.jpg", "b.jpg", "c.jpg", "d.jpg"):
        Image.new("RGB", (10, 10)).save(pl / name)
    win = build_window()
    win.show()
    win.resize(1200, 800)
    photos = win.photos
    _wait(lambda: False, 0.5)
    days = {"a.jpg": 6, "b.jpg": 6, "c.jpg": 8, "d.jpg": 9}

    def read():
        for i in photos.model.all_items:
            i.meta = Meta(label="Blue" if i.name == "d.jpg" else "Red",
                          date_taken=datetime(2026, 12, days[i.name], 12))

    photos.open_folder(str(pl))
    assert _wait(lambda: len(photos.model.all_items) == 4)
    view = {"id": "dd", "name": "December Daily", "folder": str(pl), "label": "Red", "group": "none", "sort": "date"}
    win.media.photo_views.append(view)
    win.fill()
    win._clicked(win._item("photos", KEY + "dd"))
    QApplication.processEvents()
    read()
    photos.apply_filter()
    headers = [r for r in photos.model.rows if isinstance(r, GroupHeader)]
    assert photos.model.group_by == "day" and len(headers) == 31
    assert headers[0].title == "Tuesday, December 1, 2026" and headers[0].empty
    assert [h.title for h in headers if not h.empty] == ["Sunday, December 6, 2026", "Tuesday, December 8, 2026"]
    strip = next(w for w in photos.grid.children() if type(w).__name__ == "DayStrip")
    assert strip.isVisible() and sum(ok for _d, ok in strip.days) == 2 and len(strip.days) == 31
    assert photos.grid.viewportMargins().top() > 0
    pic = strip.grab()  # draws without trouble
    assert not pic.isNull()
    strip.jump(31)
    QApplication.processEvents()
    assert photos.grid.verticalScrollBar().value() > 0

    # Another view: no empty days, no strip.
    win.media.photo_views.append({"id": "mini", "name": "Mini album", "folder": str(pl), "label": "Red",
                                  "group": "day", "sort": "date"})
    win.fill()
    win._clicked(win._item("photos", KEY + "mini"))
    QApplication.processEvents()
    read()
    photos.apply_filter()
    assert len([r for r in photos.model.rows if isinstance(r, GroupHeader)]) == 2
    assert not strip.isVisible() and photos.grid.viewportMargins().top() == 0
    win.close()
