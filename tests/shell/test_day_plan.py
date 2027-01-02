"""December Daily's pages and pockets (day_plan, layouts.Plan's days)."""

import json
from datetime import date

from media_manager import day_plan
from media_manager.layouts import Plan


def test_the_four_pages_of_a_6x4_album():
    pages = {p.name: p for p in day_plan.day_pages("6x4")}
    assert list(pages) == ["2 × 3x4", "1 × 6x4", "6 × 2x2", "4x4 + 2 × 2x2"]
    assert [q.size for q in pages["2 × 3x4"].pockets] == ["3x4", "3x4"]
    assert [q.shape for q in pages["2 × 3x4"].pockets] == ["tall", "tall"]
    assert [q.size for q in pages["6 × 2x2"].pockets] == ["2x2"] * 6
    four = pages["4x4 + 2 × 2x2"].pockets
    assert [(q.size, round(q.x, 3), round(q.y, 3)) for q in four] == [
        ("4x4", 0, 0), ("2x2", 0.667, 0), ("2x2", 0.667, 0.5)]
    for page in pages.values():  # each fills the page exactly
        assert abs(sum(q.w * q.h for q in page.pockets) - 1) < 1e-9
    # Another size: one pocket the size of the page (until its pages are added)
    assert [(p.name, [q.size for q in p.pockets]) for p in day_plan.day_pages("8x8")] == [("1 × 8x8", ["8x8"])]
    assert day_plan.shown("6x4") == "6 × 4"


def test_size_in_the_name():
    assert day_plan.size_in_name(r"C:\\P\\12-06-2026 01-12-28 AM - 6x4 Border.jpg") == "6x4"
    assert day_plan.size_in_name("3x4 - December Daily 2 photos - 12-06-2026.jpg") == "3x4"
    assert day_plan.size_in_name("2026-12-08 - 2×2 No.jpg") == "2x2"
    assert day_plan.size_in_name("PXL_20261216_225931123 - 3x4 Border - 4x4 Border.jpg") == "4x4"  # Bug 40
    assert day_plan.size_in_name("3x4 - 4x4 Joy - 12-06-2026.jpg") == "3x4"  # a card: its size first
    assert day_plan.size_in_name("IMG_2210.jpg") is None
    assert day_plan.size_in_name("a - 3x4 Border - 1.5x1.5 No.jpg") == "1.5x1.5"  # Print size's Free: no 3x4 pocket
    assert day_plan.size_in_name("1920x1080 wallpaper.jpg") is None


def test_a_days_prints_fill_its_pockets():
    pages = {p.name: p for p in day_plan.day_pages("6x4")}
    prints = ["a - 3x4 Border.jpg", "b - 2x2 No.jpg", "c - 6x4 No.jpg", "IMG_1.jpg"]
    fill = day_plan.fill_day(pages["2 × 3x4"], pages["4x4 + 2 × 2x2"], "6x4", prints)
    assert [(side, size, path) for side, size, path in fill.pockets] == [
        ("Left", "3x4", "a - 3x4 Border.jpg"), ("Left", "3x4", None), ("Right", "4x4", None),
        ("Right", "2x2", "b - 2x2 No.jpg"), ("Right", "2x2", None)]
    assert fill.extra == ["c - 6x4 No.jpg", "IMG_1.jpg"]  # no pocket that size / no size in the name
    assert (fill.filled, fill.total, fill.state) == (2, 5, "started")
    assert fill.planned() == "1 2x2 · 1 3x4" and fill.missing() == "1 2x2 · 1 3x4 · 1 4x4"
    assert fill.empty_sizes() == {"2x2", "3x4", "4x4"}
    # Pages not chosen: one 6x4 pocket each
    plain = day_plan.fill_day(None, None, "6x4", ["x - 6x4 Border.jpg", "y - 6x4 No.jpg"])
    assert plain.state == "full" and plain.planned() == "2 6x4"
    assert day_plan.fill_day(None, None, "6x4", []).state == "empty"


def test_the_left_page_is_the_back_of_the_day_befores_right(tmp_path):
    plan = Plan(str(tmp_path))
    plan.weeks = {"2026-46": {"right": "PL A"}}
    dec1, dec2 = date(2026, 12, 1), date(2026, 12, 2)
    assert plan.day_left(dec1) == (None, False)
    plan.choose_day(dec1, "left", "6 × 2x2")  # December 1 starts the album: both pages yours
    plan.choose_day(dec1, "right", "2 × 3x4")
    assert plan.day_left(dec1) == ("6 × 2x2", False)
    assert plan.day_left(dec2) == ("2 × 3x4", True)  # locked
    again = Plan(str(tmp_path))  # saved, the weeks kept
    assert again.day_right(dec1) == "2 × 3x4" and again.weeks == {"2026-46": {"right": "PL A"}}
    data = json.loads((tmp_path / "Layout plan.json").read_text(encoding="utf-8"))
    assert data["days"] == {"2026-12-01": {"left": "6 × 2x2", "right": "2 × 3x4"}}
    again.choose_day(dec1, "right", None)
    again.choose_day(dec1, "left", None)
    assert "days" not in json.loads((tmp_path / "Layout plan.json").read_text(encoding="utf-8"))


def test_photos_with_no_size_in_their_names_fill_pockets_by_shape(tmp_path):
    """The user's December 1: two originals ("12-01-2026 07-17-50 PM.jpg") with no print size in their names were
    "nothing yet". A photo with no size goes into a pocket of its shape (as seen: EXIF orientation counts)."""
    from PIL import Image

    from media_manager.december_daily import photo_shape

    wide, turned, square = tmp_path / "12-01-2026 07-17-50 PM.jpg", tmp_path / "12-01-2026 10-20-11 PM.jpg", \
        tmp_path / "sq.jpg"
    Image.new("RGB", (60, 40)).save(wide)
    exif = Image.Exif()
    exif[0x0112] = 6  # stored sideways, seen tall
    Image.new("RGB", (60, 40)).save(turned, exif=exif.tobytes())
    Image.new("RGB", (40, 40)).save(square)
    assert (photo_shape(str(wide)), photo_shape(str(turned)), photo_shape(str(square))) == ("wide", "tall", "square")
    assert photo_shape(str(tmp_path / "gone.jpg")) is None

    pages = {lay.name: lay for lay in day_plan.day_pages("6x4")}
    fill = day_plan.fill_day(pages["1 × 6x4"], pages["2 × 3x4"], "6x4", [str(wide), str(turned)], photo_shape)
    assert fill.planned() == "1 3x4 · 1 6x4" and fill.missing() == "1 3x4" and not fill.extra
    # a print's size wins its pocket first; a photo whose shape has no pocket left is extra
    fill = day_plan.fill_day(pages["1 × 6x4"], pages["2 × 3x4"], "6x4", [str(wide), "a - 6x4 Border.jpg"], photo_shape)
    assert fill.pockets[0][2] == "a - 6x4 Border.jpg" and fill.extra == [str(wide)]
    assert day_plan.fill_day(None, None, "6x4", [str(wide)]).extra == [str(wide)]  # (no shape_of: as before)


def test_short_date() -> None:
    from datetime import date

    from media_manager.day_plan import short_date
    assert short_date(date(2026, 12, 20)) == "Dec 20"
    assert short_date(date(2026, 6, 3)) == "June 3"
    assert short_date(date(2026, 7, 4)) == "July 4"
    assert short_date(date(2026, 5, 1)) == "May 1"
    assert short_date(date(2026, 9, 9)) == "Sep 9"


def test_day_boxes_span_the_width_with_week_gaps() -> None:
    from datetime import date

    from media_manager.december_daily import BOX, PAD, WEEK_GAP, box_layout
    days = [date(2026, 12, d) for d in range(1, 32)]
    rows, boxes = box_layout(days, 1250)
    assert rows == 1 and all(w > BOX for _x, _r, w in boxes)
    assert abs(boxes[-1][0] + boxes[-1][2] - (1250 - PAD)) < 0.01  # to the right edge

    def breaks(bs):
        return [i + 1 for i in range(len(bs) - 1) if bs[i + 1][1] == bs[i][1]
                and abs(bs[i + 1][0] - bs[i][0] - bs[i][2] - WEEK_GAP) < 0.01]
    assert breaks(boxes) == [5, 12, 19, 26]  # 2026's album weeks end on Saturdays 5, 12, 19, 26
    _rows, boxes = box_layout([date(2027, 12, d) for d in range(1, 32)], 1250)
    assert breaks(boxes) == [4, 11, 18, 25]  # each year its own weeks
    rows, boxes = box_layout(days, 700)  # narrow: two rows, still across the width
    assert rows == 2 and all(w >= BOX for _x, _r, w in boxes)
