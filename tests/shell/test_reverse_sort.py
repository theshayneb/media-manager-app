"""Photos' ↑↓ next to Sort (the user's request, approved mock-up): the sort reversed, groups too."""

import time
from datetime import datetime

from PIL import Image
from PySide6.QtWidgets import QApplication

from photo_manager.core.metadata import Meta
from photo_manager.ui.grid import GroupHeader, Item, PhotoModel


def _wait(cond, seconds=5.0):
    end = time.time() + seconds
    while time.time() < end:
        QApplication.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return cond()


def _model(items: list[tuple[str, datetime | None]]) -> PhotoModel:
    QApplication.instance() or QApplication([])
    model = PhotoModel()
    model.all_items = [Item(f"/p/{name}", "photo", n * 10, n, Meta(date_taken=dt))
                       for n, (name, dt) in enumerate(items)]
    return model


def _names(model: PhotoModel) -> list[str]:
    return [r.name if isinstance(r, Item) else f"[{r.title.split('  ')[0]}]" for r in model.rows]


def test_reversed_sort_is_newest_first_and_undated_stay_last():
    model = _model([("a.jpg", datetime(2026, 1, 5)), ("b.jpg", datetime(2026, 3, 1)), ("c.jpg", None),
                    ("d.jpg", datetime(2026, 2, 1))])
    model.sort_by = "date"
    model.regroup()
    assert _names(model) == ["a.jpg", "d.jpg", "b.jpg", "c.jpg"]
    model.reverse = True
    model.regroup()
    assert _names(model) == ["b.jpg", "d.jpg", "a.jpg", "c.jpg"]  # newest first, no date still last
    model.sort_by = "name"
    model.regroup()
    assert _names(model) == ["d.jpg", "c.jpg", "b.jpg", "a.jpg"]  # Z → A
    model.sort_by = "size"
    model.regroup()
    assert _names(model) == ["d.jpg", "c.jpg", "b.jpg", "a.jpg"]  # biggest first


def test_reversed_groups_put_the_newest_week_on_top():
    model = _model([("a.jpg", datetime(2026, 1, 5, 9)), ("b.jpg", datetime(2026, 1, 6, 9)),
                    ("c.jpg", datetime(2026, 1, 20, 9)), ("d.jpg", None)])
    model.sort_by, model.group_by = "date", "week"
    model.regroup()
    assert _names(model) == ["[Week 1]", "a.jpg", "b.jpg", "[Week 3]", "c.jpg", "[No date taken]", "d.jpg"]
    model.reverse = True
    model.regroup()
    assert _names(model) == ["[Week 3]", "c.jpg", "[Week 1]", "b.jpg", "a.jpg", "[No date taken]", "d.jpg"]
    assert model.items == [r for r in model.rows if isinstance(r, Item)]  # (←/→ go in the order shown)


def test_the_button_by_sort_reverses_and_is_remembered(tmp_path):
    QApplication.instance() or QApplication([])
    from music_manager.core.settings import Settings as MusicSettings

    m = MusicSettings.load()
    for name in ("Review", "Library"):
        (tmp_path / name).mkdir()
    m.review_folder, m.library_folder = str(tmp_path / "Review"), str(tmp_path / "Library")
    m.save()
    from media_manager.app import build_window
    from media_manager.photo_views import KEY

    folder = tmp_path / "Pics"
    folder.mkdir()
    for name in ("a.jpg", "b.jpg", "c.jpg"):
        Image.new("RGB", (10, 10)).save(folder / name)
    win = build_window()
    win.show()
    win.media.print_folder = str(folder)  # (a label view looks there)
    photos = win.photos
    win.photo_views.look = lambda: None
    photos._load_meta = lambda paths: None
    button = photos.reverse_button
    win.media.sort_reverse = False  # (the settings are kept between test runs)
    win.media.photo_views[:] = [v for v in win.media.photo_views if v.get("id") != "rv"]
    win.reverse_sort.show(False)
    # next to the Sort box, in the top bar
    bar_widgets = [photos.sort_combo, button]
    assert all(w.isVisibleTo(win) for w in bar_widgets)
    assert abs(button.geometry().left() - photos.sort_combo.geometry().right()) < 40
    assert not button.isChecked() and not win.media.sort_reverse

    win.show_kind("photos")
    _wait(lambda: False, 0.5)  # (the window opens its own folder first)
    photos.open_folder(str(folder))
    assert _wait(lambda: len(photos.model.all_items) == 3)
    shown = lambda: [r.name for r in photos.model.rows if isinstance(r, Item)]  # noqa: E731
    assert shown() == ["a.jpg", "b.jpg", "c.jpg"]
    button.click()
    assert button.isChecked() and win.media.sort_reverse and shown() == ["c.jpg", "b.jpg", "a.jpg"]

    # A label view keeps its own (off), and the folders' comes back after it.
    for i in photos.model.all_items:
        i.meta = Meta(label="Red")
    view = {"id": "rv", "name": "Reds", "folder": str(folder), "label": "Red", "group": "none", "sort": "name",
            "reverse": False}
    win.media.photo_views.append(view)
    win.fill()
    win._clicked(win._item("photos", KEY + "rv"))
    QApplication.processEvents()
    assert not button.isChecked() and not photos.model.reverse
    button.click()
    assert view["reverse"] is True and win.media.sort_reverse is True  # (the view's own changed)
    button.click()
    assert view["reverse"] is False and win.media.sort_reverse is True
    win.photo_views.leave()
    assert button.isChecked() and photos.model.reverse
    assert not any(isinstance(r, GroupHeader) for r in photos.model.rows)
    win.media.sort_reverse = False
    win.media.photo_views.remove(view)
    win.media.save()
    win.close()
