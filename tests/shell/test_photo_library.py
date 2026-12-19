"""Photos' Library (0.7.98, the user's approved mock-up): every photo in a folder and its folders, by year then
month; and dividers in the Folders list."""

import os
import time
from datetime import datetime

from PIL import Image
from PySide6.QtWidgets import QApplication

from photo_manager.core.metadata import Meta
from photo_manager.ui.grid import GroupHeader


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
    from tests.shell.test_window import _music_folders

    _music_folders(tmp_path)
    from media_manager.app import build_window

    return build_window()


def test_year_then_month_headings(tmp_path):
    from photo_manager.ui.grid import Item, PhotoModel, ThumbGrid

    QApplication.instance() or QApplication([])
    model = PhotoModel()
    items = []
    for n, when in enumerate((datetime(2026, 12, 5), datetime(2026, 12, 9), datetime(2026, 11, 2),
                              datetime(2025, 3, 1), None)):
        item = Item(str(tmp_path / f"{n}.jpg"), "photo", 1, 1.0)
        item.meta = Meta(date_taken=when)
        items.append(item)
    model.all_items = items
    model.group_by, model.sort_by, model.reverse = "yearmonth", "date", True
    model.regroup()
    heads = [r for r in model.rows if isinstance(r, GroupHeader)]
    assert [(h.title, h.year, h.parent, h.shown) for h in heads] == [
        ("2026", True, "", ""), ("December 2026", False, "2026", "December"),
        ("November 2026", False, "2026", "November"), ("2025", True, "", ""),
        ("March 2025", False, "2025", "March"), ("No date taken", False, "", "")]
    assert len(heads[0].paths) == 3  # the year counts all its months
    grid = ThumbGrid(model)
    grid.resize(600, 400)
    grid.toggle_group("2026")  # the year folded: its months and photos too
    hidden = [r for n, r in enumerate(model.rows) if grid.isRowHidden(n)]
    assert heads[1] in hidden and heads[2] in hidden and heads[3] not in hidden
    assert sum(1 for r in hidden if not isinstance(r, GroupHeader)) == 3
    assert grid.delegate.sizeHint(None, model.index(0)).height() > grid.delegate.sizeHint(
        None, model.index(1)).height()  # a year's heading a little bigger than a month's
    grid.grab()


def test_library_shows_every_folder_and_skips_online_only(tmp_path, monkeypatch):
    from media_manager import photo_library

    root = tmp_path / "Pictures"
    (root / "2026" / "December").mkdir(parents=True)
    (root / "Old").mkdir()
    for p in (root / "top.jpg", root / "2026" / "December" / "PXL_20261218_1.jpg", root / "Old" / "PXL_20190704.jpg"):
        Image.new("RGB", (10, 10)).save(p)
    cloud = os.path.normcase(str(root / "Old" / "PXL_20190704.jpg"))
    real = photo_library.listing

    def listing(folder, online):  # (as if that one were only in OneDrive)
        found = real(folder, online)
        online.add(cloud)
        return found

    monkeypatch.setattr(photo_library, "listing", listing)
    win = _window(tmp_path)
    win.media.photo_library_folder = str(root)
    win.fill()
    item = win._item("photos", photo_library.KEY)
    assert item is not None and item.text().strip() == "Library"
    photos = win.photos
    win._clicked(item)
    assert _wait(lambda: len(photos.model.all_items) == 3, 15)
    assert photos.model.group_by == "yearmonth" and photos.model.sort_by == "date"
    item_cloud = photos.model.item(str(root / "Old" / "PXL_20190704.jpg"))
    meta = photos._read_meta([item_cloud.path, str(root / "top.jpg")])
    assert meta[item_cloud.path].date_taken == datetime(2019, 7, 4, 12)  # from its name, not read
    photos.model.data(photos.model.index(photos.model.row_of(item_cloud.path)), 0x0101)
    assert item_cloud.thumb_state == "failed"  # no thumbnail: reading it would download it
    fav = tmp_path / "Other"
    fav.mkdir()
    photos.open_folder(str(fav))  # somewhere else: the Library ends
    assert photos.model.skip_reading is None and photos.model.listing is None
    win.close()


def test_dividers_in_the_folders_list(tmp_path):
    from media_manager.shell import DIVIDER

    win = _window(tmp_path)
    keys = [k for k, _l, _t in win.entries()["music"]]
    win.add_divider("music", keys[0])
    order = win.media.folder_order["music"]
    line = next(k for k in order if k.startswith(DIVIDER))
    assert order.index(line) == 1  # under the first
    item = win._item("music", line)
    assert item is not None and not item.flags()  # not selected or opened
    win.move_entry("music", line, keys[0], before=True)  # dragged above it
    assert win.media.folder_order["music"][0] == line
    win._clicked(win._item("music", line))  # nothing happens
    win.list.grab()
    win.remove_divider("music", line)
    assert not any(k.startswith(DIVIDER) for k in win.media.folder_order["music"])
    assert win._item("music", line) is None
    win.close()


def test_old_dates_sort_without_timestamps(tmp_path):
    """Bug 45: Windows can't make a timestamp of a date before 1970 (OSError: [Errno 22] Invalid argument); the
    Library sorted every photo in Pictures by .timestamp() and crashed on an old one. Year 1 fails everywhere."""
    from photo_manager.ui.grid import Item, PhotoModel

    QApplication.instance() or QApplication([])
    model = PhotoModel()
    items = []
    for n, when in enumerate((datetime(2026, 1, 1), datetime(1, 1, 1), datetime(1904, 5, 5), None)):
        item = Item(str(tmp_path / f"{n}.jpg"), "photo", 1, 1.0)
        item.meta = Meta(date_taken=when)
        items.append(item)
    model.all_items = items
    model.group_by, model.sort_by = "yearmonth", "date"
    model.regroup()
    assert [i.name for i in model.items] == ["1.jpg", "2.jpg", "0.jpg", "3.jpg"]


def test_grid_lays_out_in_one_pass():
    """Bug 47: batched layout stopped part way with most rows hidden (folded years of 32,000 photos)."""
    from PySide6.QtWidgets import QListView

    from media_manager.app import build_window

    QApplication.instance() or QApplication([])
    win = build_window()
    assert win.photos.grid.layoutMode() == QListView.LayoutMode.SinglePass


def test_layout_does_not_ask_for_every_thumbnail(tmp_path):
    """Bug 48: the tile size asked for the thumbnail, so laying out 32,000 photos asked for all of them at once."""
    from PySide6.QtCore import QModelIndex  # noqa: F401
    from PySide6.QtWidgets import QStyleOptionViewItem

    from media_manager.app import build_window
    from photo_manager.ui.grid import Item

    QApplication.instance() or QApplication([])
    win = build_window()
    model, grid = win.photos.model, win.photos.grid
    model.all_items = [Item(path=str(tmp_path / f"IMG_{n}.jpg"), kind="photo", size=1, mtime=1.0,
                            meta=Meta(date_taken=datetime(2020, 1 + n % 12, 1))) for n in range(500)]
    win.photos.regroup()
    for row in range(model.rowCount()):
        grid.itemDelegate().sizeHint(QStyleOptionViewItem(), model.index(row))
    assert all(i.thumb_state == "none" for i in model.all_items)
