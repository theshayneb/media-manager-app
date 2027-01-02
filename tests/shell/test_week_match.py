"""Match a week (0.7.157, the user's approved mock-up): a scrapbook week picks the Card library's Themes and Colors."""

import os
from datetime import date

import pytest
from PIL import Image
from PySide6.QtWidgets import QApplication, QPushButton

from tests.shell.test_card_library import _wait

CARD = '---\nImage: "[[{n}.png]]"\nType:\n  - {type}\nColors:\n{colors}Themes:\n{themes}---\n'


def _card(folder, name, kind, colors, themes):
    def lines(values):
        return "".join(f"  - {v}\n" for v in values)

    Image.new("RGB", (30, 40)).save(folder / "Images" / f"{name}.png")
    (folder / f"{name}.md").write_text(CARD.format(n=name, type=kind, colors=lines(colors), themes=lines(themes)),
                                       encoding="utf-8")


def _day(vault, day, text):
    folder = vault / "Planning & Productivity" / "Journal Entries" / day[:4]
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{day}.md").write_text(f"---\n{text}---\n", encoding="utf-8")


def _media(vault, kind, name):
    folder = vault / "Media" / kind
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.md").write_text("", encoding="utf-8")


@pytest.mark.parametrize(("start", "last", "theme"), [
    (date(2026, 12, 6), date(2026, 12, 12), "winter"),      # (the user: christmas is only December 15–26)
    (date(2026, 12, 13), date(2026, 12, 19), "christmas"),
    (date(2026, 12, 20), date(2026, 12, 26), "christmas"),
    (date(2026, 12, 27), date(2026, 12, 31), "new year"),
    (date(2027, 1, 1), date(2027, 1, 9), "new year"),
    (date(2026, 10, 4), date(2026, 10, 10), "halloween"),
    (date(2026, 11, 1), date(2026, 11, 7), "fall"),
    (date(2026, 7, 5), date(2026, 7, 11), "summer"),
])
def test_themes_by_date(start, last, theme):
    from media_manager.week_match import themes

    assert themes(None, start, last) == [theme]


def test_themes_from_the_daily_notes(tmp_path):
    from media_manager import card_notes, week_match

    _media(tmp_path, "Video Games", "Beat Saber")
    _media(tmp_path, "TV Shows", "Frasier (1993)")
    places = tmp_path / "Planning & Productivity" / "Travel & Places"
    places.mkdir(parents=True)
    (places / "Kyuramen.md").write_text("---\ntags:\n  - place\n  - tea\n---\n", encoding="utf-8")
    for n in range(7, 14):
        _day(tmp_path, f"2026-06-{n:02d}", 'Related:\n  - "[[Beat Saber]]"\n')
    _day(tmp_path, "2026-06-08", 'Activities:\n  - 👥 friends\n  - 🧹 chores\nPlaces:\n  - "[[Kyuramen]]"\n')
    _day(tmp_path, "2026-06-09", 'Activities:\n  - 👥 friends\nRelated:\n  - "[[Frasier (1993)]]"\n')
    _day(tmp_path, "2026-06-10", 'Related:\n  - "[[Media/Books/Emma.md|Emma]]"\n  - "[[Unknown]]"\n')
    found = week_match.themes(tmp_path, date(2026, 6, 7), date(2026, 6, 13))
    assert found[0] == "friends & family" and "summer" not in found
    assert set(found[1:]) == {"books & comics", "games & fun", "food & drink", "movies / tv / theatre"}
    names = {*week_match.BY_DAY, *(b[4] for b in week_match.BY_DATE), *week_match.SEASONS}
    assert names <= set(card_notes.OPTIONS["themes"])  # only the user's own theme names
    assert set(week_match.COLOURS) <= set(card_notes.OPTIONS["colors"])


def test_colours():
    from media_manager.week_match import colours, shares

    for rgb, name in (("#b3202c", "red"), ("#2f7d3b", "green"), ("#2a9d96", "teal"), ("#2f6fd0", "blue"),
                      ("#f7f4ee", "white"), ("#111111", "black"), ("#808080", "grey"), ("#7a4a22", "brown"),
                      ("#f7d33c", "yellow"), ("#f08a1d", "orange"), ("#f4a6bd", "pink"), ("#7040b0", "purple")):
        assert shares(Image.new("RGB", (50, 50), rgb)) == {name: 1.0}, rgb
    bordered = Image.new("RGB", (100, 100), "white")
    bordered.paste("#b3202c", (4, 4, 96, 96))
    assert shares(bordered) == {"red": 1.0}  # a print copy's white border doesn't count
    seen, strong = colours([{"red": 0.2, "brown": 0.5, "blue": 0.03, "pink": 0.001}, {}])
    assert seen == ["red", "brown", "blue"] and strong == 2
    assert colours([]) == ([], 0)


def test_match_a_week(tmp_path):
    QApplication.instance() or QApplication([])
    from tests.shell.test_window import _music_folders

    _music_folders(tmp_path)
    from media_manager import card_library
    from media_manager.app import build_window

    vault = tmp_path / "Dashboard"
    folder = vault / "Hobbies" / "Digital Craft Supplies"
    (folder / "Images").mkdir(parents=True)
    _card(folder, "a red tree", "filler", ["red"], ["christmas"])
    _card(folder, "b both", "filler", ["red", "green"], ["christmas", "friends & family"])
    _card(folder, "c blue tree", "sticker", ["blue"], ["christmas"])
    _card(folder, "d stamp", "stamp", ["n/a"], ["christmas"])
    _card(folder, "e beach", "filler", ["red"], ["summer"])
    _card(folder, "f paper", "paper", ["red"], ["christmas"])
    _card(folder, "g tea", "journaling", ["green"], ["food & drink"])
    _day(vault, "2026-12-22", "Activities:\n  - 👥 friends\n")
    notes = {p: p.read_bytes() for p in vault.rglob("*.md")}
    prints = tmp_path / "Project Life"
    prints.mkdir()
    for n, rgb in enumerate(("#b3202c", "#2f7d3b")):
        exif = Image.Exif()
        exif[0x0132] = f"2026:12:2{n + 1} 12:00:00"
        Image.new("RGB", (60, 80), rgb).save(prints / f"p{n}.jpg", exif=exif)
    win = build_window()
    win.media.obsidian_vault, win.media.print_folder = str(vault), str(prints)
    win.resize(1500, 900)
    win.show()
    lib, photos, panel = win.card_library, win.photos, win.card_library.panel
    lib.read()
    assert _wait(lambda: lib.read_once and not lib.reading)
    win.fill()
    win._clicked(win._item("photos", card_library.LIBRARY))
    assert _wait(lambda: len(photos.model.items) == 7)
    lib.set_chosen("colors", {"blue"})  # the user's own choices, before
    view = lib.view(card_library.LIBRARY)
    before = (view["group"], view["sort"], {k: list(v) for k, v in view["filters"].items() if v})
    _wait(lambda: False, 1.0)  # (the window settles first: shell._hold_folders' own late re-sizing)
    width, least = win.details_dock.width(), win.details_dock.minimumSizeHint().width()
    combo = panel.week_combo
    assert combo.itemText(0) == "No week" and combo.currentIndex() == 0 and not panel.week_chips
    assert photos.sort_combo.findData(card_library.MATCH) < 0

    def names():
        return [i.name[0] for i in photos.model.items]

    def agree():
        for key in ("themes", "colors"):
            chosen = lib.chosen().get(key, set())
            for chips in (panel.chips, panel.week_chips):
                assert {b.property("value") for b in chips[key] if b.isChecked()} == chosen, key

    def chip(chips, key, value):
        return next(b for b in chips[key] if b.property("value") == value)

    lib.set_week("2026-51")
    assert _wait(lambda: "week_found" in view)
    assert lib.chosen() == {"themes": {"christmas", "friends & family"}, "colors": {"red", "green"},
                            "type": {"filler", "journaling", "sticker", "stamp"}}
    assert {b.property("value") for b in panel.chips["type"] if b.isChecked()} == lib.chosen()["type"]
    lib.set_chosen("type", set())  # (the rest of this test: as before 0.7.159)
    assert names() == ["b", "a", "d"]  # best first; the stamp by theme only; no blue one, no beach, no paper
    assert photos.model.group_by == "card:type" and photos.sort_combo.currentText() == "Best match"
    assert len(lib.week_pictures) == 2 and panel.week_combo.currentData() == "2026-51"
    agree()
    # a chip in either place changes both
    chip(panel.week_chips, "colors", "red").click()
    agree()
    assert lib.chosen()["colors"] == {"green"} and names() == ["b", "d"]
    chip(panel.chips, "colors", "blue").click()
    agree()
    assert sorted(names()) == ["b", "c", "d"] and chip(panel.week_chips, "colors", "blue").isChecked()
    panel.clears[("colors",)].click()
    agree()
    assert not lib.chosen().get("colors") and sorted(names()) == ["a", "b", "c", "d"]
    chip(panel.week_chips, "themes", "friends & family").click()
    agree()
    QApplication.processEvents()
    assert win.details_dock.minimumSizeHint().width() == least
    assert win.details_dock.width() == width  # (the user: it can NEVER change the panel's width)
    # left and back: the user's own chips stay, the week too
    photos.open_folder(str(prints))
    assert photos.sort_combo.findData(card_library.MATCH) < 0 and photos.model.sort_by != card_library.MATCH
    win._clicked(win._item("photos", card_library.LIBRARY))
    assert _wait(lambda: not lib.reading and bool(panel.week_chips) and len(photos.model.items) == 4)
    assert lib.chosen() == {"themes": {"christmas"}} and photos.sort_combo.currentText() == "Best match"
    agree()
    # a week with no photos and no notes: its season or date only; then No week: everything as before
    lib.set_week("2026-25")
    assert _wait(lambda: "week_found" in view)
    assert lib.chosen() == {"themes": {"summer"}, "type": {"filler", "journaling", "sticker", "stamp"}}
    assert names() == ["e"] and not lib.week_pictures
    lib.set_week("")
    assert (view["group"], view["sort"], {k: list(v) for k, v in view["filters"].items() if v}) == before
    assert names() == ["c"] and photos.model.group_by == before[0] and photos.model.sort_by == before[1]
    assert photos.sort_combo.findData(card_library.MATCH) < 0 and not panel.week_chips
    assert all(p.read_bytes() == data for p, data in notes.items())  # no note is ever changed
    win.close()


def test_insert_from_the_card_library(tmp_path):
    """Insert › From Card library (0.7.162, approved mock-up A): the cards with their own filters, the photo's week
    matched; a card picked goes to the caller; nothing in the vault changes; the Card library's choices untouched."""
    QApplication.instance() or QApplication([])
    from tests.shell.test_window import _music_folders

    _music_folders(tmp_path)
    from PySide6.QtWidgets import QPushButton

    from media_manager import card_library, card_picker
    from media_manager.app import build_window

    vault = tmp_path / "Dashboard"
    folder = vault / "Hobbies" / "Digital Craft Supplies"
    (folder / "Images").mkdir(parents=True)
    _card(folder, "a red tree", "filler", ["red"], ["christmas"])
    _card(folder, "c blue tree", "sticker", ["blue"], ["christmas"])
    _card(folder, "e beach", "filler", ["red"], ["summer"])
    _card(folder, "f paper", "paper", ["red"], ["christmas"])
    before = {p: p.read_bytes() for p in vault.rglob("*") if p.is_file()}
    win = build_window()
    win.media.obsidian_vault, win.media.print_folder = str(vault), ""
    win.show()
    lib = win.card_library
    lib.read()
    assert _wait(lambda: lib.read_once and not lib.reading)
    lib.view(card_library.LIBRARY)["filters"] = {"colors": ["blue"]}  # (the Card library's own)
    picked = []
    assert card_picker.available()
    picker = card_picker.open_picker(win, picked.append, date(2026, 12, 21))
    assert _wait(lambda: "week_found" in picker.state.view())
    assert picker.state.week() == "2026-51" and picker.panel.week_combo.currentData() == "2026-51"
    assert picker.state.chosen()["type"] == {"filler", "sticker"}
    names = [c.title for c in picker.model.cards]
    assert set(names) == {"a red tree", "c blue tree"}  # (christmas; no beach, no paper)
    assert lib.view(card_library.LIBRARY)["filters"] == {"colors": ["blue"]}
    # a chip: fewer cards
    next(b for b in picker.panel.chips["type"] if b.property("value") == "sticker").click()  # on → left out
    assert [c.title for c in picker.model.cards] == ["a red tree"]
    next(b for b in picker.panel.chips["type"] if b.property("value") == "sticker").click()  # left out → off
    picker.panel.chips["type"][0].click()  # (filler: on → left out → off again, back as it was)
    picker.panel.chips["type"][0].click()
    picker.state.view()["filters"]["type"] = ["filler"]
    picker.refresh()
    picker.search.setText("nothing like it")
    assert picker.model.rowCount() == 0 and not picker.insert_btn.isEnabled()
    picker.search.clear()
    index = picker.model.index(0)
    assert picker.model.mimeData([index]).urls()[0].toLocalFile().endswith("a red tree.png")
    picker.grid.setCurrentIndex(index)
    picker.insert_btn.click()
    assert picked == [str(folder / "Images" / "a red tree.png")] and picker.isVisible()  # (stays open)
    # No week: the chips from before
    picker.state.set_week("")
    assert not picker.state.chosen().get("themes") and len(picker.model.cards) == 4
    # Insert's menu: From Card library…, From a file…, the recent pictures
    card_picker.remember(picked[0])
    button = QPushButton("Add picture…")
    card_picker.add_menu(button, picked.append, lambda: picked.append("file"), lambda: None)
    button.menu().aboutToShow.emit()
    texts = [a.text() for a in button.menu().actions() if a.text()]
    assert texts == ["From Card library…", "From a file…", "Recent: a red tree"] and button.text().endswith("▾")
    button.menu().actions()[1].trigger()
    assert picked[-1] == "file"
    picker.close()
    assert {p: p.read_bytes() for p in vault.rglob("*") if p.is_file()} == before  # (only read: the user's rule)
    win.close()


def test_a_chip_clicked_twice_leaves_out_cards_with_only_that(tmp_path):
    """0.7.165 (the user's approved mock-up A): click = shown, again = leave out the cards whose ONLY theme it is
    (red, and "Leaving out:" at the card's foot), again = off. Christmas + another theme still shows."""
    QApplication.instance() or QApplication([])
    from tests.shell.test_window import _music_folders

    _music_folders(tmp_path)
    from media_manager import card_library, card_notes
    from media_manager.app import build_window

    assert card_notes.left_out(card_notes.Card("x.md", themes=["christmas"]), {"themes": {"christmas"}})
    assert not card_notes.left_out(card_notes.Card("x.md", themes=["christmas", "winter"]), {"themes": {"christmas"}})
    assert not card_notes.left_out(card_notes.Card("x.md"), {"themes": {"christmas"}})  # (no themes: not "only")
    vault = tmp_path / "Dashboard"
    folder = vault / "Hobbies" / "Digital Craft Supplies"
    (folder / "Images").mkdir(parents=True)
    _card(folder, "a only christmas", "filler", ["red"], ["christmas"])
    _card(folder, "b christmas and winter", "filler", ["red"], ["christmas", "winter"])
    _card(folder, "c winter", "filler", ["blue"], ["winter"])
    win = build_window()
    win.media.obsidian_vault = str(vault)
    win.show()
    lib, photos, panel = win.card_library, win.photos, win.card_library.panel
    lib.read()
    assert _wait(lambda: lib.read_once and not lib.reading)
    win.fill()
    win._clicked(win._item("photos", card_library.LIBRARY))
    assert _wait(lambda: len(photos.model.items) == 3)

    def christmas():
        return next(b for b in panel.chips["themes"] if b.property("value") == "christmas")

    def visible():
        return sorted(os.path.basename(i.path)[0] for i in photos.model.items if lib.passes(i))

    christmas().click()
    assert lib.chosen() == {"themes": {"christmas"}} and visible() == ["a", "b"]
    christmas().click()  # again: only christmas left out
    assert not lib.chosen().get("themes") and lib.leave_out() == {"themes": {"christmas"}}
    assert visible() == ["b", "c"] and christmas().text().startswith("✕ only christmas")
    row = panel.out_rows["themes"]
    assert not row.isHidden() and [b.text() for b in row.findChildren(QPushButton) if not b.isHidden()] == \
        ["only christmas  ✕"]
    assert not panel.clears[("themes",)].isHidden()
    # kept when the Card library is shown again
    win._clicked(win._item("photos", card_library.LIBRARY))
    assert _wait(lambda: lib.leave_out() == {"themes": {"christmas"}} and visible() == ["b", "c"])
    next(b for b in panel.out_rows["themes"].findChildren(QPushButton) if not b.isHidden()).click()  # its ✕
    assert not lib.leave_out() and visible() == ["a", "b", "c"] and panel.out_rows["themes"].isHidden()
    christmas().click()
    christmas().click()
    panel.clears[("themes",)].click()  # Clear takes the left-out ones too
    assert not lib.leave_out() and visible() == ["a", "b", "c"]
    win.close()
