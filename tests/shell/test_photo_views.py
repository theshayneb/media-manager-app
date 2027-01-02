import time

from PIL import Image
from PySide6.QtWidgets import QApplication

from media_manager.layouts_panel import BADGE, HEADING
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
    assert _wait(lambda: len(photos.model.all_items) == 3, 15)
    for item in photos.model.all_items:  # (as if read by ExifTool)
        item.meta = Meta(label="Red" if item.name != "c.jpg" else "Blue")
    photos.set_group("none")
    photos.filters["labels"] = {"Blue"}  # the folder's own Filter
    photos.apply_filter()
    main_sort = photos.settings.sort_by

    win.media.print_folder = str(pl)  # (views look in Camera Roll and the print folder)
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
    days = {"12-06-2026 - 3x4 Border.jpg": 6, "12-06-2026 - 3x4 No.jpg": 6, "12-06-2026 - 6x4 No.jpg": 6,
            "2026-12-08 - 6x4 Border.jpg": 8, "d.jpg": 9}
    for name in days:
        Image.new("RGB", (10, 10)).save(pl / name)
    win = build_window()
    win.show()
    win.resize(1200, 800)
    win.media.print_folder = str(pl)  # (the plan is kept there)
    photos = win.photos
    # (no background look, and no reading of the files' metadata: both put the files' real, empty labels over this
    # test's own, and a view opened after that came out empty)
    win.photo_views.look = lambda: None
    photos._load_meta = lambda paths: None
    _wait(lambda: False, 0.5)

    def read():
        for i in photos.model.all_items:
            i.meta = Meta(label="Blue" if i.name == "d.jpg" else "Red",
                          date_taken=datetime(2026, 12, days[i.name], 12))

    photos.open_folder(str(pl))
    assert _wait(lambda: len(photos.model.all_items) == 5)
    view = {"id": "dd", "name": "December Daily", "folder": str(pl), "label": "Red", "group": "none", "sort": "date"}
    win.media.photo_views.append(view)
    win.fill()
    read()  # (what ExifTool read: the view lists the photos with its label)
    win._clicked(win._item("photos", KEY + "dd"))
    QApplication.processEvents()
    read()
    photos.apply_filter()
    headers = [r for r in photos.model.rows if isinstance(r, GroupHeader)]
    assert photos.model.group_by == "day" and len(headers) == 31
    assert headers[0].title == "Tuesday, December 1, 2026" and headers[0].empty
    assert [h.title for h in headers if not h.empty] == ["Sunday, December 6, 2026", "Tuesday, December 8, 2026"]
    strip = next(w for w in photos.grid.children() if type(w).__name__ == "DayStrip")
    assert strip.isVisible() and len(strip.days) == 31 and strip.page == "6x4"
    # 0.7.151 (the user's screenshot): the scrollbar covered day 31's box: the strip leaves its room free
    room = strip.scrollbar_room()
    assert room > 0 and strip.width() == photos.grid.contentsRect().width() - room
    _rows, places = strip._layout(strip.width())
    x, _row, w = places[-1]
    assert x + w <= strip.width()
    assert photos.grid.viewportMargins().top() > 0

    # No pages chosen: a page = one 6x4 pocket. December 6: its 6x4 in one, the 3x4s in none → started (1 of 2).
    fills = {d.day: f for d, f in strip.days}
    assert (fills[6].filled, fills[6].total, fills[6].state, len(fills[6].extra)) == (1, 2, "started", 2)
    assert fills[1].state == "empty" and fills[8].state == "started"
    six = next(h for h in headers if h.title.endswith("December 6, 2026"))
    assert six.note == "1 of 2 pockets" and six.started

    # The Layouts tab shows the day's spread; December 5's right page (2 × 3x4) is December 6's left page.
    layouts_tab = win.layouts
    strip.jump(5)
    layouts_tab.refresh()
    assert "Dec 5" in layouts_tab.heading.text() and "pocket" in layouts_tab.heading.text()
    assert layouts_tab.page_box.currentData() == "6x4" and layouts_tab.page_what.text() == "December Daily"
    layouts_tab.set_page("8x8")  # the view's own page size (also in its Change… box); Project Life's untouched
    assert strip.view["page"] == "8x8" and strip.page == "8x8" and win.media.pl_page == "6x8"
    assert layouts_tab.page_box.currentData() == "8x8"
    layouts_tab.set_page("6x4")
    assert strip.page == "6x4"
    assert layouts_tab.list.item(0).data(HEADING) == "Pages for a 6 × 4 album"  # (open: no right page yet)
    assert [layouts_tab.list.item(n).data(0x0100) for n in range(1, layouts_tab.list.count())] == [
        "2 × 3x4", "1 × 6x4", "6 × 2x2", "4x4 + 2 × 2x2"]
    layouts_tab.choose("right", "2 × 3x4")
    assert (pl / "Layout plan.json").exists()
    strip.jump(6)
    layouts_tab.refresh()
    assert "Left: <b>2 × 3x4</b> 🔒" in layouts_tab.left_text.text() and "back" not in layouts_tab.left_text.text()
    assert len(layouts_tab.left_pic.paths) == 2 and all(layouts_tab.left_pic.paths)  # both 3x4s drawn in their pockets
    fills = {d.day: f for d, f in strip.days}
    assert (fills[6].filled, fills[6].total, fills[6].state) == (3, 3, "full")  # 2 3x4 left, the 6x4 right
    assert "Planned: 2 3x4 · 1 6x4" in layouts_tab.spread_verdict.text()
    six = next(r for r in photos.model.rows if isinstance(r, GroupHeader) and r.title.endswith("December 6, 2026"))
    assert six.note == "3 of 3 pockets" and not six.started
    layouts_tab.choose("right", "4x4 + 2 × 2x2")  # December 6's right page: now 3 pockets empty
    fills = {d.day: f for d, f in strip.days}
    assert fills[6].missing() == "2 2x2 · 1 4x4" and fills[6].state == "started"
    assert "Missing: 2 2x2 · 1 4x4" in layouts_tab.spread_verdict.text()

    # Photo Templates (one Layouts tab since 0.7.84): the day page's size open, the others folded; a size with an
    # empty pocket says so; clicking an empty pocket opens its size.
    from media_manager import layouts as lay

    QApplication.processEvents()
    read()  # (Photos may have read the files' own tags meanwhile)
    photos.apply_filter()
    win.templates.set_templates({"2x2": [lay.Template("2x2 - Joy", "x.psd", "2x2", [])],
                                 "3x4": [lay.Template("3x4 - Merry", "y.psd", "3x4", [])]})
    layouts_tab.refresh()
    cards = win.templates
    heads = {cards.list.item(n).data(HEADING): cards.list.item(n).data(BADGE) for n in range(cards.list.count())
             if cards.list.item(n).data(HEADING)}
    assert heads == {"2x2": ("2 empty pockets", "#d8a050"), "3x4": None}
    assert cards.list.count() == 2  # both folded (no 6x4 templates)
    win.layouts_tab.open_size("2x2")
    texts = [cards.list.item(n).text() for n in range(cards.list.count())]
    assert any(t.startswith("2x2 - Joy") for t in texts) and not any(t.startswith("3x4 - Merry") for t in texts)
    strip.jump(7)
    layouts_tab.refresh()
    assert cards.opened == {"2x2"} and cards.list.count() == 3  # left as it was (0.7.96)

    pic = strip.grab()  # draws without trouble (full, started and empty days)
    assert not pic.isNull()
    # Marked done by hand (physical cards the app can't see): right-click on its box.
    strip.refresh()
    nine, before = strip.days[8][0], strip.state_of(*strip.days[8])
    assert before != "full" and not strip.marked(nine)
    strip.mark(nine, True)
    assert view["done_days"] == ["2026-12-09"] and strip.state_of(*strip.days[8]) == "full"
    head = next(r for r in photos.model.rows if isinstance(r, GroupHeader) and "December 9," in r.title)
    assert head.note == "marked done" and not head.started
    assert head.title in photos.model.collapsed and head.collapsed  # folded away (the user's request)
    assert not strip.grab().isNull()
    strip.mark(nine, False)
    assert head.title not in photos.model.collapsed
    assert view["done_days"] == [] and strip.state_of(*strip.days[8]) == before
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


def test_label_index_finds_labels_in_every_folder(tmp_path):
    """label_index: photos Photos has read cost nothing; others are read once (their label only) and kept."""
    import os

    from media_manager.label_index import LabelIndex, common_folder, roots_of

    cam, pl = tmp_path / "Pictures" / "Camera Roll", tmp_path / "Project Life"
    for folder in (cam / "2026", pl):
        folder.mkdir(parents=True)
    for p in (cam / "2026" / "a.jpg", cam / "b.jpg", pl / "c.jpg", pl / "d.png"):
        Image.new("RGB", (4, 4)).save(p)
    assert sorted(roots_of([str(tmp_path / "Pictures"), str(cam), str(pl), str(tmp_path / "gone")])) == \
        [str(tmp_path / "Pictures"), str(pl)]
    assert common_folder([str(pl), str(tmp_path / "Pictures")]) == str(tmp_path)

    class Et:
        asked: list = []

        def read(self, paths, tags):
            self.asked.extend(os.path.basename(p) for p in paths)
            return [{"SourceFile": p, "XMP:Label": "Red" if p.endswith(("a.jpg", "c.jpg")) else ""} for p in paths]

    def known(path, size, mtime):  # Photos read d.png already
        return "Red" if path.endswith("d.png") else None

    index = LabelIndex(tmp_path / "labels.json")
    assert index.refresh([str(tmp_path / "Pictures"), str(pl)], known, Et())
    assert sorted(Et.asked) == ["a.jpg", "b.jpg", "c.jpg"]
    assert sorted(os.path.basename(p) for p, _k, _st in index.found("Red")) == ["a.jpg", "c.jpg", "d.png"]
    Et.asked.clear()
    again = LabelIndex(tmp_path / "labels.json")  # kept: nothing read again
    assert not again.refresh([str(tmp_path / "Pictures"), str(pl)], known, Et()) and Et.asked == []
    assert again.count("Red") == 3
    os.remove(pl / "c.jpg")
    assert again.refresh([str(tmp_path / "Pictures"), str(pl)], known, Et()) and again.count("Red") == 2


def test_a_label_view_shows_its_photos_from_every_folder(tmp_path):
    """The user's request: a view's label photos from Camera Roll and Project Life together (since 0.7.68 only
    those two: all of Pictures took too long)."""
    import os

    QApplication.instance() or QApplication([])
    from music_manager.core.settings import Settings as MusicSettings

    m = MusicSettings.load()
    for name in ("Review", "Library"):
        (tmp_path / name).mkdir()
    m.review_folder, m.library_folder = str(tmp_path / "Review"), str(tmp_path / "Library")
    m.save()
    from media_manager.app import build_window
    from media_manager.photo_views import KEY

    pl, month = tmp_path / "Project Life", tmp_path / "Camera Roll"
    for folder in (pl, month):
        folder.mkdir()
    for p in (pl / "a.jpg", pl / "b.jpg", month / "c.jpg", month / "d.jpg"):
        Image.new("RGB", (10, 10)).save(p)
    win = build_window()
    win.show()
    photos = win.photos
    _wait(lambda: False, 0.5)
    for p in (pl / "a.jpg", month / "c.jpg"):  # (what the index found)
        st = p.stat()
        win.photo_views.index.note(str(p), st.st_size, st.st_mtime, "Red")
    win.media.print_folder = str(pl)
    photos.settings.favorites = [str(month)]
    (tmp_path / "Other").mkdir()
    view = {"id": "m", "name": "Mini album", "folder": str(tmp_path / "Other"), "label": "Red", "group": "folder",
            "sort": "name"}
    win.media.photo_views.append(view)
    win.fill()
    assert sorted(win.photo_views.roots()) == sorted([str(pl), str(month)])  # (not the view's own folder)
    win._clicked(win._item("photos", KEY + "m"))
    assert _wait(lambda: len(photos.model.all_items) == 2)
    assert sorted(os.path.basename(i.path) for i in photos.model.all_items) == ["a.jpg", "c.jpg"]
    for i in photos.model.all_items:  # (as ExifTool reads them)
        i.meta = Meta(label="Red")
    photos.apply_filter()
    assert sorted(i.name for i in photos.model.items) == ["a.jpg", "c.jpg"]
    subs = sorted(os.path.basename(i.extra.get("subfolder") or "") for i in photos.model.items)
    assert subs == ["Camera Roll", "Project Life"]  # (from what every folder has in common)
    photos.sync_folder()  # (autorefresh: still the view's photos)
    assert len(photos.model.all_items) == 2
    # Print size saves a copy of a labelled photo (it has the label): the view shows it at once (user's request)
    copy = pl / "a - 3x4 Border.jpg"
    Image.new("RGB", (10, 10)).save(copy)
    win.photo_views.copied(str(copy), "Red")
    # (the test's photos have no label in the files: only the copy noted as Red is sure to be listed)
    assert _wait(lambda: str(copy) in [i.path for i in photos.model.all_items], 15)
    win.photo_views.copied(str(copy), "Blue")  # (another label's view isn't shown: nothing to do but note it)
    assert str(copy) in win.photo_views.index.paths("Blue") and win.photo_views.soon.isActive()
    win._clicked(win._item("photos", KEY + "m"))
    win.photo_views.leave()
    photos.open_folder(str(pl))  # a folder again: all of its photos
    assert _wait(lambda: len(photos.model.all_items) == 3) and photos.model.listing is None  # (a, b and the copy)
    win.photo_views.stop()
    win.close()


def test_labelled_photos_are_not_regular_project_life(tmp_path):
    """The user's rule: a photo with a label is for that label's album (December Daily, a mini album…), not regular
    Project Life: the Layouts tab leaves it out of the Project Life folder's groups, but a label view's own Layouts
    tab uses its photos."""
    QApplication.instance() or QApplication([])
    from music_manager.core.settings import Settings as MusicSettings

    m = MusicSettings.load()
    for name in ("Review", "Library"):
        (tmp_path / name).mkdir()
    m.review_folder, m.library_folder = str(tmp_path / "Review"), str(tmp_path / "Library")
    m.save()
    from media_manager.app import build_window

    pl = tmp_path / "Project Life"
    pl.mkdir()
    for name in ("a - 3x4 No.jpg", "b - 3x4 No.jpg", "c - 6x4 No.jpg"):
        Image.new("RGB", (30, 40)).save(pl / name)
    win = build_window()
    win.show()
    photos = win.photos
    win.media.print_folder = str(pl)
    _wait(lambda: False, 0.3)
    photos.open_folder(str(pl))
    assert _wait(lambda: len(photos.model.all_items) == 3, 15)
    photos.set_group("none")
    for item in photos.model.all_items:
        item.meta = Meta(label="Red" if item.name.startswith("a") else "")
    photos.apply_filter()
    group = win.layouts.selected_group()
    assert group is not None and sorted(__import__("os").path.basename(p) for p in group[1]) == \
        ["b - 3x4 No.jpg", "c - 6x4 No.jpg"]
    # label_of: what Photos knows (its meta cache) or the label index
    a = pl / "a - 3x4 No.jpg"
    st = a.stat()
    photos.model.meta_cache.put(str(a), st.st_size, st.st_mtime, Meta(label="Red"))
    from media_manager.layouts_panel import labelled

    assert photos.label_of(str(a)) == "Red" and labelled(photos, str(a))
    assert photos.label_of(str(pl / "b - 3x4 No.jpg")) == ""
    photos.view_passes, plain = (lambda item: True), photos.hide_labelled  # (inside a label view: its photos count)
    photos.hide_labelled = None
    photos.apply_filter()
    assert len(win.layouts.selected_group()[1]) == 3
    photos.view_passes, photos.hide_labelled = None, plain
    photos.apply_filter()
    # The Project Life folder itself doesn't show labelled photos (the user's choice); other folders do
    assert photos.hide_labelled is not None
    assert sorted(i.name for i in photos.model.items) == ["b - 3x4 No.jpg", "c - 6x4 No.jpg"]
    other = tmp_path / "Camera Roll"
    other.mkdir()
    photos.open_folder(str(other))
    assert photos.hide_labelled is None
    photos.open_folder(str(pl))
    for item in photos.model.all_items:
        item.meta = Meta(label="Red" if item.name.startswith("a") else "")
    photos.apply_filter()
    assert len(photos.model.items) == 2 and len(photos.model.all_items) == 3
    # 0.7.166 (the user's choice): a label view set up with "Hide these photos in Project Life" off: they show
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QCheckBox, QDialog

    view = {"id": "v1", "name": "Red marker", "folder": str(pl), "label": "Red", "group": "none", "sort": "name"}

    def untick() -> None:
        box = next(w for w in QApplication.topLevelWidgets() if isinstance(w, QDialog) and w.isVisible())
        tick = box.findChild(QCheckBox)
        assert tick.text() == "Hide these photos in Project Life" and tick.isChecked()  # (hidden, as before)
        tick.setChecked(False)
        box.accept()

    QTimer.singleShot(100, untick)
    assert win.photo_views.edit(view) and view["hide_in_pl"] is False
    win.media.photo_views.append(view)

    def relabel() -> None:  # (the files have no label: a tag read in the background can undo the test's)
        for item in photos.model.all_items:
            item.meta = Meta(label="Red" if item.name.startswith("a") else "")
        photos.model.meta_cache.put(str(a), st.st_size, st.st_mtime, Meta(label="Red"))
        photos.apply_filter()

    relabel()
    assert len(photos.model.items) == 3 and not labelled(photos, str(a))
    assert len(win.layouts.selected_group()[1]) == 3
    win.media.photo_views.append(dict(view, id="v2", hide_in_pl=True))  # (another Red view that hides: hidden)
    relabel()
    assert len(photos.model.items) == 2 and labelled(photos, str(a))
    win.photo_views.stop()
    win.close()


def test_each_label_view_keeps_its_own_collapsed_groups(tmp_path):
    """Views all open the same folder underneath: each keeps its own collapsed groups (they shared one list), and
    a view's own grouping brings them back (it was set without set_group, so the list for the folder's grouping
    was used)."""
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

    pl, other = tmp_path / "Print", tmp_path / "Other"
    pl.mkdir()
    other.mkdir()
    for n in range(4):
        Image.new("RGB", (10, 10)).save(pl / f"p{n}.jpg")
    Image.new("RGB", (10, 10)).save(other / "o.jpg")
    win = build_window()
    win.show()
    win.media.print_folder = str(pl)
    win.photo_views.look = lambda: None  # (no background read of the files' real, empty labels)
    photos, model = win.photos, win.photos.model
    photos._load_meta = lambda paths: None
    _wait(lambda: False, 0.3)
    photos.open_folder(str(pl))
    assert _wait(lambda: len(model.all_items) == 4)
    for i in model.all_items:
        win.photo_views.index.note(i.path, i.size, i.mtime, "Red")

    def read():
        for i in model.all_items:
            i.meta = Meta(label="Red", date_taken=datetime(2026, 12, 1 + int(i.name[1]), 12))
        photos.regroup()

    def header(day):
        return next(r.title for r in model.rows if isinstance(r, GroupHeader) and f"December {day}," in r.title)

    def heads():
        return {r.title.split(",")[1].strip(): r.collapsed for r in model.rows
                if isinstance(r, GroupHeader) and not r.empty}

    for vid, name in (("dd", "December Daily"), ("mini", "Mini album")):
        win.media.photo_views.append({"id": vid, "name": name, "folder": str(pl), "label": "Red", "group": "day",
                                      "sort": "date"})
    win.fill()
    photos.set_group("week")  # (the folder's own grouping differs from the views')

    def show(vid):
        win._clicked(win._item("photos", KEY + vid))
        QApplication.processEvents()
        read()

    show("dd")
    photos.grid.toggle_group(header(1))
    assert heads()["December 1"] and not heads()["December 2"]
    show("mini")
    assert not any(heads().values())  # (not December Daily's)
    photos.grid.toggle_group(header(3))
    photos.open_folder(str(other))
    _wait(lambda: False, 0.3)
    show("dd")
    assert heads() == {"December 1": True, "December 2": False, "December 3": False, "December 4": False}
    show("mini")
    assert heads() == {"December 1": False, "December 2": False, "December 3": True, "December 4": False}
    assert set(win.media.photo_collapsed) == {KEY + "dd|day", KEY + "mini|day"}
    win.close()


def test_camera_roll_always_shows_its_subfolders(tmp_path):
    """0.7.152 (the user's rule): Camera Roll (and a folder in it) lists its subfolders' photos, whatever the grouping;
    another folder only when grouped by Subfolder."""
    QApplication.instance() or QApplication([])
    from tests.shell.test_window import _music_folders

    _music_folders(tmp_path)
    from media_manager.app import build_window

    roll, other = tmp_path / "Camera Roll", tmp_path / "Other"
    for f in (roll / "2026" / "12", other / "sub"):
        f.mkdir(parents=True)
    for f in (roll / "a.jpg", roll / "2026" / "b.jpg", roll / "2026" / "12" / "c.jpg", other / "d.jpg",
              other / "sub" / "e.jpg"):
        Image.new("RGB", (10, 10)).save(f)
    win = build_window()
    win.show()
    photos = win.photos
    _wait(lambda: False, 0.5)
    photos._load_meta = lambda paths: None
    photos.model.group_by = "week"
    photos.open_folder(str(roll))
    assert _wait(lambda: len(photos.model.all_items) == 3)
    photos.open_folder(str(roll / "2026"))
    assert _wait(lambda: sorted(i.name for i in photos.model.all_items) == ["b.jpg", "c.jpg"])
    photos.open_folder(str(other))
    assert _wait(lambda: [i.name for i in photos.model.all_items] == ["d.jpg"])
    win.close()


def test_under_photos_for_each_folder(tmp_path):
    """0.7.153 (the user's approved mock-up): ⚙ › Show under photos is kept for each folder and view; the name can be
    off; Location and Label are lines too; "Use these in every folder" / "Back to the usual"."""
    QApplication.instance() or QApplication([])
    from tests.shell.test_window import _music_folders

    _music_folders(tmp_path)
    from media_manager.app import build_window
    from media_manager.under_photos import FIELDS

    a, b = tmp_path / "A", tmp_path / "B"
    for f in (a, b):
        f.mkdir()
        Image.new("RGB", (10, 10)).save(f / "p.jpg")
    win = build_window()
    win.show()
    photos, under = win.photos, win.under_photos
    photos._load_meta = lambda paths: None
    delegate = photos.grid.delegate
    photos.settings.thumb_info = ["date"]
    photos.open_folder(str(a))
    assert under.fields() == ["name", "date"] and delegate.show_name and delegate.info_fields == ["date"]
    tall = delegate.text_height()
    under.set_field("name", False)
    under.set_field("location", True)
    under.set_field("label", True)
    assert not delegate.show_name and delegate.info_fields == ["date", "location", "label"]
    assert delegate.text_height() == tall - 20 + 2 * (tall - delegate.thumb_size - 38)
    photos.open_folder(str(b))  # another folder: the usual
    assert delegate.show_name and delegate.info_fields == ["date"]
    photos.open_folder(str(a))  # its own again
    assert not delegate.show_name and delegate.info_fields == ["date", "location", "label"]
    under._fill()
    titles = [x.text() for x in under.menu.actions() if x.isCheckable()]
    assert titles == list(FIELDS.values()) and under.menu.actions()[0].text() == "Under the photos in A"
    under.back_to_usual()
    assert delegate.show_name and delegate.info_fields == ["date"]
    under.set_field("keywords", True)
    under.everywhere()
    photos.open_folder(str(b))
    assert delegate.info_fields == ["date", "keywords"] and win.media.under_photos == {}
    win.close()
