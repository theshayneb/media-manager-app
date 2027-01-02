import os
from datetime import date, datetime
from pathlib import Path

import pytest
from PIL import Image

from media_manager import layouts, print_size
from media_manager.photo_edit import Adjustments, Turn
from photo_manager.core.exiftool import ExifTool, find_exiftool


def test_sizes_are_the_affinity_macros_and_the_border_is_even():
    assert [(s.name, s.width, s.height) for s in print_size.SIZES] == [
        ("3x4", 1782, 2340), ("6x4", 3520, 2340), ("3x8", 1782, 4680), ("6x8", 3520, 4723), ("2x2", 1170, 1170),
        ("4x4", 2340, 2340)]
    for size in print_size.SIZES:
        w, h = size.photo_part(border=True)
        assert (size.width - w) == (size.height - h) == 2 * print_size.BORDER  # the same all round
        assert size.photo_part(border=False) == (size.width, size.height)  # never bigger with or without


def test_print_copy(tmp_path):
    src = tmp_path / "IMG_2041.jpg"
    Image.new("RGB", (4000, 3000), (40, 90, 160)).save(src, quality=95)
    out = tmp_path / "Project Life"
    size = print_size.BY_NAME["3x4"]
    w, h = size.photo_part(True)
    box = (100, 0, 100 + 3000 * w / h, 3000)
    first = print_size.save_print(str(src), Adjustments(), Turn(), box, size, True, str(out))
    assert Path(first).name == "IMG_2041 - 3x4 Border.jpg"
    with Image.open(first) as im:
        assert im.size == (1782, 2340) and round(im.info["dpi"][0]) == 600
        assert min(im.getpixel((10, 10))) > 245  # the white border
        assert im.getpixel((891, 1170))[2] > 120  # the photo inside
    second = print_size.save_print(str(src), Adjustments(), Turn(), box, size, True, str(out))
    assert Path(second).name == "IMG_2041 - 3x4 Border (2).jpg"
    plain = print_size.save_print(str(src), Adjustments(), Turn().rotated(), (0, 0, 3000, 4000),
                                  print_size.BY_NAME["6x8"], False, str(out))
    with Image.open(plain) as im:
        assert Path(plain).name == "IMG_2041 - 6x8 No.jpg" and im.size == (3520, 4723)
        assert im.getpixel((5, 5))[2] > 120  # no border
    # December Daily's square pockets
    small = print_size.save_print(str(src), Adjustments(), Turn(), (500, 0, 3500, 3000), print_size.BY_NAME["2x2"],
                                  True, str(out))
    with Image.open(small) as im:
        assert Path(small).name == "IMG_2041 - 2x2 Border.jpg" and im.size == (1170, 1170)
        assert min(im.getpixel((10, 10))) > 245 and im.getpixel((585, 585))[2] > 120
    big = print_size.save_print(str(src), Adjustments(), Turn(), (500, 0, 3500, 3000), print_size.BY_NAME["4x4"],
                                False, str(out))
    with Image.open(big) as im:
        assert Path(big).name == "IMG_2041 - 4x4 No.jpg" and im.size == (2340, 2340)
        assert im.getpixel((5, 5))[2] > 120


def test_print_copy_keeps_the_date_and_600_dpi(tmp_path):
    if not find_exiftool():
        pytest.skip("needs ExifTool")
    src = tmp_path / "IMG_1.jpg"
    Image.new("RGB", (800, 600), (128, 128, 128)).save(src, dpi=(72, 72))
    with ExifTool(find_exiftool()) as et:
        et.write(str(src), ["-AllDates=2026:11:17 10:00:00"])
        out = print_size.save_print(str(src), Adjustments(), Turn(), (0, 0, 600, 600),
                                    print_size.BY_NAME["6x4"], True, str(tmp_path / "out"), et)
        [data] = et.read([out], ["-EXIF:DateTimeOriginal", "-EXIF:XResolution"])
    assert str(data.get("EXIF:DateTimeOriginal")).startswith("2026:11:17")
    assert float(data.get("EXIF:XResolution")) == 600
    assert layouts.date_taken(out).date() == date(2026, 11, 17)


def test_the_three_layouts_are_read_from_their_pictures():
    found = {lay.name: lay for lay in layouts.load_layouts("")}
    assert found["Two 3x4 and a 6x4"].summary() == "2 tall · 1 wide"
    assert found["Four 3x4"].summary() == "4 tall"
    assert found["Two 6x4"].summary() == "2 wide"


def test_a_layout_in_the_folder_replaces_the_same_built_in_one(tmp_path):
    (tmp_path / "PL My four.jpg").write_bytes((layouts.BUILT_IN / "Four 3x4.jpg").read_bytes())
    (tmp_path / "notes.txt").write_text("not a picture")
    names = [lay.name for lay in layouts.load_layouts(str(tmp_path))]
    assert names[0] == "PL My four" and "Four 3x4" not in names and len(names) == 3


def test_week_prints_and_fit(tmp_path):
    def shot(name, size, taken):
        im = Image.new("RGB", size, "white")
        exif = im.getexif()
        if taken:
            exif.get_ifd(0x8769)[0x9003] = taken
        im.save(tmp_path / name, exif=exif)

    shot("a - 3x4 Border.jpg", (30, 40), "2026:11:16 09:00:00")   # Monday
    shot("b - 3x4 No.jpg", (30, 40), "2026:11:21 20:00:00")       # Saturday
    shot("c - 6x4 No.jpg", (60, 40), "2026:11:18 12:00:00")
    shot("d - 3x4 No.jpg", (30, 40), "2026:11:24 12:00:00")       # next week
    shot("e - 3x4 No.jpg", (30, 40), None)
    start = layouts.week_of(date(2026, 11, 18), "sunday")
    assert start == date(2026, 11, 15)
    week = layouts.week_prints(str(tmp_path), start)
    assert (week.tall, week.wide, week.undated) == (2, 1, 1)
    found = {lay.name: lay for lay in layouts.load_layouts("")}
    assert layouts.fit(found["Two 3x4 and a 6x4"], week) == (True, "✓ fits this week")
    assert layouts.fit(found["Four 3x4"], week) == (False, "needs 2 more tall")
    assert layouts.fit(found["Two 6x4"], week)[0] is False
    # A labelled photo is for its label's album, not regular Project Life (the user's rule)
    week = layouts.week_prints(str(tmp_path), start, skip=lambda p: p.endswith("c - 6x4 No.jpg"))
    assert (week.tall, week.wide) == (2, 0) and "c - 6x4 No.jpg" not in week.names


def test_print_size_in_the_edit_view(tmp_path):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from media_manager.edit_view import EditView

    pic = tmp_path / "a.jpg"
    Image.new("RGB", (400, 300), (120, 120, 120)).save(pic)
    view = EditView()
    view.resize(900, 700)
    view.load(str(pic))
    asked = []
    view.print_requested.connect(lambda *a: asked.append(a))
    view.start_print()
    assert view.printing and view.print_bar.isVisibleTo(view) and not view.crop_bar.isVisibleTo(view)
    box = view.cropper.box
    assert abs(box.width() / box.height() - print_size.BY_NAME["3x4"].ratio(True)) < 0.01
    w, h = view.cropper.full_size
    assert abs(box.height() - h) < 0.01 and abs(box.center().x() - w / 2) < 0.01  # as big as it goes (tall on wide)
    assert [b.text() for b in view.size_buttons.values()] == ["3x4 (tall)", "6x4 (wide)", "3x8 (tall)", "6x8 (tall)",
                                                                 "2x2 (square)", "4x4 (square)"]
    view.size_buttons["6x4"].click()  # 6x4 (wide)
    view.print_border.setChecked(False)
    box = view.cropper.box
    assert abs(box.width() / box.height() - 3520 / 2340) < 0.01
    assert abs(box.width() - w) < 0.01 or abs(box.height() - h) < 0.01  # biggest again for the new shape
    assert "3520 × 2340 px" in view.print_info.text()
    view.apply_print()
    assert asked and asked[0][2:] == ("6x4", False, "") and not view.printing


def test_print_size_free(tmp_path):
    """0.7.170 (the user's request): Free, a size typed in inches, otherwise as the buttons."""
    from types import SimpleNamespace

    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from media_manager.edit_view import EditView

    pic = tmp_path / "a.jpg"
    Image.new("RGB", (400, 300), (120, 20, 20)).save(pic)
    saves = []
    media = SimpleNamespace(print_free=[1.5, 1], save=lambda: saves.append(1))
    view = EditView()
    view.resize(1200, 700)
    view.use_free(media)
    view.load(str(pic))
    asked = []
    view.print_requested.connect(lambda *a: asked.append(a))
    view.start_print()
    assert view.chosen_print().name == "3x4" and [b.text() for b in view.free_sides] == ["1.5", "1"]
    view.free_btn.click()
    assert view.chosen_print().name == "1.5x1"
    view.size_buttons["6x4"].click()
    width, height = view.free_sides
    height.selectAll()
    QTest.keyClicks(height, "1.5")  # typing chooses Free, and the frame takes the shape
    QTest.keyClick(height, Qt.Key.Key_Return)  # (only takes it: nothing saved yet)
    size, box = view.chosen_print(), view.cropper.box
    assert view.free_btn.isChecked() and not view.size_buttons["6x4"].isChecked() and not asked
    assert (size.name, size.width, size.height) == ("1.5x1.5", 900, 900) and abs(box.width() - box.height()) < 0.01
    view.apply_print()
    assert asked[0][2:4] == ("1.5x1.5", True) and media.print_free == [1.5, 1.5] and saves == [1]
    # A typed size with a button is the button's; limits
    assert print_size.by_name(print_size.free_name(2.0, 2.0)) is print_size.BY_NAME["2x2"]
    width.setValue(40)
    height.setValue(0)
    assert (width.value(), height.value()) == (12, 0.5)
    out = print_size.save_print(str(pic), view.adjustments(), view.turn, asked[0][1], print_size.by_name("1.5x1.5"),
                                True, str(tmp_path / "prints"))
    with Image.open(out) as im:
        assert im.size == (900, 900) and im.info["dpi"] == (600, 600) and im.getpixel((20, 20)) == (255, 255, 255)
    assert os.path.basename(out) == "a - 1.5x1.5 Border.jpg"


def test_details_and_layouts_are_one_panel_with_a_switch(tmp_path):
    """K (0.7.116, the user's approved mock-up): Details | Layouts is a switch at the panel's top (was two tabs at
    its bottom); the panel moves as one, and the switch is remembered."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from media_manager.app import build_window
    from media_manager.settings import MediaSettings
    from tests.shell.test_window import _music_folders, _wait

    _music_folders(tmp_path)
    win = build_window()
    win.show()
    win.show_kind("photos")
    assert win.side.currentWidget() is win.details_scroll and win.side_switch.current() == 0
    assert win.details_dock.titleBarWidget().isAncestorOf(win.side_switch)
    win.side_switch.buttons[1].click()
    assert win.side.currentWidget() is win.layouts_tab and win.layouts_shown()
    assert win.media.details_page == "layouts"
    win.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, win.details_dock)  # dragged: Layouts goes with it
    assert win.layouts_tab.window() is win and win.details_dock.isAncestorOf(win.layouts_tab)
    win.close()
    s = MediaSettings.load()
    s.last_kind = "photos"
    s.save()
    win = build_window()
    win.show()
    _wait(lambda: False, 0.3)
    assert win.side.currentWidget() is win.layouts_tab and win.side_switch.current() == 1
    win.show_kind("music")
    assert not win.layouts_shown()
    win.close()

def test_in_the_project_life_folder_the_selected_group_counts(tmp_path):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from media_manager.app import build_window
    from tests.shell.test_window import _music_folders, _wait

    _music_folders(tmp_path)
    pl = tmp_path / "Project Life"
    for sub in ("Week 1", "Week 2"):
        (pl / sub).mkdir(parents=True)
    for n in range(4):  # journaling cards and photos without a date
        Image.new("RGB", (30, 40)).save(pl / "Week 1" / f"card{n}.png")
    Image.new("RGB", (60, 40)).save(pl / "Week 2" / "wide.jpg")
    win = build_window()
    win.show()
    _wait(lambda: False, 0.5)
    win.media.print_folder = str(pl)
    win.show_kind("photos")
    photos = win.photos
    photos.open_folder(str(pl))
    photos.set_group("folder")
    card = str(pl / "Week 1" / "card0.png")
    photos.grid.select_paths([card], current=card)
    panel = win.layouts
    panel.refresh(force=True)
    assert _wait(lambda: panel.week is not None and panel.week.title == "Week 1")
    assert (panel.week.tall, panel.week.wide) == (4, 0)
    assert "Week 1" in panel.heading.text() and "4 tall" in panel.heading.text()
    four = next(lay for lay in panel.layouts if lay.name == "Four 3x4")
    assert layouts.fit(four, panel.week) == (True, "✓ fits")
    wide = str(pl / "Week 2" / "wide.jpg")
    photos.grid.select_paths([wide], current=wide)
    panel.refresh(force=True)
    assert _wait(lambda: panel.week.title == "Week 2" and panel.week.wide == 1)
    win.close()


def test_print_copy_goes_in_the_chosen_scrapbook_week(tmp_path):
    from datetime import datetime

    from photo_manager.ui.grid import album_week_dates

    week46 = album_week_dates(2026, 46)  # Sun Nov 15 - Sat Nov 21
    taken = datetime(2026, 11, 17, 9, 30)
    assert print_size.week_date(taken, *week46) == taken  # its own week: unchanged
    assert print_size.week_date(datetime(2026, 11, 10, 9, 30), *week46) == datetime(2026, 11, 17, 9, 30)  # +1 wk
    assert print_size.week_date(None, *week46) == datetime(2026, 11, 15, 12, 0)  # a card: noon, first day
    week1 = album_week_dates(2027, 1)  # Fri Jan 1 - Sat Jan 9
    assert print_size.week_date(datetime(2026, 12, 29, 8, 0), *week1) == datetime(2027, 1, 3, 8, 0)  # in Week 1
    # Without ExifTool too, the copy has the date (so the week groups find it).
    card = tmp_path / "card.png"
    Image.new("RGB", (300, 400), "white").save(card)
    out = print_size.save_print(str(card), Adjustments(), Turn(), (0, 0, 300, 394), print_size.BY_NAME["3x4"],
                                False, str(tmp_path / "pl"), None, print_size.week_date(None, *week46))
    assert layouts.date_taken(out) == datetime(2026, 11, 15, 12, 0)
    if find_exiftool():
        with ExifTool(find_exiftool()) as et:
            out = print_size.save_print(str(card), Adjustments(), Turn(), (0, 0, 300, 394),
                                        print_size.BY_NAME["3x4"], False, str(tmp_path / "pl"), et,
                                        datetime(2026, 11, 18, 12, 0))
        assert layouts.date_taken(out) == datetime(2026, 11, 18, 12, 0)


def test_print_size_week_list(tmp_path):
    from datetime import date

    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from media_manager.app import build_window
    from tests.shell.test_window import _music_folders, _wait

    _music_folders(tmp_path)
    pics = tmp_path / "pics"
    pics.mkdir()
    Image.new("RGB", (300, 400), "white").save(pics / "card.png")
    win = build_window()
    win.show()
    _wait(lambda: False, 0.5)
    win.show_kind("photos")
    win.photos.open_folder(str(pics))
    card = str(pics / "card.png")
    win.media.last_print_week = "2026-40"
    win.media.print_folder = str(tmp_path / "Project Life")  # (missing, it would ask where)
    (tmp_path / "Project Life").mkdir()
    win.edit.enter(card)
    win.edit.view.start_print()
    combo = win.edit.view.print_week
    assert combo.currentData() == "2026-40"  # a card: the week chosen last
    assert combo.count() >= 20 and combo.currentText().startswith("Week 40 · ")
    asked = []
    win.edit.view.print_requested.connect(lambda *a: asked.append(a))
    combo.setCurrentIndex(combo.currentIndex() + 1)
    win.edit.view.apply_print()
    assert asked[0][4] == "2026-41"
    win.photos.bg.wait(10000)
    _wait(lambda: False, 0.3)
    [out] = list((tmp_path / "Project Life").glob("*.jpg"))
    assert out.name == "card - 3x4 Border.jpg"
    assert layouts.date_taken(str(out)).date() == date(2026, 10, 11)  # Week 41: Sun Oct 11, noon
    assert win.media.last_print_week == "2026-41"

    # "Choose a date…": a calendar (here answered at once); that day is the copy's date taken.
    from PySide6.QtCore import QDate
    from PySide6.QtWidgets import QDialog

    from media_manager import date_choice

    def answer(box):  # type: ignore[no-untyped-def]
        box.calendar.setSelectedDate(QDate(2026, 3, 3))
        return QDialog.DialogCode.Accepted

    old = QDialog.exec
    QDialog.exec = answer
    try:
        win.edit.view.start_print()
        last = combo.count() - 1
        assert combo.itemData(last) == date_choice.PICK
        combo.setCurrentIndex(last)
        combo.activated.emit(last)
    finally:
        QDialog.exec = old
    assert combo.currentData() == "date:2026-03-03"
    win.edit.view.apply_print()
    win.photos.bg.wait(10000)
    _wait(lambda: False, 0.3)
    [second] = [p for p in (tmp_path / "Project Life").glob("*.jpg") if p != out]
    assert layouts.date_taken(str(second)) == datetime(2026, 3, 3, 12, 0)  # (a card: noon)
    assert win.media.last_print_week == "2026-41"  # (a chosen day isn't a week to remember)
    win.close()


def test_the_page_plan(tmp_path):
    plan = layouts.Plan(str(tmp_path))
    assert plan.left(2026, 1) == (None, False)
    plan.choose(2026, 1, "left", "Two 6x4")         # Week 1 starts the album: its left page is free
    plan.choose(2026, 46, "right", "Four 3x4")
    again = layouts.Plan(str(tmp_path))              # saved in the Project Life folder
    assert (tmp_path / "Layout plan.json").exists()
    assert again.left(2026, 1) == ("Two 6x4", False)
    assert again.left(2026, 47) == ("Four 3x4", True)  # the back of Week 46's right page: locked
    assert again.left(2027, 1) == (None, False)
    again.choose(2026, 46, "right", None)
    assert layouts.Plan(str(tmp_path)).left(2026, 47) == (None, False)


def test_spread_in_the_layouts_panel(tmp_path):
    from datetime import datetime

    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from media_manager.app import build_window
    from tests.shell.test_window import _music_folders, _wait

    _music_folders(tmp_path)
    pl = tmp_path / "Project Life"
    pl.mkdir()

    def card(name, size, when):
        im = Image.new("RGB", size, "white")
        exif = im.getexif()
        exif.get_ifd(0x8769)[0x9003] = when.strftime("%Y:%m:%d %H:%M:%S")
        im.save(pl / name, exif=exif)

    for n in range(4):
        card(f"w46-{n}.jpg", (30, 40), datetime(2026, 11, 16, 10))   # Week 46: 4 tall
    for n in range(6):
        card(f"w47-{n}.jpg", (30, 40), datetime(2026, 11, 23, 10))   # Week 47: 6 tall
    card("w47-wide.jpg", (60, 40), datetime(2026, 11, 24, 10))
    win = build_window()
    win.show()
    _wait(lambda: False, 0.5)
    win.media.print_folder = str(pl)
    win.show_kind("photos")
    photos, panel = win.photos, win.layouts
    win.show_side(1)  # (Layouts in front: its parts are shown)
    photos.open_folder(str(pl))
    photos.set_group("week")
    assert _wait(lambda: all(i.meta is not None for i in photos.model.items), 10)
    photos.set_group("week")

    def select(name):
        path = str(pl / name)
        photos.grid.select_paths([path], current=path)
        panel.refresh(force=True)
        _wait(lambda: not panel._busy and panel.week is not None and panel.week.names
              and name in panel.week.names, 5)

    select("w46-0.jpg")
    assert panel.album[1] == 46 and "Week 46" in panel.heading.text()
    # Album page (0.7.97, approved mock-up): Project Life's size, kept in the settings (it changes yearly)
    assert panel.page_box.currentData() == "6x8" and panel.page_what.text() == "Project Life"
    seen = []
    panel.focus_changed.connect(lambda size, *_a: seen.append(size))
    panel.set_page("8x8")
    assert panel.media.pl_page == "8x8" and panel.pl_page() == "8x8"
    assert _wait(lambda: "8x8" in seen) and panel.page_box.currentData() == "8x8"
    panel.set_page("6x8")
    assert _wait(lambda: seen[-1] == "6x8")
    four = next(i for i in range(panel.list.count())
                if panel.list.item(i).data(Qt.ItemDataRole.UserRole) == "Four 3x4")
    panel.list.itemDoubleClicked.emit(panel.list.item(four))       # this week's right page
    assert layouts.Plan(str(pl)).right(2026, 46) == "Four 3x4"
    assert "Four 3x4" in panel.right_text.text()

    select("w47-0.jpg")
    assert panel.album[1] == 47
    assert "<b>Four 3x4</b> 🔒" in panel.left_text.text() and not panel.left_clear.isVisible()
    assert panel.left_text.text().startswith("Left: <b>Four 3x4</b> 🔒") and "Week 46" not in panel.left_text.text()
    assert panel.left_pic.paths == [str(pl / f"w47-{n}.jpg") for n in range(4)]  # its pockets drawn filled
    # left page alone: 4 tall of the 6 tall + 1 wide (the user's approved mock-up: Planned green, Missing orange)
    assert "Planned: 6 tall, 1 wide" in panel.spread_verdict.text() and "Missing" not in panel.spread_verdict.text()
    # the week's print copies as thumbnails, in date order (the wide one is a day later)
    assert [os.path.basename(p) for p, _pix in panel.strip.pictures] == [f"w47-{n}.jpg" for n in range(6)] + \
        ["w47-wide.jpg"]
    assert panel.waiting.text() == "Waiting in Project Life (7)" and not panel.strip.isHidden()
    assert panel.strip.heightForWidth(1000) == 56 and panel.strip.heightForWidth(60) > 56 * 6  # wraps
    panel.choose("right", "Four 3x4")
    assert "Missing: 2 tall" in panel.spread_verdict.text()      # 8 tall needed, 6 there
    # Dragging prints between pockets (0.7.93, the user's approved mock-up): they swap, the order is kept.
    first = str(pl / "w47-0.jpg")
    assert panel.right_pic.paths[:2] == [str(pl / "w47-4.jpg"), str(pl / "w47-5.jpg")] and not panel.right_pic.paths[2]
    assert panel.left_pic.movable and panel.strip.movable and not panel.reset_btn.isVisibleTo(panel)
    assert panel.right_pic.shape_of(first) == "tall" and panel.right_pic.shape_of(str(pl / "w47-wide.jpg")) == "wide"
    panel.right_pic.dropped.emit(first, 0)
    assert panel.right_pic.paths[0] == first and panel.left_pic.paths[0] == str(pl / "w47-4.jpg")  # swapped
    assert layouts.Plan(str(pl)).placed(2026, 47)["1:0"] == "w47-0.jpg" and panel.reset_btn.isVisibleTo(panel)
    panel.drop_print(1, 2, first)  # into an empty pocket: moves there, its old pocket takes nothing
    assert panel.right_pic.paths[2] == first and panel.right_pic.paths[0] is None
    panel.drop_print(1, 0, str(pl / "w47-wide.jpg"))  # the wrong shape: nothing happens
    assert panel.right_pic.paths[0] is None
    select("w46-0.jpg")
    select("w47-0.jpg")  # kept for the week
    assert panel.right_pic.paths[2] == first and panel.reset_btn.isVisibleTo(panel)
    panel.reset_btn.click()  # back to date order
    assert panel.left_pic.paths[0] == first and layouts.Plan(str(pl)).placed(2026, 47) == {}
    assert not panel.reset_btn.isVisibleTo(panel)
    panel.drop_print(1, 0, first)
    panel.choose("right", "Four 3x4")  # another page: other pockets, the order goes
    assert layouts.Plan(str(pl)).placed(2026, 47) == {} and panel.left_pic.paths[0] == first
    panel.strip.opened(str(pl / "w47-wide.jpg"))                  # double-click: selected in the grid
    assert photos.grid.current_path() == str(pl / "w47-wide.jpg")
    panel.choose("right", None)
    texts = {panel.list.item(i).data(Qt.ItemDataRole.UserRole): panel.list.item(i).text()
             for i in range(panel.list.count())}
    assert "with the left page: needs 2 more tall" in texts["Four 3x4"]   # 8 tall needed, 6 there
    assert "with the left page: ✓ fits" in texts["Two 3x4 and a 6x4"]      # 6 tall + 1 wide
    win.close()


def test_crop_box_nudges_and_finds_the_middle(tmp_path):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from media_manager.edit_view import EditView

    pic = tmp_path / "a.jpg"
    Image.new("RGB", (400, 300), (120, 120, 120)).save(pic)
    view = EditView()
    view.resize(900, 700)
    view.show()
    view.load(str(pic))
    view.start_print()
    cropper = view.cropper
    assert cropper.centred() == (True, True)  # starts in the middle
    left = cropper.box.left()
    QTest.keyClick(view, Qt.Key.Key_Right, Qt.KeyboardModifier.ShiftModifier)
    assert cropper.box.left() > left and cropper.centred() == (False, True)
    for _ in range(3):
        QTest.keyClick(view, Qt.Key.Key_Left, Qt.KeyboardModifier.ShiftModifier)
    assert cropper.centred()[0] or cropper.box.left() < left  # it stopped at the middle on the way
    while cropper.box.center().x() < 200 - 0.75 and cropper.box.left() > 0:  # past it: back to the middle
        QTest.keyClick(view, Qt.Key.Key_Right)
        if cropper.centred()[0]:
            break
    assert cropper.centred()[0]
    assert view.printing  # the arrows didn't go to the next photo
    view.close()


def test_open_sends_every_selected_file(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from media_manager.app import build_window
    from tests.shell.test_window import _music_folders, _wait

    _music_folders(tmp_path)
    pics = tmp_path / "pics"
    pics.mkdir()
    for n in range(3):
        Image.new("RGB", (8, 8)).save(pics / f"{n}.jpg")
    opened = []
    monkeypatch.setattr("PySide6.QtGui.QDesktopServices.openUrl", lambda url: opened.append(url.toLocalFile()))
    win = build_window()
    win.show()
    _wait(lambda: False, 0.5)
    photos = win.photos
    photos.open_folder(str(pics))
    photos.grid.select_paths([str(pics / "0.jpg"), str(pics / "2.jpg")], current=str(pics / "2.jpg"))
    from PySide6.QtGui import QAction

    action = next(a for a in photos.findChildren(QAction) if a.text() == "Open" and a.shortcuts())
    assert [s.toString() for s in action.shortcuts()] == ["Ctrl+O", "Shift+X"]
    action.trigger()
    assert sorted(os.path.normpath(p) for p in opened) == [str(pics / "0.jpg"), str(pics / "2.jpg")]
    win.close()


def make_psd(path, width, height, layers):
    """A bare Photoshop file with named layers (left, top, right, bottom): enough for the layer reader."""
    import struct

    records = b""
    for name, (left, top, right, bottom), text in layers:
        raw = name.encode("latin-1", "replace")[:255]
        pascal = bytes([len(raw)]) + raw
        pascal += b"\0" * (-len(pascal) % 4)
        luni_text = name.encode("utf-16-be")
        luni = struct.pack(">I", len(name)) + luni_text
        luni += b"\0" * (len(luni) % 2)
        extra = struct.pack(">I", 0) + struct.pack(">I", 0) + pascal
        extra += b"8BIMluni" + struct.pack(">I", len(luni)) + luni
        if text:
            extra += b"8BIMTySh" + struct.pack(">I", 2) + b"\0\0"
        records += struct.pack(">iiiiH", top, left, bottom, right, 0) + b"8BIMnorm" + bytes([255, 0, 0, 0])
        records += struct.pack(">I", len(extra)) + extra
    info = struct.pack(">h", len(layers)) + records
    info = struct.pack(">I", len(info)) + info
    header = b"8BPS" + struct.pack(">H", 1) + b"\0" * 6 + struct.pack(">HIIHH", 3, height, width, 8, 3)
    data = header + struct.pack(">I", 0) + struct.pack(">I", 0) + struct.pack(">I", len(info)) + info
    path.write_bytes(data)


def test_psd_photo_spots_and_the_two_tabs(tmp_path):
    assert [layouts.size_group(n) for n in ("3x4 - ESD - Day of Thanks 1", "6x4 - PP - Photo Templates 21",
                                           "3x8 - IACB - Comfort & Joy 2", "4x4 - FDD DD 1", "6x8 - PP - Dec Faves",
                                           "6x12 - Big", "Brooklyn")] == [
        "3x4", "6x4", "3x8", "4x4", "6x8", "6x12", "Other"]
    assert layouts.is_layout(Path("PL 3x4.jpg")) and not layouts.is_layout(Path("PL 3x4.psd"))
    assert not layouts.is_layout(Path("3x4 - Card.jpg"))
    card = tmp_path / "3x4 - Card.psd"
    make_psd(card, 900, 1200, [("Background", (0, 0, 900, 1200), False), ("clip photo", (192, 169, 708, 721), False),
                               ("Photo caption", (100, 800, 800, 900), True), ("tiny photo", (0, 0, 10, 10), False)])
    page = tmp_path / "6x8 - Page.psd"
    make_psd(page, 1800, 2400, [("Background", (0, 0, 1800, 2400), False), ("1-PHOTO", (100, 100, 800, 1100), False),
                                ("2-PHOTO", (900, 100, 1700, 700), False)])
    (tmp_path / "PL Mine.jpg").write_bytes((layouts.BUILT_IN / "Two 6x4.jpg").read_bytes())
    (tmp_path / "Brooklyn.png").write_bytes((layouts.BUILT_IN / "Two 6x4.jpg").read_bytes())
    assert [s.shape for s in layouts.psd_spots(str(card))] == ["square"]  # not the text layer, not the tiny one
    # 0.7.161 (the user's templates): layers named "clipping mask" are photo spots too
    waves = tmp_path / "waves.psd"
    make_psd(waves, 1800, 1200, [("Background", (0, 0, 1800, 1200), False), ("Rectangle 1 clipping mask",
                                 (100, 100, 800, 1100), False), ("Clipping Mask copy", (1000, 100, 1700, 1100), False),
                                 ("clipping mask tiny", (0, 0, 10, 10), False)])
    assert [s.shape for s in layouts.psd_spots(str(waves))] == ["tall", "tall"]
    waves.unlink()
    (tmp_path / "3x4 - card.png").write_bytes((layouts.BUILT_IN / "Two 6x4.jpg").read_bytes())  # the PSD's PNG
    (tmp_path / "PNG").mkdir()  # and the pack's PNG folder: the same picture again
    (tmp_path / "PNG" / "3x4 - Card.png").write_bytes((layouts.BUILT_IN / "Two 6x4.jpg").read_bytes())
    groups = layouts.load_templates(str(tmp_path))
    assert list(groups) == ["3x4", "6x8", "Other"]  # in the size order; Other last; no Layouts among them
    assert [t.path for t in groups["3x4"]] == [str(card)]  # a PNG with the PSD's name isn't listed twice
    assert groups["3x4"][0].summary() == "1 photo spot: square"
    assert groups["6x8"][0].summary() == "2 photo spots: 1 tall, 1 wide"
    names = [lay.name for lay in layouts.load_layouts(str(tmp_path))]
    assert names[0] == "PL Mine" and "6x8 - Page" not in names  # Layouts: only the PL JPGs (and built-ins)


def test_photo_templates_follow_the_folder(tmp_path):
    from PySide6.QtWidgets import QApplication

    from media_manager.layouts_panel import OPEN

    QApplication.instance() or QApplication([])
    from media_manager.app import build_window
    from tests.shell.test_window import _music_folders, _wait

    _music_folders(tmp_path)
    templates = tmp_path / "Digital Templates"
    templates.mkdir()
    Image.new("RGB", (90, 120), "white").save(templates / "3x4 - Card.png")
    win = build_window()
    win.media.layouts_folder = str(templates)
    win.show()
    _wait(lambda: False, 0.5)
    win.show_kind("photos")
    assert win.side.indexOf(win.layouts_tab) == 1  # (one tab since 0.7.84; behind the switch since 0.7.116)
    win.show_side(1)
    win.load_templates()
    panel = win.templates

    def texts():
        return [panel.list.item(i).text() for i in range(panel.list.count())]

    assert _wait(lambda: texts() == ["3x4"], 5)  # folded: not the album page's size (6x8)
    panel.list.itemClicked.emit(panel.list.item(0))  # open it
    assert texts() == ["3x4", "3x4 - Card\nPNG"] and panel.list.item(0).data(OPEN)
    panel.bg.wait(5000)  # its thumbnail made
    _wait(lambda: False, 0.2)
    (templates / "3x4 - Card.png").rename(templates / "4x4 - Card.png")  # renamed: it moves groups by itself
    assert _wait(lambda: texts() == ["4x4"], 10)
    panel.list.itemClicked.emit(panel.list.item(0))
    assert texts() == ["4x4", "4x4 - Card\nPNG"]
    panel.list.itemClicked.emit(panel.list.item(0))  # fold it again
    assert texts() == ["4x4"]
    win.close()


def test_closing_doesnt_wait_for_slow_reading(tmp_path):
    """0.6.12 stayed open (frozen on the screen) while a template in OneDrive was still being read."""
    import threading
    import time

    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from media_manager.app import build_window
    from tests.shell.test_window import _music_folders, _wait

    _music_folders(tmp_path)
    win = build_window()
    win.show()
    _wait(lambda: False, 0.5)
    release = threading.Event()
    for bg in (win.templates_bg, win.templates.bg, win.layouts.bg, win.watch_bg):
        bg.run(lambda: release.wait(30))  # a file that takes "forever" to read
    started = time.time()
    win.close()
    assert time.time() - started < 5
    release.set()


def test_psd_layers_reads_only_the_layer_list(tmp_path, monkeypatch):
    psd = tmp_path / "3x4 - Card.psd"
    make_psd(psd, 900, 1200, [("clip photo", (192, 169, 708, 721), False)])
    with open(psd, "ab") as f:
        f.write(b"\0" * 5_000_000)  # the pictures (never read)
    read = []
    real_open = open

    def counting_open(path, mode="r", *a, **k):  # type: ignore[no-untyped-def]
        f = real_open(path, mode, *a, **k)
        if str(path) == str(psd):
            original = f.read
            f.read = lambda n=-1: (read.append(n), original(n))[1]
        return f

    monkeypatch.setattr("builtins.open", counting_open)
    assert [s.shape for s in layouts.psd_spots(str(psd))] == ["square"]
    assert -1 not in read and sum(read) < 10_000


def test_assign_keeps_the_dragged_places():
    four = layouts.Layout("Four", "", [layouts.Pocket(x, y, 0.5, 0.5, "tall") for x in (0, .5) for y in (0, .5)])
    week = layouts.Week(None, paths=("/a.jpg", "/b.jpg", "/c.jpg", "/w.jpg"), shapes=("tall", "tall", "tall", "wide"))
    assert layouts.assign([four], week) == [["/a.jpg", "/b.jpg", "/c.jpg", None]]
    assert layouts.assign([four], week, {"0:3": "a.jpg"}) == [["/b.jpg", "/c.jpg", None, "/a.jpg"]]
    # A name not this week's, a wrong shape, a pocket that isn't there: left out, the rest by date.
    assert layouts.assign([four], week, {"0:0": "gone.jpg", "0:1": "w.jpg", "3:0": "a.jpg", "x": "b.jpg"}) == \
        [["/a.jpg", "/b.jpg", "/c.jpg", None]]
    filled = layouts.assign([four], week, {"0:3": "a.jpg"})
    assert layouts.placed_of(filled) == {"0:0": "b.jpg", "0:1": "c.jpg", "0:3": "a.jpg"}
