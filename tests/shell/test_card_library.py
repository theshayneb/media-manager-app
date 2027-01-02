"""Cards from Obsidian (0.7.133, the user's approved mock-up, options A and B): the cards' notes read (only their
properties, cached), the Card library with its Filter, Planned cards, and the Layouts tab's From Obsidian."""

import os
import time
from datetime import date

from PIL import Image
from PySide6.QtWidgets import QApplication, QToolBar

NOTE = """---
Image: "[[{image}]]"
Type:
  - journaling
Size:
  - 3x4
Colors:
  - blue
  - white
Themes: [winter, "weather & sky"]
Brand: Paper Co
Kit: Frosty
Project: {project}
Date: {date}
---
**Item:** `VIEW[{{Image}}][link]`
"""


def _note(folder, name, image, project="", day="", colors=None):
    text = NOTE.format(image=image, project=f'"[[{project}]]"' if project else "", date=day)
    if colors:
        text = text.replace("  - blue\n  - white\n", "".join(f"  - {c}\n" for c in colors))
    (folder / f"{name}.md").write_text(text, encoding="utf-8")


def _vault(tmp_path):
    folder = tmp_path / "Dashboard" / "Hobbies" / "Digital Craft Supplies"
    images = folder / "Images"
    images.mkdir(parents=True)
    for n, colour in enumerate(("#7fa7d6", "#c0392b", "#3c6e4f")):
        Image.new("RGB", (30, 40), colour).save(images / f"card{n}.png")
    _note(folder, "Snow day journal", "card0.png", "Project Life", "2026-12-22")
    _note(folder, "Day 20 number", "card1.png", "December Daily", "2026-12-20", colors=["red"])
    day = folder / "Day 20 number.md"
    day.write_text(day.read_text(encoding="utf-8").replace('"weather & sky"]', '"weather & sky", "insects / garden"]'),
                   encoding="utf-8")
    _note(folder, "Pine filler", "card2.png", colors=["green"])
    text = (folder / "Pine filler.md").read_text(encoding="utf-8")
    (folder / "Pine filler.md").write_text(text.replace('"weather & sky"]', '"weather & sky", "vacation & relaxation",'
                                                        ' "exploration"]'), encoding="utf-8")
    Image.new("RGB", (30, 40)).save(images / "old.png")
    _note(folder, "Old card", "old.png", colors=["blue"])
    old = folder / "Old card.md"
    old.write_text(old.read_text(encoding="utf-8").replace("Kit: Frosty", "Kit: Frosty\ntags:\n  - archive"),
                   encoding="utf-8")  # #archive: never shown
    (folder / "Not a card.md").write_text("# just text\n", encoding="utf-8")
    return tmp_path / "Dashboard", folder


def test_a_note_s_properties():
    from media_manager import card_notes

    card = card_notes.card_from("x/Snow.md", NOTE.format(image="Images/card0.png|Snow", project='"[[Project Life]]"',
                                                         date="2026-12-22"))
    assert card is not None and card.image == "card0.png" and card.title == "Snow"
    assert card.type == ["journaling"] and card.size == ["3x4"] and card.colors == ["blue", "white"]
    assert card.themes == ["winter", "weather & sky"] and card.brand == "Paper Co" and card.kit == "Frosty"
    assert card.project == ["Project Life"] and card.day == date(2026, 12, 22)
    assert card_notes.card_from("y.md", "---\nType: sticker\n---\n") is None  # no Image: not a card note
    assert card_notes.properties("no front matter") == {}


def test_the_folder_is_read_once_then_only_changes(tmp_path, monkeypatch):
    from media_manager import card_notes

    _v, folder = _vault(tmp_path)
    cache = tmp_path / "cache" / "card-notes.json"
    cards = card_notes.Cards(cache).read(folder)
    assert sorted(c.title for c in cards) == ["Day 20 number", "Pine filler", "Snow day journal"]
    assert all(c.path and os.path.isfile(c.path) for c in cards)
    opened = []
    real_open = open

    def counting(path, *a, **k):  # type: ignore[no-untyped-def]
        if str(path).endswith(".md"):
            opened.append(path)
        return real_open(path, *a, **k)

    monkeypatch.setattr("builtins.open", counting)
    again = card_notes.Cards(cache)  # (a new start: from the cache)
    assert len(again.read(folder)) == 3 and opened == []
    time.sleep(0.01)
    _note(folder, "Pine filler", "card2.png", "Project Life", "2026-12-24", colors=["green"])
    found = {c.title: c for c in again.read(folder)}
    assert len(opened) == 1 and found["Pine filler"].day == date(2026, 12, 24)
    picked = {"colors": {"Blue", "green"}, "size": {"3x4"}}
    assert sorted(c.title for c in found.values() if card_notes.passes(c, picked)) == ["Pine filler",
                                                                                     "Snow day journal"]
    assert [c.title for c in found.values() if card_notes.passes(c, {}, "day number")] == ["Day 20 number"]
    assert dict(card_notes.facets(list(found.values()), "project")) == {"Project Life": 2, "December Daily": 1}


def _wait(cond, seconds=10.0):
    end = time.time() + seconds
    while time.time() < end:
        QApplication.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return cond()


def test_card_library_filter_and_layouts(tmp_path):
    QApplication.instance() or QApplication([])
    from tests.shell.test_window import _music_folders

    _music_folders(tmp_path)
    from media_manager import card_library
    from media_manager.app import build_window

    vault, folder = _vault(tmp_path)
    win = build_window()
    win.media.obsidian_vault = str(vault)
    lib = win.card_library
    lib.read()
    assert _wait(lambda: lib.read_once and not lib.reading)
    win.fill()
    item = win._item("photos", card_library.LIBRARY)
    assert item is not None and [k for k, _l, _t in win.entries()["photos"] if k.startswith("card-")] == [
        card_library.LIBRARY]  # (no Planned cards since 0.7.134: they're in Project Life's weeks)
    photos = win.photos
    win._clicked(item)
    assert _wait(lambda: len(photos.model.items) == 3)  # (the #archive one isn't there)
    assert win.side.currentWidget() is lib.panel and win.side_switch.buttons[1].text() == "Filter"
    assert win.layouts.selected_group() is None  # (cards aren't Project Life's prints: none "waiting")
    notes = card_library.card_notes
    themes = dict(notes.facets(lib.cards, "themes"))
    assert list(themes) == notes.OPTIONS["themes"]  # (the user's list, whole: "insects / garden" is under insects)
    assert themes["weather & sky"] == 3 and themes["vacation & relaxation"] == 1 and themes["winter"] == 3
    assert themes["animals & insects"] == 1  # "insects / garden" holds insects
    chips = {b.property("value"): b for b in lib.panel.chips["themes"]}
    assert "halloween" not in chips  # (no card has it: not shown)
    shown = [b.property("value") for b in lib.panel.chips["themes"]]
    assert shown == sorted(shown, key=str.casefold)  # (A to Z; n/a would be last)
    assert not lib.panel.clears[("themes",)].isVisibleTo(lib.panel)
    chips["animals & insects"].click()  # any card with animals OR insects in a Theme
    assert [i.name for i in photos.model.items] == ["card1.png"]
    lib.panel._clear()
    chips = {b.property("value"): b for b in lib.panel.chips["themes"]}
    chips["travel & exploration"].click()
    assert [i.name for i in photos.model.items] == ["card2.png"]
    lib.panel._clear()
    colours = {b.property("value"): b for b in lib.panel.chips["colors"]}
    colours["red"].click()
    assert [i.name for i in photos.model.items] == ["card1.png"]
    assert lib.panel.clears[("colors",)].isVisibleTo(lib.panel)
    assert not lib.panel.clears[("themes",)].isVisibleTo(lib.panel)
    lib.panel.clears[("colors",)].click()  # one card's Clear
    assert len(photos.model.items) == 3 and not lib.chosen().get("colors")
    colours = {b.property("value"): b for b in lib.panel.chips["colors"]}
    colours["red"].click()
    lib.panel._clear()
    assert len(photos.model.items) == 3
    photos.search_box.setText("frosty pine")  # the top bar's search looks in the notes
    assert [i.name for i in photos.model.items] == ["card2.png"]
    photos.search_box.setText("")
    meta = photos._read_meta([str(folder / "Images" / "card0.png")])
    assert meta[str(folder / "Images" / "card0.png")].date_taken.date() == date(2026, 12, 22)  # the note's Date
    pics = tmp_path / "Pics"
    pics.mkdir()
    win.media.photo_library_folder = str(pics)
    win._clicked(win._item("photos", "photo-library"))  # straight to the Library: not cards any more
    assert lib.active == "" and win.side.currentWidget() is not lib.panel and photos.search_text is None
    assert win.side_switch.buttons[1].text() == "Layouts"
    win._clicked(win._item("photos", card_library.LIBRARY))
    assert lib.active == card_library.LIBRARY and win.side.currentWidget() is lib.panel
    win.show_side(0)  # Details while in Card library: then Filter again
    assert win.side.currentWidget() is win.details_scroll
    win.show_side(1)
    assert win.side.currentWidget() is lib.panel
    other = tmp_path / "Other"
    other.mkdir()
    photos.open_folder(str(other))  # somewhere else: the same
    assert lib.active == "" and win.side.currentWidget() is not lib.panel and photos.model.listing is None
    win.close()


def test_nothing_in_the_vault_is_ever_changed(tmp_path):
    """The user's rule: the notes folder (and its Images) holds the untouched cards. No write, rename, move,
    delete, tag or new file there; Edit's Save makes a copy in the Project Life (print) folder."""
    import pytest

    QApplication.instance() or QApplication([])
    from tests.shell.test_window import _music_folders

    _music_folders(tmp_path)
    from media_manager import photo_edit, protect
    from media_manager.app import build_window
    from photo_manager.core import fileops
    from photo_manager.core.exiftool import ExifTool

    vault, folder = _vault(tmp_path)
    prints = tmp_path / "Project Life"
    prints.mkdir()
    win = build_window()
    win.media.obsidian_vault = str(vault)
    win.media.print_folder = str(prints)
    card = folder / "Images" / "card0.png"
    before = card.read_bytes()
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    assert protect.protected(str(card)) and not protect.protected(str(prints / "x.jpg"))
    assert fileops.recycle([str(card)])[0][1] == protect.MESSAGE
    moved, failed = fileops.move([str(card)], str(elsewhere))
    assert moved == {} and failed
    assert fileops.rename({str(card): str(card.with_name("renamed.png"))})[0] == {}
    copied, failed = fileops.copy([str(prints)], str(folder / "Images"))  # nothing new put in there either
    assert copied == {} and failed
    assert ExifTool.write(None, str(card), ["-XMP:Label=Red"]) == protect.MESSAGE  # (not Photos' label tag)
    # 0.7.149 (the user's request): a colour label is the one thing a card may get; nothing else, not even with it
    from photo_manager.core.metadata import flag_args, keyword_args, label_args

    assert protect.label_only(label_args("Red")) == "Red" and protect.label_only(label_args("")) == ""
    assert protect.label_only(label_args("") + flag_args("Star", False)[1:] + flag_args("Bookmark", False)[1:]) == ""
    assert protect.label_only(flag_args("Star", True)) is None
    assert protect.label_only(label_args("Red") + flag_args("Star", True)[1:]) is None
    assert protect.label_only(label_args("Red") + keyword_args(str(card), ["x"])) is None
    if win.photos.et is not None:
        assert win.photos.et.write(str(card), label_args("Red")) is None
        assert win.photos.et.read([str(card)], ["-XMP:Label"])[0].get("XMP:Label") == "Red"
        assert win.media.card_labels == {"card0.png": "Red"}
        assert win.photos.et.write(str(card), keyword_args(str(card), ["x"])) == protect.MESSAGE
        assert win.photos.et.write(str(card), label_args("")) is None and win.media.card_labels == {}
        card.write_bytes(before)
    from media_manager import card_notes

    win.card_library._labelled(str(card), "Green")  # (Card library shows it without reading the picture)
    shown = card_notes.Card(note="Snow day journal.md", image="card0.png", path=str(card))
    assert win.card_library._meta(shown).label == "Green"
    win.card_library._labelled(str(card), "")
    assert win.card_library._meta(shown).label == ""
    with pytest.raises(PermissionError):
        photo_edit.save_edit(str(card), photo_edit.Adjustments())
    with pytest.raises(PermissionError):
        from photo_manager.ui import main_window  # (Crop and Convert go through the same checks)
        main_window.save_crop(str(card), (0, 0, 10, 10))
    adj = photo_edit.Adjustments()
    adj.brightness = 30
    out = photo_edit.save_edit(str(card), adj, copy_to=win.card_library.copy_edits_to(str(card)))
    assert os.path.dirname(out) == str(prints) and os.path.basename(out) == "card0 - edited.png"
    assert card.read_bytes() == before and sorted(p.name for p in (folder / "Images").iterdir()) == [
        "card0.png", "card1.png", "card2.png", "old.png"]
    assert win.card_library.copy_edits_to(str(prints / "other.jpg")) == ""  # (any other photo: as before)
    # 0.7.140 (the user saw "The print copy wasn't saved" for a Camera Roll photo): only Images is untouchable, and
    # a Print size copy is always saved, wherever the print folder is, never over a file that's there
    from media_manager import print_size

    assert not protect.protected(str(folder / "Snow day journal.md"))
    inside = folder / "Project Life"
    inside.mkdir()
    photo = elsewhere / "12-23-2026 09-24-42 PM.jpg"
    Image.new("RGB", (900, 1200), "#884422").save(photo)
    size = print_size.SIZES[0]
    for target in (inside, folder / "Images"):
        copy = print_size.save_print(str(photo), photo_edit.Adjustments(), photo_edit.Turn(), (0, 0, 900, 1200), size,
                                     False, str(target))
        assert os.path.dirname(copy) == str(target) and os.path.isfile(copy)
    copy = print_size.save_print(str(card), photo_edit.Adjustments(), photo_edit.Turn(), (0, 0, 30, 40), size, False,
                                 str(folder / "Images"))  # a card's print copy beside it: a new file
    assert card.read_bytes() == before and os.path.basename(copy) != "card0.png"
    win.close()


def test_comma_lists_are_separate_values():
    """Bug 51: "christmas, disney" on one line was one chip of its own; an odd pasted space showed as "yellow,â"."""
    from media_manager import card_notes

    text = ('---\nImage: "[[a.png]]"\nColors: yellow,\u00e2\u20ac\u00af orange\n'
            "Themes: christmas, fall & thanksgiving, winter\n---\n")
    card = card_notes.card_from("n", text)
    assert card.colors == ["yellow", "orange"] and card.themes == ["christmas", "fall & thanksgiving", "winter"]
    themes = card_notes.facets([card], "themes")
    assert [t for t, _n in themes] == card_notes.OPTIONS["themes"]  # no chip of its own
    assert dict(themes)["thanksgiving"] == 1 and dict(themes)["christmas"] == 1


def test_cards_sorted_and_grouped_by_their_notes(tmp_path):
    """0.7.139 (the user's request): Sort by / Group by Type, Size, Colors, Themes, Brand, Kit; a card with two colours
    is in both groups."""
    QApplication.instance() or QApplication([])
    from tests.shell.test_window import _music_folders

    _music_folders(tmp_path)
    from media_manager import card_library
    from media_manager.app import build_window
    from photo_manager.ui.grid import GroupHeader

    vault, folder = _vault(tmp_path)
    win = build_window()
    win.media.obsidian_vault = str(vault)
    lib = win.card_library
    lib.read()
    assert _wait(lambda: lib.read_once and not lib.reading)
    win.fill()
    win._clicked(win._item("photos", card_library.LIBRARY))
    photos = win.photos
    assert _wait(lambda: len(photos.model.items) == 3)
    group, sort = photos.group_combo, photos.sort_combo
    assert group.findData("card:themes") >= 0 and sort.findData("card:brand") >= 0
    # 0.7.149: the user picked Photos' file "Size" thinking it was the card's: no two entries share a name
    names = [sort.itemText(i) for i in range(sort.count())]
    assert len(names) == len(set(names)) and sort.itemText(sort.findData("card:size")) == "Card size"
    # 0.7.150 (the user's request): Note, right after Open, opens the selected card's note in Obsidian
    bar_actions = [a.iconText() for a in photos.findChildren(QToolBar)[0].actions()] if photos.findChildren(
        QToolBar) else []
    note = photos.note_action
    assert note.isVisible() and note.iconText() == "Note"
    if "Open" in bar_actions:
        assert bar_actions[bar_actions.index("Open") + 1] == "Note"
    opened = []
    from PySide6.QtGui import QDesktopServices

    real = QDesktopServices.openUrl
    QDesktopServices.openUrl = lambda url: opened.append(url.toString()) or True
    try:
        photos.grid.select_paths([str(folder / "Images" / "card1.png")])
        note.trigger()
    finally:
        QDesktopServices.openUrl = real
    assert len(opened) == 1 and opened[0].startswith("obsidian://open?path=")
    assert opened[0].endswith("Day%2020%20number.md") or opened[0].endswith("Day 20 number.md")
    group.setCurrentIndex(group.findData("card:colors"))
    model = photos.model
    heads = [r.title for r in model.rows if isinstance(r, GroupHeader)]
    assert heads == ["White", "Red", "Green", "Blue"]  # (the Filter's order: the user's list)
    card0 = str(folder / "Images" / "card0.png")
    assert len(model.rows_of(card0)) == 2 and len(model.items) == 3  # in White and Blue; still 3 cards
    assert lib.view(card_library.LIBRARY)["group"] == "card:colors"  # kept with Card library
    photos.grid.toggle_group("White")  # folded: its copy hidden, Blue's still shown
    first, second = model.rows_of(card0)
    assert photos.grid.isRowHidden(first) and not photos.grid.isRowHidden(second)
    photos.grid.selectAll()
    assert photos.grid.selected_paths().count(card0) == 1
    photos.grid.toggle_group("White")
    sort.setCurrentIndex(sort.findData("card:colors"))
    group.setCurrentIndex(group.findData("none"))
    assert [i.name for i in model.items] == ["card0.png", "card1.png", "card2.png"]  # white, red, green
    group.setCurrentIndex(group.findData("card:kit"))
    assert [r.title for r in model.rows if isinstance(r, GroupHeader)] == ["Frosty"]
    other = tmp_path / "Other"
    other.mkdir()
    photos.open_folder(str(other))  # left: the boxes are Photos' own again
    assert group.findData("card:themes") < 0 and sort.findData("card:brand") < 0
    assert not str(model.group_by).startswith("card:") and not str(model.sort_by).startswith("card:")
    assert photos.note_action.isVisible()  # (Note: in every folder since 0.7.168, the user's request)


def test_where_edits_are_saved(tmp_path):
    """0.7.143 (the user's rules): an Edit is saved over the photo (Camera Roll, Project Life, a photo that's somewhere
    under the notes folder but not in Images); text or a picture added = a copy in Project Life; a card in Images is
    never changed: its Edit is a copy (in Project Life)."""
    QApplication.instance() or QApplication([])
    from tests.shell.test_window import _music_folders

    _music_folders(tmp_path)
    from media_manager import card_edit, photo_edit
    from media_manager.app import build_window

    vault, folder = _vault(tmp_path)
    prints = folder / "Project Life"  # (even inside the notes folder)
    prints.mkdir()
    roll = tmp_path / "Camera Roll"
    roll.mkdir()
    win = build_window()
    win.media.obsidian_vault = str(vault)
    win.media.print_folder = str(prints)
    photos = win.photos
    adj = photo_edit.Adjustments()
    adj.brightness = 30

    def save(path, steps=None):  # type: ignore[no-untyped-def]
        saved: list[str] = []
        photo_edit.save_in_photos(photos, str(path), adj, steps=steps, then=saved.append)
        end = time.time() + 15
        while not saved and time.time() < end:
            QApplication.processEvents()
            time.sleep(0.01)
        assert saved, photos.status.text()
        return saved[0]

    for where in (roll, prints):
        photo = where / "p.jpg"
        Image.new("RGB", (40, 30), "#884422").save(photo)
        assert save(photo) == str(photo)  # saved over it
        assert sorted(p.name for p in where.iterdir()) == ["p.jpg"]
    text = [card_edit.TextStep(box=(0.1, 0.1, 0.9, 0.5), text="Hello")]
    photo = roll / "p.jpg"
    out = save(photo, text)
    assert os.path.dirname(out) == str(prints) and "journaled" in os.path.basename(out)
    assert sorted(p.name for p in roll.iterdir()) == ["p.jpg"]
    card = folder / "Images" / "card0.png"
    before = card.read_bytes()
    out = save(card)
    assert os.path.dirname(out) == str(prints) and card.read_bytes() == before
    out = save(card, text)
    assert os.path.dirname(out) == str(prints) and card.read_bytes() == before
    win.close()


def test_labelled_cards_in_december_daily(tmp_path):
    """0.7.151 (the user saw red cards come and go in December Daily, or sit in "No date taken"): a label view lists
    the cards with its label (they're not in Camera Roll or Project Life), dated by their note, never by the picture
    (even when a read of the picture, with no date, is remembered)."""
    QApplication.instance() or QApplication([])
    from tests.shell.test_window import _music_folders

    _music_folders(tmp_path)
    from media_manager.app import build_window
    from media_manager.photo_views import KEY
    from photo_manager.core.metadata import Meta
    from photo_manager.ui.grid import GroupHeader

    vault, folder = _vault(tmp_path)
    prints = tmp_path / "Project Life"
    prints.mkdir()
    win = build_window()
    win.show()
    win.media.obsidian_vault = str(vault)
    win.media.print_folder = str(prints)
    photos = win.photos
    win.photo_views.look = lambda: None
    lib = win.card_library
    lib.read()
    assert _wait(lambda: lib.read_once and not lib.reading)
    card1 = folder / "Images" / "card1.png"  # (its note: Day 20 number, 2026-12-20)
    lib._labelled(str(card1), "Red")
    st = card1.stat()
    photos.model.meta_cache.put(str(card1), st.st_size, st.st_mtime, Meta(label="Red"))  # (the picture, read once)
    view = {"id": "dd", "name": "December Daily", "folder": str(prints), "label": "Red", "group": "none",
            "sort": "date"}
    win.media.photo_views.append(view)
    win.fill()
    win._clicked(win._item("photos", KEY + "dd"))
    assert _wait(lambda: photos.model.item(str(card1)) is not None)
    item = photos.model.item(str(card1))
    assert item.meta.date_taken is not None and item.meta.date_taken.date().isoformat() == "2026-12-20"
    photos.apply_filter()
    heads = [r.title for r in photos.model.rows if isinstance(r, GroupHeader) and not r.empty]
    assert heads == ["Sunday, December 20, 2026"]
    assert photos.model.item(str(folder / "Images" / "card0.png")) is None  # (no label: not in it)
    win.close()


def test_old_card_copies_lose_the_card_s_label(tmp_path):
    """0.7.166 (the user couldn't find "IACB … - 6x4 No.jpg" in Project Life): a Print size copy of a card made before
    0.7.165 had the card's colour label, so Project Life hid it. Once the cards are read its label is taken off (and
    only its: a photo's labelled copy and the card itself keep theirs), and it shows."""
    import pytest

    from photo_manager.core.exiftool import ExifTool, find_exiftool

    if not find_exiftool():
        pytest.skip("ExifTool not installed")
    QApplication.instance() or QApplication([])
    from tests.shell.test_window import _music_folders

    _music_folders(tmp_path)
    from media_manager.app import build_window
    from photo_manager.core.metadata import label_args

    vault, folder = _vault(tmp_path)
    prints = tmp_path / "Project Life"
    prints.mkdir()
    card = folder / "Images" / "card0.png"
    old, mine = prints / "card0 - 6x4 No.jpg", prints / "IMG_1 - 3x4 No.jpg"
    with ExifTool(find_exiftool()) as et:
        for path in (card, old, mine):
            if path.suffix == ".jpg":
                Image.new("RGB", (30, 40)).save(path)
            et.write(str(path), label_args("Red"))
    win = build_window()
    win.show()
    win.media.obsidian_vault = str(vault)
    win.media.print_folder = str(prints)
    win.show_kind("photos")
    photos, lib = win.photos, win.card_library
    lib.read()

    def label(path):  # type: ignore[no-untyped-def]
        with ExifTool(find_exiftool()) as et:
            d = et.read([str(path)], ["-XMP:Label"])[0]
        return next((v for k, v in d.items() if k.endswith("Label")), "")

    end = time.time() + 20
    while label(old) and time.time() < end:
        QApplication.processEvents()
        time.sleep(0.05)
    assert label(old) == "" and label(mine) == "Red" and label(card) == "Red"
    photos.open_folder(str(prints))
    end = time.time() + 10
    while time.time() < end and not (len(photos.model.all_items) == 2
                                     and all(i.meta is not None for i in photos.model.all_items)):
        QApplication.processEvents()
        time.sleep(0.02)
    assert [i.name for i in photos.model.items] == ["card0 - 6x4 No.jpg"]  # (the photo's Red copy: its album's)
    win.close()
