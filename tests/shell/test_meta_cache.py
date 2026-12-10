"""Switching folders: photos keep their Date Taken (and the rest) from last time, so they're grouped straight away
instead of all sitting in "No date taken" until ExifTool has read them again."""

import os
from datetime import datetime

from PIL import Image
from PySide6.QtWidgets import QApplication

from photo_manager.core.meta_cache import MetaCache
from photo_manager.core.metadata import Meta
from photo_manager.ui.grid import GroupHeader, PhotoModel


def test_round_trip_and_changed_files(tmp_path):
    cache = MetaCache(tmp_path / "m.json")
    meta = Meta(date_taken=datetime(2026, 11, 20, 10, 30), date_source="EXIF", keywords=["Shayne"], label="Red",
                rating=5, gps=(45.5, -122.6), city="Portland")
    cache.put(str(tmp_path / "a.heic"), 100, 1.5, meta)
    cache.save()
    again = MetaCache(tmp_path / "m.json")
    assert again.get(str(tmp_path / "a.heic"), 100, 1.5) == meta
    assert again.get(str(tmp_path / "a.heic"), 101, 1.5) is None  # changed since: read it again
    assert again.get(str(tmp_path / "a.heic"), 100, 2.5) is None
    (tmp_path / "bad.json").write_text("{not json")
    assert MetaCache(tmp_path / "bad.json").entries == {}


def test_a_folder_opens_already_grouped(tmp_path):
    QApplication.instance() or QApplication([])
    a, b = tmp_path / "A", tmp_path / "B"
    a.mkdir(), b.mkdir()
    for n in range(3):
        Image.new("RGB", (20, 20), "red").save(a / f"p{n}.jpg")
    Image.new("RGB", (20, 20), "red").save(b / "q.jpg")
    model = PhotoModel(tmp_path / "cache" / "thumbs")
    model.group_by = "week"
    model.load_folder(str(a))
    taken = Meta(date_taken=datetime(2026, 11, 20, 10, 30), date_source="EXIF")
    assert model.set_meta({i.path: taken for i in model.items}) is True
    assert model.set_meta({i.path: taken for i in model.items}) is False  # nothing new: no regroup needed
    model.regroup()
    model.load_folder(str(b))
    model.load_folder(str(a))  # back again: no waiting for ExifTool
    assert all(i.meta == taken for i in model.items)
    titles = [r.title for r in model.rows if isinstance(r, GroupHeader)]
    assert titles and "No date taken" not in titles
    model.shutdown()  # saved
    fresh = PhotoModel(tmp_path / "cache" / "thumbs")  # the next run
    fresh.load_folder(str(a))
    assert all(i.meta == taken for i in fresh.items)
    os.utime(a / "p0.jpg", (1, 1))  # changed outside: not taken from the cache
    fresh.load_folder(str(a))
    assert fresh.item(str(a / "p0.jpg")).meta is None
