import os
from datetime import datetime
from pathlib import Path

import pytest
from PIL import Image

from media_manager import print_sheet
from media_manager.print_sheet import MARGIN, Piece, arrange, crop_marks, render
from photo_manager.core.exiftool import ExifTool, find_exiftool

SIZES = {"3x4": (1782, 2340), "6x4": (3520, 2340), "3x8": (1782, 4680), "6x8": (3520, 4723)}


def pieces(*names):
    return [Piece(f"{n}-{i}", *SIZES[n]) for i, n in enumerate(names)]


def check(sheet):
    """Inside the paper with the margin, centred, nothing overlapping, sizes unchanged."""
    w, h = sheet.size
    xs = [p.x for p in sheet.placed] + [p.x + p.w for p in sheet.placed]
    ys = [p.y for p in sheet.placed] + [p.y + p.h for p in sheet.placed]
    assert min(xs) >= MARGIN and min(ys) >= MARGIN and max(xs) <= w - MARGIN and max(ys) <= h - MARGIN
    assert abs(min(xs) - (w - max(xs))) <= 1 and abs(min(ys) - (h - max(ys))) <= 1  # centred
    for a in sheet.placed:
        assert sorted((a.w, a.h)) == sorted((a.piece.width, a.piece.height))  # never resized
        for b in sheet.placed:
            if a is not b:
                assert a.x + a.w <= b.x or b.x + b.w <= a.x or a.y + a.h <= b.y or b.y + b.h <= a.y


@pytest.mark.parametrize("names,placed", [
    (["3x4"] * 6, 6), (["3x4"] * 8, 6), (["6x4"] * 3, 2), (["6x4", "3x4", "3x4"], 3),
    (["3x8", "3x4", "3x4", "6x4"], 3), (["3x4"] * 4 + ["6x4"], 4), (["6x8", "3x4", "3x4"], 1),
])
def test_the_first_sheet_is_as_full_as_a_cuttable_grid_allows(names, placed):
    result, too_big = arrange(pieces(*names))
    assert not too_big and len(result[0].placed) == placed
    assert sum(len(s.placed) for s in result) == len(names)
    for sheet in result:
        check(sheet)
        assert not print_sheet.cuts_cross_a_photo(sheet)


def test_every_cut_goes_all_the_way_across_with_marks_at_both_ends():
    [sheet, *_rest], _ = arrange(pieces("6x4", "3x4", "3x4"))
    assert not print_sheet.cuts_cross_a_photo(sheet)
    edges = {(p.x + p.w, p.y) for p in sheet.placed} | {(p.x, p.y + p.h) for p in sheet.placed}
    assert any((q.x, q.y) in edges for q in sheet.placed)  # touching, no gap
    marks = crop_marks(sheet)
    left = min(p.x for p in sheet.placed)
    right = max(p.x + p.w for p in sheet.placed)
    top = min(p.y for p in sheet.placed)
    bottom = max(p.y + p.h for p in sheet.placed)
    for x in {p.x for p in sheet.placed} | {p.x + p.w for p in sheet.placed}:  # each column line: above and below
        assert any(m[0] == m[2] == x and m[1] < top for m in marks)
        assert any(m[0] == m[2] == x and m[3] > bottom for m in marks)
    for y in {p.y for p in sheet.placed} | {p.y + p.h for p in sheet.placed}:  # each row line: left and right
        assert any(m[1] == m[3] == y and m[0] < left for m in marks)
        assert any(m[1] == m[3] == y and m[2] > right for m in marks)
    _marks_stay_off_the_pictures(sheet, marks)
    # Every corner, outside ones too, has a full cross: each piece keeps marks whichever cut comes first.
    corners = [(x, y) for x in {p.x for p in sheet.placed} | {p.x + p.w for p in sheet.placed}
               for y in {p.y for p in sheet.placed} | {p.y + p.h for p in sheet.placed}]
    assert any(left < x < right and top < y < bottom for x, y in corners)
    for x, y in corners:
        ends = [m for m in marks if (x, y) in ((m[0], m[1]), (m[2], m[3]))
                and 0 not in m and m[2] != sheet.size[0] and m[3] != sheet.size[1]]  # (not the lines to the edges)
        assert len(ends) == 4
    # … and every cut's line runs on out to the paper's edges (the cutter is lined up on them)
    w, h = sheet.size
    for x in {p.x for p in sheet.placed} | {p.x + p.w for p in sheet.placed}:
        assert (x, 0, x, top) in marks and (x, bottom, x, h) in marks
    for y in {p.y for p in sheet.placed} | {p.y + p.h for p in sheet.placed}:
        assert (0, y, left, y) in marks and (right, y, w, y) in marks
    # The user's example: a tall 6x4 beside two stacked ones isn't allowed (a cut would go through it).
    from media_manager.print_sheet import Placed, Sheet

    bad = Sheet(False, [Placed(Piece("a", 2340, 3520), 0, 500, False),
                        Placed(Piece("b", 3520, 2340), 2340, 0, False),
                        Placed(Piece("c", 3520, 2340), 2340, 2340, False)])
    assert print_sheet.cuts_cross_a_photo(bad)


def _marks_stay_off_the_pictures(sheet, marks):
    """No mark goes into a photo (at most along its edge), and all are on the paper."""
    w, h = sheet.size
    for x0, y0, x1, y1 in marks:
        assert 0 <= x0 <= x1 <= w and 0 <= y0 <= y1 <= h
        for p in sheet.placed:
            assert not (p.x < x0 < p.x + p.w and p.y < max(y0, p.y) < min(y1, p.y + p.h) and x0 == x1)
            assert not (p.y < y0 < p.y + p.h and p.x < max(x0, p.x) < min(x1, p.x + p.w) and y0 == y1)
            assert not (p.x < x0 < p.x + p.w and p.y < y0 < p.y + p.h)


def test_marks_on_every_arrangement_stay_off_the_pictures():
    for names in (("3x4", "3x4", "3x4", "6x4", "3x8"), ("6x4", "6x4", "3x4", "3x4", "3x4"), ("6x8", "3x4"),
                  ("3x4",) * 6, ("6x4", "3x8", "3x4")):
        [sheet, *_rest], _ = arrange(pieces(*names))
        _marks_stay_off_the_pictures(sheet, crop_marks(sheet))
        assert len(crop_marks(sheet)) >= 8


def test_too_big_for_the_paper():
    _sheets, too_big = arrange([Piece("poster", 6000, 8000)])
    assert [p.path for p in too_big] == ["poster"]


def test_rendered_at_600_dpi_at_its_real_size(tmp_path):
    a = tmp_path / "a - 3x4 Border.jpg"
    Image.new("RGB", SIZES["3x4"], (200, 40, 40)).save(a, quality=95, dpi=(600, 600))
    b = tmp_path / "b - 6x4 No.jpg"
    Image.new("RGB", SIZES["6x4"], (40, 40, 200)).save(b, quality=95, dpi=(600, 600))
    [sheet], _ = arrange([print_sheet.piece_for(str(a)), print_sheet.piece_for(str(b)),
                          print_sheet.piece_for(str(a))])
    page = render(sheet)
    assert page.size in ((5100, 6600), (6600, 5100))  # 8.5 × 11 in at 600 DPI
    for p in sheet.placed:
        r, _g, bl = page.getpixel((p.x + p.w // 2, p.y + p.h // 2))
        assert (r > 150) == ("a - " in p.piece.path) and (bl > 150) == ("b - " in p.piece.path)

    left = min(p.x for p in sheet.placed)
    assert page.getpixel((left - 40, sheet.placed[0].y + 200)) == (255, 255, 255)  # white round them
    # Brighter: on the sheet only, each photo its own amount.
    sheet.placed[0].piece.brighter = 21
    p = sheet.placed[0]
    lighter = render(sheet).getpixel((p.x + p.w // 2, p.y + p.h // 2))
    assert sum(lighter) > sum(page.getpixel((p.x + p.w // 2, p.y + p.h // 2)))
    with Image.open(p.piece.path) as original:  # the print copy itself is unchanged
        assert abs(original.getpixel((5, 5))[0] - (200 if "a - " in p.piece.path else 40)) < 4
    out = print_sheet.save(sheet, str(tmp_path), print_sheet.sheet_name("Week 46", 1))
    assert Path(out).name == "Week 46 - Sheet 1.jpg" and print_sheet.is_sheet(out)
    assert not print_sheet.is_sheet(str(a))
    weeks = ["Week 35", "Week 4", "Week 35", ""]  # the file is named after every week on the sheet, in order
    for placed, week in zip(sheet.placed, weeks * 4, strict=False):
        placed.piece.week = week
    named = print_sheet.sheet_name(print_sheet.sheet_weeks(sheet), 1)
    assert named == ("Week 4, Week 35 - Sheet 1.jpg" if len(sheet.placed) > 1 else "Week 35 - Sheet 1.jpg")
    assert print_sheet.is_sheet(named)
    with Image.open(out) as im:
        assert round(im.info["dpi"][0]) == 600


def test_print_sheet_window_prints_and_marks(tmp_path):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from PySide6.QtPrintSupport import QPrinter

    from media_manager.app import build_window
    from media_manager.print_sheet_window import PrintSheetWindow
    from tests.shell.test_window import _music_folders, _wait

    _music_folders(tmp_path)
    pl = tmp_path / "Project Life"
    pl.mkdir()
    paths = []
    for n in range(8):  # 6 fit on a sheet: 2 left over
        path = pl / f"IMG_{n} - 3x4 Border.jpg"
        im = Image.new("RGB", SIZES["3x4"], (100 + n * 20, 120, 140))
        exif = im.getexif()
        exif.get_ifd(0x8769)[0x9003] = datetime(2026, 11, 17, 10).strftime("%Y:%m:%d %H:%M:%S")
        im.save(path, quality=90, exif=exif, dpi=(600, 600))
        paths.append(str(path))
    win = build_window()
    win.media.print_folder = str(pl)
    win.show()
    _wait(lambda: False, 0.5)
    win.show_kind("photos")
    photos = win.photos
    photos.open_folder(str(pl))
    assert _wait(lambda: all(i.meta is not None for i in photos.model.items), 10)
    # Labels: a label view's name if there is one for it, else the label itself; none: the week.
    photos.model.item(paths[0]).meta.label = "Red"
    photos.model.item(paths[1]).meta.label = "Blue"
    win.media.photo_views = [{"id": "r", "name": "Mini album", "folder": str(pl), "label": "Red"}]
    sheet = PrintSheetWindow(photos, win.media, paths)
    # One printer while the app is open: Preferences chosen in the print dialog stay for the next print.
    printer = sheet._printer("Print sheet")
    assert sheet._printer("Colour check") is printer and printer.docName() == "Colour check"
    by_path = {p.path: p for p in sheet.pieces}
    assert by_path[paths[0]].label == "Mini album" and by_path[paths[1]].label == "Blue"
    assert by_path[paths[2]].label == "" and by_path[paths[2]].week.startswith("Week ")
    assert len(sheet.sheets) == 1 and len(sheet.sheets[0].placed) == 6  # one full sheet only
    assert len(sheet.leftover) == 2 and "2 waiting" in sheet.page_label.text()
    # 0.7.126 layout: decision buttons bottom right, Colours to check under Colour for printing, profile "None".
    from PySide6.QtWidgets import QPushButton
    order = [b.text() for b in sheet.foot.findChildren(QPushButton)]
    assert order == ["Close", "Save sheet", sheet.next_sheet_btn.text(), "Print…"]
    assert sheet.profile_box.itemText(0) == "None" and sheet.page_label.isHidden()
    cards = [sheet.side_layout.itemAt(i).widget() for i in range(sheet.side_layout.count())]
    titles = [c.header.text() for c in cards if c is not None and hasattr(c, "header")]
    assert titles == ["On this sheet", "Adjustments", "Colours to check", "Waiting"]
    on_sheet = [p.piece.path for p in sheet.sheets[0].placed]
    left = [p.path for p in sheet.leftover]
    # Picking a photo on the sheet colours its name in the list (and a name picks the photo).
    piece = sheet.sheets[0].placed[2].piece
    sheet.select(piece)
    assert sheet.names[id(piece)].styleSheet() and not sheet.names[id(sheet.sheets[0].placed[0].piece)].styleSheet()
    other = sheet.sheets[0].placed[0].piece
    sheet.names[id(other)].mousePressEvent(None)
    assert sheet.view.selected is other and sheet.names[id(other)].styleSheet()
    saved = sheet.save_sheets()
    assert [Path(p).name for p in saved] == ["Blue, Mini album, Week 46 - Sheet 1.jpg"]  # what's printed on it
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(str(tmp_path / "out.pdf"))
    printer.setResolution(600)
    printer.setFullPage(True)
    assert sheet.print_to(printer)
    assert (tmp_path / "out.pdf").stat().st_size > 1000
    # Next sheet: the 2 waiting photos on a new sheet, the printed ones gone.
    assert not sheet.next_sheet_btn.isHidden() and "2 waiting" in sheet.next_sheet_btn.text()
    sheet.next_sheet()
    assert sorted(p.piece.path for p in sheet.sheets[0].placed) == sorted(left) and not sheet.leftover
    assert sheet.next_sheet_btn.isHidden() and not any(p.path in on_sheet for p in sheet.pieces)
    if find_exiftool():
        photos.bg.wait(20000)
        _wait(lambda: False, 0.5)
        with ExifTool(find_exiftool()) as et:
            [data] = et.read([on_sheet[0]], ["-XMP-photoshop:Instructions"])
            [unprinted] = et.read([left[0]], ["-XMP-photoshop:Instructions"])
        assert str(data.get("XMP:Instructions", "")).startswith("Printed by Media Manager")
        assert not unprinted.get("XMP:Instructions")  # left over: no 🖨
        assert _wait(lambda: photos.model.item(on_sheet[0]).meta.printed, 10)  # the 🖨 in the grid
        assert not photos.model.item(left[0]).meta.printed
    sheet.close()
    win.close()


def test_colour_fix_changes_only_greys_and_browns():
    im = Image.new("RGB", (4, 1))
    grey, brown, blue, red = (128, 128, 128), (150, 105, 70), (40, 90, 200), (230, 40, 40)
    for x, colour in enumerate((grey, brown, blue, red)):
        im.putpixel((x, 0), colour)
    cooler = print_sheet.colour_fix(im, grey="B", brown="D")
    g = cooler.getpixel((0, 0))
    assert g[2] > g[0]  # grey: bluer (less warm)
    assert cooler.getpixel((1, 0)) == brown  # browns left as they are (D)
    assert cooler.getpixel((2, 0)) == blue and cooler.getpixel((3, 0)) == red  # other colours untouched
    warmer = print_sheet.colour_fix(im, grey="D", brown="F").getpixel((1, 0))
    assert warmer[2] < brown[2]  # brown: warmer
    assert print_sheet.colour_fix(im) is im  # D, D: nothing done


def test_colour_check_page():
    page = print_sheet.colour_check_page()
    assert page.size == (6600, 5100)  # landscape 11 × 8.5 in at 600 DPI
    column = (6600 - 800) // 7
    a = page.getpixel((400 + 60 + 100, 900))
    d = page.getpixel((400 + 3 * column + 60 + 100, 900))
    assert a[2] > a[0] and d[0] == d[1] == d[2]  # A cooler, D a true grey


def test_printer_profile(tmp_path):
    from PIL import ImageCms

    names = ["Canon iP8700 series PR1.icc", "Canon iP8700 series MP1.icc", "Canon iP8700 series GL1.icc",
             "sRGB Color Space Profile.icm", "Canon MG5700 series MP1.icc"]
    for name in names:
        (tmp_path / name).write_bytes(b"x")
    (tmp_path / "notes.txt").write_text("not a profile")
    profiles = print_sheet.printer_profiles(tmp_path)
    assert len(profiles) == 5
    assert print_sheet.suggested_profile(profiles).name == "Canon iP8700 series MP1.icc"  # the matte one
    assert print_sheet.suggested_profile([tmp_path / "Canon iP8700 series GL1.icc"]) is None
    # Canon's own files have code names ("CNBC4DB0.ICC"): the name written inside them is shown, and found.
    coded = [tmp_path / "CNBC4DB0.ICC", tmp_path / "CNBC4MB0.ICC"]
    for path, inside in zip(coded, ("Canon iP8700 series GL1", "Canon iP8700 series MP1"), strict=True):
        path.write_bytes(b"x")
        print_sheet._NAMES[str(path)] = inside  # (as ImageCms reads it from a real one)
    assert print_sheet.profile_name(coded[1]) == "Canon iP8700 series MP1"
    assert print_sheet.suggested_profile(coded) == coded[1]
    srgb_named = tmp_path / "named.icc"
    srgb_named.write_bytes(ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes())
    assert print_sheet.profile_name(srgb_named) == "sRGB built-in"  # (read from the file itself)
    assert print_sheet.profile_name(tmp_path / "notes.txt") == "notes"  # none inside: the file's name
    # A real profile: the colours converted (here sRGB to sRGB: nearly the same).
    srgb = tmp_path / "test-srgb.icc"
    srgb.write_bytes(ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes())
    im = Image.new("RGB", (4, 4), (120, 100, 80))
    out = print_sheet.to_printer(im, str(srgb))
    assert all(abs(a - b) <= 3 for a, b in zip(out.getpixel((1, 1)), (120, 100, 80), strict=True))
    assert print_sheet.to_printer(im, "") is im
    with pytest.raises(OSError):
        print_sheet.to_printer(im, str(tmp_path / "Canon iP8700 series PR1.icc"))  # not a real profile



def test_ctrl_p_opens_print_sheet(tmp_path, monkeypatch):
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from media_manager.app import build_window
    from tests.shell.test_window import _music_folders, _wait

    _music_folders(tmp_path)
    win = build_window()
    win.show()
    _wait(lambda: False, 0.3)
    action = next(a for a in win.photos.findChildren(QAction) if a.text() == "Print sheet")
    assert [k.toString() for k in action.shortcuts()] == ["Ctrl+P", "Shift+S"]
    opened = []
    win.photos.open_print_sheet = lambda: opened.append(True)
    action.trigger()
    assert opened
    win.close()


def test_print_sheet_opens_with_nothing_selected(tmp_path):
    """For the colour check (its own page): no photos needed."""
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from PySide6.QtPrintSupport import QPrinter

    from media_manager.app import build_window
    from media_manager.print_sheet_window import PrintSheetWindow
    from tests.shell.test_window import _music_folders, _wait

    _music_folders(tmp_path)
    win = build_window()
    win.show()
    _wait(lambda: False, 0.3)
    sheet = PrintSheetWindow(win.photos, win.media, [])
    assert not sheet.sheets and not sheet.print_btn.isEnabled()
    assert not sheet.check_btn.isEnabled()  # (nothing picked yet: greys and browns are picked like any colour)
    assert "Colour check" in sheet.note.text()
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(str(tmp_path / "check.pdf"))
    assert sheet.print_page(printer, print_sheet.colour_check_page(), landscape=True)
    assert (tmp_path / "check.pdf").stat().st_size > 1000
    sheet.close()
    win.close()


def test_colour_check_from_the_sheets_photos(tmp_path):
    grey_photo = tmp_path / "grey.jpg"
    im = Image.new("RGB", (900, 1200), (40, 90, 200))  # mostly blue, a grey corner
    im.paste((128, 128, 128), (0, 0, 450, 600))
    im.save(grey_photo)
    blue_photo = tmp_path / "blue.jpg"
    Image.new("RGB", (900, 1200), (40, 90, 200)).save(blue_photo)
    grey, brown = print_sheet.check_pieces(str(grey_photo), 200)
    assert grey is not None and brown is None  # its grey part; no brown in it
    g = grey.getpixel((20, 20))
    assert abs(g[0] - g[2]) < 8  # a grey
    page = print_sheet.colour_check_photos([str(grey_photo), str(blue_photo)])
    assert page.size == (6600, 5100)
    column = (6600 - 800) // 7
    a = page.getpixel((400 + (column - 200) // 2 + 300, 700))  # column A, first grey piece: cooler
    d = page.getpixel((400 + 3 * column + (column - 200) // 2 + 300, 700))  # column D: as it is
    assert a[2] > a[0] and abs(d[0] - d[2]) < 8


def test_picked_colours_change_only_colours_like_them():
    purple = print_sheet.Pick((154, 82, 207))
    assert print_sheet.colour_name(purple.rgb) == "Purple" and purple.sides() == ("blue", "pink")
    assert print_sheet.colour_name((239, 203, 48)) == "Yellow"
    im = Image.new("RGB", (5, 1))
    colours = [(154, 82, 207), (90, 40, 120), (200, 170, 230), (239, 203, 48), (128, 128, 128)]
    for x, c in enumerate(colours):  # purple, dark plum, light lilac, yellow, grey
        im.putpixel((x, 0), c)
    purple.shade = "G"  # more pink
    out = print_sheet.pick_fix(im, purple)
    assert out.getpixel((0, 0))[0] > colours[0][0]  # redder (pinker)
    assert out.getpixel((1, 0)) != colours[1]  # a darker purple of similar strength: changed too
    assert out.getpixel((3, 0)) == colours[3] and out.getpixel((4, 0)) == colours[4]  # yellow, grey: untouched
    purple.shade, purple.strength = "D", "A"  # duller
    dull = print_sheet.pick_fix(im, purple).getpixel((0, 0))
    assert max(dull) - min(dull) < max(colours[0]) - min(colours[0])
    purple.strength = "D"
    assert print_sheet.pick_fix(im, purple) is im
    again = print_sheet.Pick.from_dict(purple.to_dict())
    assert again == purple


def test_colour_check_has_rows_for_picked_colours(tmp_path):
    photo = tmp_path / "p.jpg"
    Image.new("RGB", (900, 1200), (154, 82, 207)).save(photo)
    pick = print_sheet.Pick((154, 82, 207), "Purple", "p.jpg", str(photo), 0.5, 0.5)
    page = print_sheet.colour_check([str(photo)], [pick, print_sheet.Pick((239, 203, 48), "Yellow")])
    assert page.size == (6600, 5100)
    # Four rows (purple shade/strength, yellow shade/strength): the purple shade row differs by column.
    side = min((6600 - 250 - 1100 - 250) // 7 - 60, (5100 - 560 - 420 - 40 * 3) // 4)
    x0, column = 250 + 1100, (6600 - 250 - 1100 - 250) // 7
    a = page.getpixel((x0 + side // 2, 560 + side // 2))
    g = page.getpixel((x0 + 6 * column + side // 2, 560 + side // 2))
    assert a != g and g[0] > a[0]  # G: more pink


def test_eyedropper_in_the_print_sheet(tmp_path):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from media_manager.app import build_window
    from media_manager.print_sheet_window import PrintSheetWindow
    from tests.shell.test_window import _music_folders, _wait

    _music_folders(tmp_path)
    photo = tmp_path / "IMG_1 - 3x4 No.jpg"
    im = Image.new("RGB", SIZES["3x4"], (239, 203, 48))
    im.paste((154, 82, 207), (0, 0, 891, 1170))  # a purple top-left quarter
    im.save(photo)
    win = build_window()
    win.show()
    _wait(lambda: False, 0.3)
    sheet = PrintSheetWindow(win.photos, win.media, [str(photo)])
    sheet.pick_btn.setChecked(True)
    assert sheet.view.eyedropper
    placed = sheet.sheets[0].placed[0]
    u, v = (0.75, 0.25) if placed.turned else (0.25, 0.25)  # the purple part, as shown
    sheet.view.dropped.emit(placed, u, v)
    assert [p.name for p in sheet.picks] == ["Purple"] and not sheet.pick_btn.isChecked()
    assert win.media.check_colours[0]["name"] == "Purple" and win.media.check_colours[0]["source"] == photo.name
    sheet._set_pick(sheet.picks[0], "shade", "F")
    assert win.media.check_colours[0]["shade"] == "F"
    sheet._remove_pick(sheet.picks[0])
    assert win.media.check_colours == []
    sheet.close()
    win.close()



def test_week_labels_beside_the_photos(tmp_path):
    ps = pieces("3x4", "3x4", "3x4", "3x4")
    for n, p in enumerate(ps):
        p.week = f"Week {46 + n // 2}"
    [sheet, *_], _ = arrange(ps)
    labels = print_sheet.week_labels(sheet)
    assert len(labels) == 4 and {t for t, *_ in labels} == {"Week 46", "Week 47"}
    left = min(p.x for p in sheet.placed)
    top = min(p.y for p in sheet.placed)
    right = max(p.x + p.w for p in sheet.placed)
    bottom = max(p.y + p.h for p in sheet.placed)
    for _text, x, y, _upright in labels:  # in the white round the arrangement, never on a photo
        assert not (left <= x <= right and top <= y <= bottom)
        assert not any(p.x <= x <= p.x + p.w and p.y <= y <= p.y + p.h for p in sheet.placed)
    # Drawn on the printed sheet (light grey), not touching the photos.
    images = {}
    for n, p in enumerate(ps):
        path = tmp_path / f"{n}.jpg"
        Image.new("RGB", (p.width, p.height), (200, 40, 40)).save(path)
        images[p.path] = Image.open(path).convert("RGB")
    page = render(sheet, images)
    text, x, y, upright = labels[0]
    near = page.crop((x - 120, y - 40, x + 120, y + 40)) if upright else page.crop((x - 40, y - 120, x + 40, y + 120))
    assert min(near.convert("L").getdata()) < 200  # some grey text there
    assert not print_sheet.cuts_cross_a_photo(sheet)
    # A photo with a label: its label is printed instead of its week, and the file is named after what's printed,
    # in week order ("Week 47, December Daily, Week 50": the user's example).
    week_of = {p.piece.path: p.piece.week for p in sheet.placed}
    labelled = next(p for p in sheet.placed if p.piece.week == "Week 47")
    labelled.piece.label = "December Daily"
    texts = [t for t, *_ in print_sheet.week_labels(sheet)]
    assert "December Daily" in texts and texts.count("December Daily") == 1
    assert print_sheet.sheet_weeks(sheet) == "Week 46, December Daily, Week 47"
    for p in sheet.placed:
        p.piece.week = {"Week 46": "Week 47", "Week 47": "Week 50"}[week_of[p.piece.path]]
    assert print_sheet.sheet_weeks(sheet) == "Week 47, December Daily, Week 50"


def test_print_sheet_panel_refreshes_cleanly(tmp_path):
    from PySide6.QtWidgets import QApplication, QLabel

    QApplication.instance() or QApplication([])
    from media_manager.app import build_window
    from media_manager.print_sheet_window import PrintSheetWindow
    from tests.shell.test_window import _music_folders, _wait

    _music_folders(tmp_path)
    photo = tmp_path / ("A very long name " * 6 + "- 3x4 No.jpg")
    Image.new("RGB", SIZES["3x4"], (200, 100, 50)).save(photo)
    win = build_window()
    win.show()
    _wait(lambda: False, 0.3)
    sheet = PrintSheetWindow(win.photos, win.media, [str(photo)])
    sheet.show()
    _wait(lambda: False, 0.2)
    for _ in range(3):  # Auto-arrange, Turn… refill the list
        sheet.arrange()
        _wait(lambda: False, 0.1)
    heads = [lb for lb in sheet.side.findChildren(QLabel) if lb.isVisible() and "On this sheet" in lb.text()]
    assert len(heads) == 1  # not one per refill
    name = sheet.names[id(sheet.pieces[0])]
    assert "…" in name.text() and name.toolTip().startswith(str(photo))  # a long name shortened (tooltip: all)
    from media_manager.print_sheet_window import SIDE_WIDTH
    assert sheet.side.width() <= SIDE_WIDTH
    sheet.close()
    win.close()


def test_a_saved_sheet_prints_again_as_it_is(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from PIL import Image
    from PySide6.QtPrintSupport import QPrintDialog, QPrinter
    from PySide6.QtWidgets import QApplication, QDialog, QLabel, QWidget

    from media_manager import print_sheet_window

    QApplication.instance() or QApplication([])
    sheet = tmp_path / "Week 46 - Sheet 1.jpg"
    Image.new("RGB", (510, 660), (200, 60, 60)).save(sheet, dpi=(60, 60))
    assert print_sheet.is_sheet(str(sheet))
    printer = print_sheet_window.kept_printer("Print sheet")
    pdf = tmp_path / "out.pdf"
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(str(pdf))
    monkeypatch.setattr(QPrintDialog, "exec", lambda self: QDialog.DialogCode.Accepted)
    photos = QWidget()
    photos.status = QLabel()
    photos.model = SimpleNamespace(item=lambda _p: None)
    photos.settings = SimpleNamespace(week_start="sunday")
    media = SimpleNamespace(printer_profile="", check_colours=[], print_colour={})
    window = print_sheet_window.PrintSheetWindow(photos, media, [str(sheet)], saved=True)  # (0.7.144: this window)
    assert window.save_btn.isHidden() and window.arrange_btn.isHidden()
    assert len(window.sheets) == 1 and window.sheets[0].saved
    assert window.pieces[0].colour == (0, 0, 0, 0, 0)  # (its colour is in it already)
    assert print_sheet.crop_marks(window.sheets[0]) == [] and print_sheet.week_labels(window.sheets[0]) == []
    page = print_sheet.render(window.sheets[0])
    plain = page.getpixel((10, 10))
    assert page.size == print_sheet.PAPER and max(abs(a - b) for a, b in zip(plain, (200, 60, 60), strict=True)) <= 3
    window.pieces[0].brighter = 40
    assert sum(print_sheet.render(window.sheets[0]).getpixel((10, 10))) > sum(plain) + 20
    assert window.print_to(printer)
    assert pdf.exists() and pdf.stat().st_size > 1000 and "1 saved sheet" in window.note.text()
    window.close()
    printer.setOutputFormat(QPrinter.OutputFormat.NativeFormat)
    printer.setOutputFileName("")


def test_colour_for_printing_remembered(tmp_path):
    """Colour for printing (0.7.97, approved mock-up): every photo opens brighter (the user's request: the printer
    prints dark), at its own amount, else the last used; warmth/tint/contrast per photo; Reset; Same for every photo."""
    from PIL import Image
    from PySide6.QtWidgets import QApplication

    from media_manager.print_sheet_window import PrintSheetWindow
    from media_manager.settings import MediaSettings

    QApplication.instance() or QApplication([])
    a, b = tmp_path / "A - 3x4 No.jpg", tmp_path / "B - 3x4 No.jpg"
    for p in (a, b):
        Image.new("RGB", SIZES["3x4"], (200, 180, 150)).save(p)
    from media_manager.app import build_window
    from tests.shell.test_window import _music_folders

    _music_folders(tmp_path)
    win = build_window()
    media = MediaSettings.load()
    media.print_brighter = {os.path.normcase(str(b)): 40}  # (set before 0.7.97: still used)
    sheet = PrintSheetWindow(win.photos, media, [str(a)])
    from media_manager import print_sheet as ps

    piece = sheet.pieces[0]
    assert piece.colour == (ps.BRIGHTER, 0, 0, 0, 0)  # never set: brighter at the usual amount
    assert not sheet.sliders["warmth"].isEnabled()  # nothing picked yet
    sheet.select(piece)
    assert sheet.sliders["brightness"].value() == ps.BRIGHTER and sheet.sliders["warmth"].isEnabled()
    sheet.sliders["brightness"].setValue(30)
    sheet.sliders["warmth"].setValue(8)
    assert piece.colour == (30, 8, 0, 0, 0)
    assert sheet.chips[id(piece)].text() == "☀ 30 · warmer"
    warm = ps.coloured(Image.new("RGB", (4, 4), (128, 128, 128)), piece).getpixel((0, 0))
    assert warm[0] > warm[2]  # yellower: more red/green than blue
    sheet.close()  # (saved at once on close)
    again = PrintSheetWindow(win.photos, MediaSettings.load(), [str(a), str(b)])
    by = {p.path: p for p in again.pieces}
    assert by[str(a)].colour == (30, 8, 0, 0, 0) and by[str(b)].colour == (40, 0, 0, 0, 0)
    again.select(by[str(a)])
    again.colour_all.click()
    assert by[str(b)].colour == (30, 8, 0, 0, 0)
    again.colour_reset.click()
    assert by[str(a)].colour == (0, 0, 0, 0, 0) and again.sliders["brightness"].value() == 0
    again.close()
    third = PrintSheetWindow(win.photos, MediaSettings.load(), [str(a)])
    assert third.pieces[0].colour == (0, 0, 0, 0, 0)  # reset kept: as it is
    third.close()
    win.close()


def test_must_print_photos_go_on_the_sheet_first():
    """📌 Must print (the user's request): a photo left over goes on the sheet when pinned, the rest fitted round it."""
    many = pieces("3x4", "3x4", "3x4", "3x4", "3x4", "3x4", "6x4", "3x8", "6x8")
    sheets, _ = arrange(many)
    on = {p.piece.path for p in sheets[0].placed}
    waiting = [p for p in many if p.path not in on]
    assert waiting  # some don't fit with the six 3x4s
    waiting[0].must = True
    sheets, _ = arrange(many)
    on = [p.piece for p in sheets[0].placed]
    assert waiting[0] in on and len(on) > 1  # on, with others round it
    assert not print_sheet.cuts_cross_a_photo(sheets[0])


def test_print_sheet_window_waiting_and_must_print(tmp_path):
    from PIL import Image
    from PySide6.QtCore import QMimeData
    from PySide6.QtWidgets import QApplication, QToolButton

    from media_manager.print_sheet_window import WAITING_MIME, PrintSheetWindow

    QApplication.instance() or QApplication([])
    paths = []
    for i, size in enumerate(["3x4"] * 6 + ["6x4", "3x8", "6x8"]):
        p = tmp_path / f"P{i} - {size} No.jpg"
        Image.new("RGB", SIZES[size], (200, 180, 150)).save(p)
        paths.append(str(p))
    from media_manager.app import build_window
    from tests.shell.test_window import _music_folders

    _music_folders(tmp_path)
    win = build_window()
    sheet = PrintSheetWindow(win.photos, win.media, paths)
    assert sheet.leftover and "waiting for the next one" in sheet.page_label.text()
    pins = [b for b in sheet.list_area.findChildren(QToolButton) if b.text() == "📌"]
    assert len(pins) == len(sheet.pieces)  # one per photo, on the sheet or waiting
    pins = pins[-len(sheet.leftover):]
    first = sheet.leftover[0]
    pins[0].click()  # pinned: on the sheet now
    assert first.must and first in [p.piece for p in sheet.sheets[0].placed]
    # Dragging a waiting photo onto the sheet pins it too.
    other = sheet.leftover[0]
    data = QMimeData()
    data.setData(WAITING_MIME, other.path.encode("utf-8"))
    sheet.view.pinned.emit(bytes(data.data(WAITING_MIME)).decode("utf-8"))
    assert other.must
    # More must-print photos than one sheet holds: the note says which are left out.
    for piece in sheet.pieces:
        piece.must = True
    sheet.arrange()
    assert sheet.note.text().startswith("📌") and sheet.leftover
    for piece in sheet.pieces:
        piece.must = False
    sheet.arrange()
    assert not sheet.note.text().startswith("📌")
    sheet.close()
    win.close()


def test_a_renamed_saved_sheet_still_prints_again(tmp_path):
    """0.7.143: a saved sheet is known by its name, or by its size (a whole page) when it was renamed."""
    from PIL import Image

    from media_manager import print_sheet

    renamed = tmp_path / "12-23-2026 09-24-42 PM.jpg"
    Image.new("RGB", print_sheet.PAPER, "white").save(renamed)
    copy = tmp_path / "4x6 Border - photo.jpg"
    Image.new("RGB", (2400, 3600), "white").save(copy)
    assert print_sheet.looks_like_sheet(str(renamed)) and not print_sheet.is_sheet(str(renamed))
    assert not print_sheet.looks_like_sheet(str(copy))
    assert print_sheet.looks_like_sheet(str(tmp_path / "Week 46 - Sheet 1 (2).jpg"))


def test_adjustments_order_and_saturation(tmp_path):
    """0.7.146 (the user's request): Print sheet's Adjustments = Brightness, Contrast, Saturation, Warmth, Tint;
    Saturation changes the sheet; Edit's Light & colour = Brightness, Shadows, Highlights, Contrast, Saturation,
    Warmth, Tint, in cards."""
    import os
    from types import SimpleNamespace

    from PIL import Image
    from PySide6.QtWidgets import QApplication, QLabel, QWidget

    from media_manager import edit_view, print_sheet_window

    QApplication.instance() or QApplication([])
    assert [k for k, *_ in print_sheet_window.COLOUR_SLIDERS] == [
        "brightness", "contrast", "saturation", "warmth", "tint"]
    assert [name for _k, name, *_ in edit_view.SLIDERS] == [
        "Brightness", "Shadows", "Highlights", "Contrast", "Saturation", "Warmth", "Tint"]
    piece = print_sheet.Piece("x", 10, 10)
    piece.colour = (0, 0, 0, 0)  # (kept before 0.7.146: four values)
    assert piece.colour == (0, 0, 0, 0, 0)
    image = Image.new("RGB", (20, 20), (150, 110, 100))
    piece.saturation = 50
    more = print_sheet.coloured(image, piece).getpixel((5, 5))
    assert more[0] - more[2] > 50 and "more colour" in print_sheet.colour_words(piece)
    path = tmp_path / "4x6 Border - p.jpg"
    image.resize((2400, 3600)).save(path)
    photos = QWidget()
    photos.status = QLabel()
    photos.model = SimpleNamespace(item=lambda _p: None)
    photos.settings = SimpleNamespace(week_start="sunday")
    kept = {os.path.normcase(str(path)): [5, 0, 0, 0]}
    media = SimpleNamespace(printer_profile="", check_colours=[], print_colour=kept, print_brighter={},
                            print_brighter_last=0, photo_views=[])
    window = print_sheet_window.PrintSheetWindow(photos, media, [str(path)])
    assert window.pieces[0].colour == (5, 0, 0, 0, 0)  # an old four-value setting still read
    window.select(window.pieces[0])
    window.sliders["saturation"].setValue(20)
    assert window.pieces[0].saturation == 20
    window.close()


def test_sliders_change_the_printed_sheet():
    """0.7.148 (the user saw two sheets alike): each slider changes the rendered sheet clearly; a notch = STRENGTH of
    Edit's."""
    import numpy as np
    from PIL import Image

    from media_manager.photo_edit import Adjustments, apply

    y, x = np.mgrid[0:60, 0:90]
    rgb = np.stack([120 + 80 * x / 90, 90 + 60 * y / 60, 70 + 100 * (1 - x / 90)], axis=2)
    image = Image.fromarray(rgb.astype("uint8"))
    for key, edit_key in (("brighter", "brightness"), ("contrast", "contrast"), ("saturation", "sat_all")):
        piece = print_sheet.Piece("x", 90, 60)
        setattr(piece, key, 25)
        out = print_sheet.coloured(image, piece)
        assert np.array_equal(np.asarray(out), np.asarray(apply(image, Adjustments(**{edit_key: 50}))))
        sheet = print_sheet.Sheet(False, [print_sheet.Placed(piece, 900, 900, False)])
        plain = print_sheet.Piece("x", 90, 60)
        before = print_sheet.Sheet(False, [print_sheet.Placed(plain, 900, 900, False)])
        a = np.asarray(print_sheet.render(sheet, {"x": image})).astype(float)[900:960, 900:990]
        b = np.asarray(print_sheet.render(before, {"x": image})).astype(float)[900:960, 900:990]
        assert np.abs(a - b).mean() > 8, key  # (well over what a printer's paper could hide)


def test_new_prints_go_into_the_basket(tmp_path):
    """0.7.154 (the user's request; new ones only, their choice): a picture that turns up in Project Life (or a
    folder in it) goes into the Print sheet basket; what was there at the first look doesn't; saved sheets don't."""
    from PIL import Image

    from media_manager.new_prints import new_ones, pictures_in

    pl = tmp_path / "Project Life"
    (pl / "Week 1").mkdir(parents=True)
    old = pl / "old.jpg"
    Image.new("RGB", (5, 5)).save(old)
    seen: dict = {}
    assert new_ones(str(pl), seen, pictures_in(str(pl))) == []  # (the first look: noted only)
    for name in ("Week 1/new.jpg", "3x4 Border - p.jpg", "Sheet 1.jpg"):
        Image.new("RGB", (5, 5)).save(pl / name)
    (pl / "notes.txt").write_text("x")
    added = sorted(os.path.basename(p) for p in new_ones(str(pl), seen, pictures_in(str(pl))))
    assert added == ["3x4 Border - p.jpg", "new.jpg"]
    assert new_ones(str(pl), seen, pictures_in(str(pl))) == []  # (once only)


def test_new_prints_in_the_window(tmp_path):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from tests.shell.test_window import _music_folders, _wait

    _music_folders(tmp_path)
    from media_manager.app import build_window

    pl = tmp_path / "PL"
    pl.mkdir()
    Image.new("RGB", (5, 5)).save(pl / "old.jpg")
    win = build_window()
    win.media.print_folder = str(pl)
    watch = win.new_prints
    watch.file = tmp_path / "seen.json"
    watch.seen = {}
    watch.look()
    _wait(lambda: not watch.looking)
    Image.new("RGB", (5, 5)).save(pl / "new.jpg")
    watch.look()
    _wait(lambda: not watch.looking)
    assert [os.path.basename(p) for p in win.basket.paths()] == ["new.jpg"]
    assert win.photos.print_action.iconText() == "Print (1)"
    win.close()
