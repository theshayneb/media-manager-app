"""The Story tab (0.7.156, the user's approved mock-up): the selected photo's week from the daily notes, one card per
date. It only shows: no note is ever changed, and the panel keeps its width."""

from datetime import date, datetime

from PIL import Image
from PySide6.QtWidgets import QApplication, QCheckBox, QPushButton

NOTE = """---
Date: 2026-12-21
Activities:
  - 🎵 listen to music
  - 🧹 chores
  - 👟 exercise
  - 🪻 talk to Mom
  - 🤕 headache
  - 💊 medicine
  - 🤗 self-care
  - 🍒
Steps: 9514
Places:
  - "[[Planning & Productivity/Travel & Places/Kyuramen]]"
Related:
  - "[[Media/Movies/Wicker (2026).md|Wicker (2026)]]"
  - "[[Beat Saber]]"
  - "[[Beat Saber]]"
Notes:
  - "11:00am: Feeling relaxed"
  - "09:45pm: She said \\"hi\\" to [[Reference/People/Mom|Mom]] & *me*"
  - 💾 Catching little birds
  - |-
    - first line
    • second: line
Mood: 🙂 good
---
> [!div-m|grid-m]
Notes: not a property
"""


def _write(vault, day, text):
    folder = vault / "Planning & Productivity" / "Journal Entries" / day[:4]
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{day}.md"
    path.write_text(text, encoding="utf-8")
    return path


def test_a_day_from_its_note():
    from media_manager.story import day_from

    day = day_from(NOTE, date(2026, 12, 21))
    assert day.did == ["Kyuramen", "Exercise", "Talked to Mom", "Headache"]  # (headache stays, medicine doesn't)
    assert day.words == ['She said "hi" to Mom & *me*', "Catching little birds", "- first line\n• second: line"]
    assert day.media == ["Wicker", "Beat Saber"] and day.steps == 9514
    assert not day_from("no properties", date(2026, 1, 1)) and not day_from("---\nNotes:\n---\n", date(2026, 1, 1))


def test_entries_as_they_are_written():
    from media_manager.story import CUT, cut, entry, name_of, properties

    assert entry("11:00am: Feeling happy and calm. Went for a walk.") == "Went for a walk."
    assert entry("🌙 A dream") == "A dream" and entry("Good thing: soup") == "Good thing: soup"
    assert name_of("[[The Book of Elsewhere by X & Y (2024)|shown]]") == "The Book of Elsewhere by X & Y"
    assert properties("---\nA: one\nB: [x, \"y z\"]\nC:\n- top\nD: []\nE: '[[L]]'\n---\n") == {
        "a": ["one"], "b": ["x", "y z"], "c": ["top"], "d": [], "e": ["[[L]]"]}
    assert properties("---\r\nNotes:\r\n  - >-\r\n    one\r\n    two\r\nDate: 1\r\n---\r\n")["notes"] == ["one two"]
    assert properties('---\nNotes:\n  - "one\n    two"\nDate: 1\n---\n') == {"notes": ["one two"], "date": ["1"]}
    long = "word " * 60
    assert cut("short") == "short" and len(cut(long)) <= CUT + 1 and cut(long).endswith("word…")


def test_the_week_in_order_with_the_steps_once(tmp_path):
    from media_manager.story import read_week

    _write(tmp_path, "2026-12-22", "---\nSteps: 300\nActivities:\n  - 👥 friends\n---\n")
    _write(tmp_path, "2026-12-21", NOTE)
    _write(tmp_path, "2026-12-23", "---\nSteps: 12\nActivities:\n  - 🧹 chores\n---\n")  # nothing to show
    _write(tmp_path, "2026-12-27", NOTE)  # next week
    days = read_week(tmp_path, date(2026, 12, 20), date(2026, 12, 26))
    assert [d.day.day for d in days] == [21, 22]
    assert days[0].did[-1] == "9,514 steps, most this week" and days[1].did == ["Friends"]
    assert read_week(None, date(2026, 12, 20), date(2026, 12, 26)) == []


def test_the_story_tab(tmp_path):
    QApplication.instance() or QApplication([])
    from media_manager import card_library
    from media_manager.app import build_window
    from media_manager.story import Tag, Words
    from tests.shell.test_card_library import _vault
    from tests.shell.test_window import _music_folders, _wait

    _music_folders(tmp_path)
    vault, _cards = _vault(tmp_path)
    long = "What a day. " * 30
    title = "A Very Long Title That Would Never Fit In The Panel However Wide The User Made It, Part One Of Many"
    notes = [_write(vault, "2026-12-21", NOTE), _write(
        vault, "2026-12-24", f"---\nNotes:\n  - {long}\nRelated:\n  - \"[[{title}]]\"\n---\n")]
    before = [(n.read_bytes(), n.stat().st_mtime_ns) for n in notes]
    pl = tmp_path / "Project Life"
    pl.mkdir()
    for name, day in (("a.jpg", 21), ("b.jpg", 2)):
        im = Image.new("RGB", (30, 40), "white")
        exif = im.getexif()
        exif.get_ifd(0x8769)[0x9003] = datetime(2026, 12, day, 10).strftime("%Y:%m:%d %H:%M:%S")
        im.save(pl / name, exif=exif)
    win = build_window()
    win.resize(1500, 900)
    win.show()
    _wait(lambda: False, 0.5)
    win.media.obsidian_vault = str(vault)
    win.media.print_folder = str(pl)
    win.show_kind("photos")
    photos, story = win.photos, win.story
    photos.open_folder(str(pl))
    assert _wait(lambda: len(photos.model.items) == 2 and all(i.meta is not None for i in photos.model.items), 10)
    path = str(pl / "a.jpg")
    photos.grid.select_paths([path], current=path)
    _wait(lambda: False, 0.5)
    widths = []
    for page in (0, 1):
        win.show_side(page)
        _wait(lambda: False, 0.2)
        widths.append(win.details_dock.width())
    win.side_switch.buttons[2].click()
    assert win.side.currentWidget() is story and win.media.details_page == "story"
    assert _wait(lambda: story.days is not None and len(story.days) == 2)
    _wait(lambda: False, 0.3)
    widths.append(win.details_dock.width())
    assert len(set(widths)) == 1  # the user's rule: the panel never changes its width
    inside = story.scroll.viewport().width()
    assert story.scroll.widget().minimumSizeHint().width() <= inside
    tags = story.findChildren(Tag)
    assert all(t.mapTo(story.scroll.widget(), t.rect().topRight()).x() < inside for t in tags)
    cut = next(t for t in tags if t.full == title)
    assert cut.text().endswith("…") and cut.toolTip() == title
    assert not story.findChildren(QPushButton) and not story.findChildren(QCheckBox)  # it only shows
    words = next(w for w in story.findChildren(Words) if w.short != w.whole)
    assert ">more</a>" in words.text()
    words.linkActivated.emit("#")
    assert ">less</a>" in words.text() and "What a day. " * 20 in words.text()
    story.refresh()  # nothing new: the opened entry stays open
    _wait(lambda: False, 0.3)
    assert ">less</a>" in words.text()
    path = str(pl / "b.jpg")  # another photo: its week
    photos.grid.select_paths([path], current=path)
    assert _wait(lambda: story.week is not None and story.week[2] <= date(2026, 12, 2) <= story.week[3])
    assert story.days == []
    # Card library: Details | Filter, no Story; back to Story after it
    lib = win.card_library
    win.fill()
    win._clicked(win._item("photos", card_library.LIBRARY))
    _wait(lambda: False, 0.3)
    assert win.side_switch.buttons[2].isHidden() and win.side.currentWidget() is lib.panel
    win.cards_side(False)
    assert not win.side_switch.buttons[2].isHidden() and win.side.currentWidget() is story
    assert [(n.read_bytes(), n.stat().st_mtime_ns) for n in notes] == before
    win.close()
