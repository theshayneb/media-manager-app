"""0.7.117 (the user's request): Photos' Filter results saved as their own entry in the Folders list."""
from PySide6.QtWidgets import QApplication, QInputDialog


def test_filters_round_trip_and_names():
    from media_manager import photo_views as pv

    f = pv.filters_from({"labels": ["Red"], "types": ["JPG"], "no_keywords": True, "unknown": 1})
    assert f["labels"] == {"Red"} and f["types"] == {"JPG"} and f["no_keywords"] and not f["printed"]
    assert pv.filters_from(pv.filters_to(f)) == f
    assert pv.has_filter(f) and not pv.has_filter(pv.filters_from(None))
    assert pv.describe(f, "beach") == "beach, Red, JPG, no keywords"
    assert pv.describe(pv.filters_from(None)) == "Filter"
    assert pv.is_filter({"kind": "filter"}) and not pv.is_filter({"label": "Red"}) and not pv.is_filter(None)


def test_save_open_and_leave_a_filter(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    from media_manager import photo_views as pv
    from tests.shell.test_uniform import _labels, _window

    win = _window(tmp_path)
    photos = win.photos
    folder = tmp_path / "pics"
    folder.mkdir()
    photos.open_folder(str(folder))
    win.show_kind("photos")
    # nothing chosen: nothing to save
    infos = []
    monkeypatch.setattr("PySide6.QtWidgets.QMessageBox.information", lambda *a, **_k: infos.append(a))
    win.photo_views.save_filter()
    assert infos and not any(pv.is_filter(v) for v in win.media.photo_views)
    # the Filter menu offers it
    photos.filter_menu.aboutToShow.emit()
    assert "Save as a folder…" in [a.text() for a in photos.filter_menu.actions()]
    photos.filters["labels"] = {"Red"}
    photos.search_box.setText("beach")
    monkeypatch.setattr(QInputDialog, "getText", lambda *_a, text="", **_k: (text, True))
    win.photo_views.save_filter()
    view = next(v for v in win.media.photo_views if pv.is_filter(v))
    assert view["name"] == "beach, Red" and view["folder"] == str(folder) and view["search"] == "beach"
    assert view["filters"]["labels"] == ["Red"] and "beach, Red" in _labels(win)
    # it's shown at once, with its filter and words; the folder itself shows everything again
    assert win.photo_views.active is view
    assert photos.filters["labels"] == {"Red"} and photos.search_box.text() == "beach"
    assert win.photo_views._main["filters"]["labels"] == set()
    # change it from what's shown now
    photos.filters["no_keywords"] = True
    win.photo_views.update_filter(pv.KEY + view["id"])
    assert view["filters"]["no_keywords"] is True
    # back to the folder: its own (empty) Filter, no search words
    win.photo_views.leave()
    assert win.photo_views.active is None and photos.filters["labels"] == set()
    assert photos.search_box.text() == ""
    # counted? no (a filter isn't a label); renamed and removed like any view
    win._show_counts()
    monkeypatch.setattr(QInputDialog, "getText", lambda *_a, **_k: ("Beach days", True))
    win.photo_views.change(pv.KEY + view["id"])
    assert "Beach days" in _labels(win)
    win.photo_views.show(view)
    assert win.photo_views.active is view and photos.search_box.text() == "beach"
    win.photo_views.remove(pv.KEY + view["id"])
    assert win.photo_views.active is None and "Beach days" not in _labels(win)
    win.close()
