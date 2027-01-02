"""Right-click › Pop out (0.7.168): a folder in a window of its own, only to look at and drag cards from."""

import os
from types import SimpleNamespace

from PIL import Image
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QDropEvent
from PySide6.QtWidgets import QApplication

from tests.shell.test_card_library import _vault
from tests.shell.test_window import _music_folders, _wait


def _window(tmp_path):
    QApplication.instance() or QApplication([])
    _music_folders(tmp_path)
    vault, folder = _vault(tmp_path)
    prints = tmp_path / "Project Life"
    prints.mkdir()
    for name in ("b beach.jpg", "a lake.jpg"):
        Image.new("RGB", (40, 30), "#446688").save(prints / name)
    from media_manager.app import build_window

    win = build_window()
    win.media.obsidian_vault, win.media.print_folder = str(vault), str(prints)
    win.photos.settings.favorites = [str(prints)]
    win.photos.settings.sort_by = "name"
    win.fill()
    return win, prints, folder


def _names(pop):
    return [os.path.basename(e[0].path) for e in pop.shown]


def test_a_folder_pops_out(tmp_path):
    win, prints, _folder = _window(tmp_path)
    win.show()
    key = "fav:" + str(prints)
    pop = win.pop_outs.open(key, "Project Life")
    assert _wait(lambda: len(pop.shown) == 2)
    assert _names(pop) == ["a lake.jpg", "b beach.jpg"] and pop.windowTitle() == "Project Life"
    assert pop.isWindow() and pop.parent() is win and win.pop_outs.open(key, "Project Life") is pop
    pop.search.setText("BEACH")
    assert _names(pop) == ["b beach.jpg"]
    pop.search.clear()
    # A new file comes in, and what was selected stays selected
    pop._select(1)
    Image.new("RGB", (40, 30)).save(prints / "aa new.jpg")
    pop.look()
    assert _wait(lambda: len(pop.shown) == 3)
    assert os.path.basename(pop.path()) == "b beach.jpg"
    # Its larger view steps through what's shown; Delete does nothing there
    pop.open_viewer()
    pop.viewer.navigate.emit(-1)
    assert os.path.basename(pop.viewer.path) == "aa new.jpg"
    pop.viewer.delete_requested.emit()
    assert (prints / "aa new.jpg").exists()
    pop.viewer.close()
    # Hidden and shown with the main window; a closed one stays closed
    win.hide()
    assert not pop.isVisible()
    win.show()
    assert pop.isVisible()
    pop.close()
    win.hide()
    win.show()
    assert not pop.isVisible()
    pop.show()
    win.close()
    assert not pop.isVisible()


def test_a_picture_dragged_from_it_goes_on_a_card_but_never_moves(tmp_path):
    win, prints, _folder = _window(tmp_path)
    pop = win.pop_outs.open("fav:" + str(prints), "Project Life")
    assert _wait(lambda: len(pop.shown) == 2)
    data = pop.model.mimeData([pop.model.index(0)])

    def drop(widget, pos):
        event = QDropEvent(QPointF(pos), Qt.DropAction.CopyAction, data, Qt.MouseButton.LeftButton,
                           Qt.KeyboardModifier.NoModifier)
        widget.dropEvent(event)

    moved = []
    win.photos.move_paths = lambda *a, **k: moved.append(a)
    drop(win.list, win.list.visualItemRect(win._item("photos", "fav:" + str(prints))).center())
    from photo_manager.ui.folders import dropped_files

    assert moved == [] and dropped_files(SimpleNamespace(mimeData=lambda: data)) == []
    from media_manager.edit_view import EditView

    card = tmp_path / "card.jpg"
    Image.new("RGB", (300, 200), "white").save(card)
    view = EditView()
    view.resize(900, 700)
    view.load(str(card))
    drop(view.view, QPoint(200, 200))
    assert [os.path.basename(s.path) for s in view.card.steps] == ["a lake.jpg"]
    view.close()
    win.close()


def test_what_each_kind_of_entry_lists(tmp_path):
    """As the main window shows it: Project Life without its labelled photos, a label folder, a saved filter with its
    words, Card library by its notes' words."""
    win, prints, folder = _window(tmp_path)
    from media_manager import card_library
    from media_manager.pop_out import list_entry
    from photo_manager.core.metadata import Meta

    red = prints / "a lake.jpg"
    st = os.stat(red)
    win.photos.model.meta_cache.put(str(red), st.st_size, st.st_mtime, Meta(label="Red", keywords=["holiday"]))
    win.photo_views.index.note(str(red), st.st_size, st.st_mtime, "Red")
    win.media.photo_views = [
        {"id": "r", "name": "Mini album", "folder": str(prints), "label": "Red", "group": "none", "sort": "name"},
        {"id": "f", "name": "Trips", "kind": "filter", "folder": str(prints), "library": False,
         "filters": {"labels": ["Red"]}, "search": "holiday", "group": "none", "sort": "name", "reverse": False}]

    def names(key):
        return [os.path.basename(e[0].path) for e in list_entry(win, key)[0]]

    assert names("fav:" + str(prints)) == ["b beach.jpg"]
    win.media.photo_views[0]["hide_in_pl"] = False
    assert names("fav:" + str(prints)) == ["a lake.jpg", "b beach.jpg"]
    assert names("view:r") == ["a lake.jpg"] and names("view:f") == ["a lake.jpg"]
    win.media.photo_views[1]["search"] = "work"
    assert names("view:f") == [] and names("view:gone") == []
    win.card_library.read()
    assert _wait(lambda: win.card_library.read_once and not win.card_library.reading)
    pop = win.pop_outs.open(card_library.LIBRARY, "Card library")
    assert _wait(lambda: len(pop.shown) == 3)
    pop.search.setText("december daily")
    assert _names(pop) == ["card1.png"]
    win.close()


def test_note_opens_for_cards_and_their_copies_anywhere(tmp_path):
    """0.7.168 (the user's request): Note isn't only for Card library. It's always on the bar, on when the selected
    picture is a card, or a copy of one by its name."""
    win, prints, folder = _window(tmp_path)
    for name in ("card0 - 6x4 No.jpg", "card1 - journaled (2).jpg"):
        Image.new("RGB", (40, 30)).save(prints / name)
    win.show()
    photos, lib = win.photos, win.card_library
    win._clicked(win._item("photos", "fav:" + str(prints)))
    assert _wait(lambda: len(photos.model.items) == 4)
    note = photos.note_action
    assert note.isVisible() and not note.isEnabled()
    photos.grid.select_paths([str(prints / "card0 - 6x4 No.jpg")])  # (the notes are read because of this)
    assert _wait(note.isEnabled)
    photos.grid.select_paths([str(prints / "b beach.jpg")])
    assert not note.isEnabled() and note.isVisible()
    stem = {n: os.path.splitext(os.path.basename(lib.note_of(str(prints / n))))[0] for n in (
        "card0.png", "card0 - 6x4 No.jpg", "card1 - journaled (2).jpg", "card2 - 3x4 Border - 4x4 No.jpg",
        "card2 - edited.jpg", "CARD1 - 6x4 Border (3).jpg", "card0 at the beach.jpg", "card9 - 6x4 No.jpg")}
    assert list(stem.values()) == ["Snow day journal", "Snow day journal", "Day 20 number", "Pine filler",
                                   "Pine filler", "Day 20 number", "", ""]
    win.close()


def test_a_photo_to_take_colours_from_picked_in_a_folder(tmp_path):
    """0.7.169 (the user's request): Edit's Photo ▾ › From Media Manager ▸ a folder; a click shows the photo."""
    from PySide6.QtWidgets import QPushButton

    win, prints, _folder = _window(tmp_path)
    (prints / "broken.jpg").write_bytes(b"not a picture")
    (prints / "clip.mp4").write_bytes(b"0")
    key = "fav:" + str(prints)
    win.media.photo_views = [{"id": "r", "name": "Mini album", "folder": str(prints), "label": "Red", "group": "none",
                              "sort": "name"}]
    win.fill()
    win.show()
    win._clicked(win._item("photos", key))
    assert _wait(lambda: len(win.photos.model.items) == 4)  # (the first folder opening would close Edit)
    view = win.edit.view
    win.edit.enter(str(prints / "b beach.jpg"))
    tools = view.card
    button = next(b for b in tools.fill_colour.findChildren(QPushButton) if b.text().startswith("Photo"))
    menu = button.menu()
    menu.aboutToShow.emit()
    folders, from_file = menu.actions()
    assert from_file.text() == "From a file…" and folders.isEnabled()
    names = {a.text(): a for a in folders.menu().actions()}
    assert {"Library", "Card library", "Project Life", "Mini album"} <= set(names)
    assert not any("Add" in n or "Open" in n for n in names) and not names["Mini album"].icon().isNull()
    plain = win.pop_outs.open(key, "Project Life")
    names["Project Life"].trigger()
    pop = win.pop_outs.windows[key, True]
    assert pop is not plain and pop.isVisible()
    assert _wait(lambda: len(pop.shown) == 3)  # (no video)
    for row, name in ((0, "a lake.jpg"), (1, "b beach.jpg")):
        pop.grid.setCurrentIndex(pop.model.index(row))
        pop.grid.clicked.emit(pop.model.index(row))
        assert os.path.basename(tools.photo.path) == name and pop.isVisible()
    pop.grid.setCurrentIndex(pop.model.index(2))
    pop.grid.clicked.emit(pop.model.index(2))
    assert "Couldn't open broken.jpg" in pop.count.text() and tools.photo.path.endswith("b beach.jpg")
    names["Library"].trigger()  # one at a time; Edit closing closes it, not the plain one
    other = win.pop_outs.windows[photo_library_key(), True]
    assert other.isVisible() and not pop.isVisible()
    win.edit.leave()
    assert not other.isVisible() and plain.isVisible()
    win.close()


def photo_library_key():
    from media_manager import photo_library

    return photo_library.KEY
