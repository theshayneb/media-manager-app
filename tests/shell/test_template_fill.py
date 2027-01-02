"""Filling a Photo Template with photos (template_fill, template_fill_window)."""

import time
from datetime import datetime

import numpy as np
from PIL import Image
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent, QWheelEvent
from PySide6.QtWidgets import QApplication

from media_manager import layouts, template_fill
from media_manager.layouts import Pocket, Template
from media_manager.template_fill import Placement


def _wait(cond, seconds=5.0):
    end = time.time() + seconds
    while time.time() < end:
        QApplication.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return cond()


TALL = Pocket(0.1, 0.2, 0.4, 0.5, "tall")    # in a 3x4 card: 0.4 × 3 wide, 0.5 × 4 high
WIDE = Pocket(0.1, 0.75, 0.8, 0.2, "wide")


def _photo(path, size, colour):
    Image.new("RGB", size, colour).save(path, quality=95)
    return str(path)


def test_cover_crop_move_and_zoom():
    place = Placement("a.jpg")
    assert template_fill.crop_box((4000, 3000), (300, 400), place) == (875.0, 0, 3125.0, 3000)  # all the height
    assert template_fill.crop_box((3000, 4000), (400, 100), place) == (0, 1625.0, 3000, 2375.0)  # all the width
    place.zoom = 2
    x0, y0, x1, y1 = template_fill.crop_box((4000, 3000), (300, 400), place)
    assert (x1 - x0, y1 - y0) == (1125.0, 1500.0) and (x0 + x1) / 2 == 2000
    # Drag the photo right by 100 spot pixels: what shows moves left; never past the photo's edge
    place = Placement("a.jpg")
    template_fill.moved(place, (4000, 3000), (300, 400), 100, 0)
    assert place.cx < 0.5 and place.cy == 0.5
    template_fill.moved(place, (4000, 3000), (300, 400), 10_000, 10_000)
    assert template_fill.crop_box((4000, 3000), (300, 400), place)[0] == 0


def test_fits_and_first_placements():
    spots = [TALL, WIDE]
    assert template_fill.fits(spots, ["tall", "wide"]) == (True, "✓ fits your 2 photos")
    assert template_fill.fits(spots, ["tall", "wide", "wide"]) == (True, "✓ fits (1 left over)")
    assert template_fill.fits(spots, ["wide", "wide"]) == (True, "✓ fits your 2 photos")  # any shape: cropped
    assert template_fill.fits(spots, ["wide"]) == (False, "needs 1 more photo")
    assert template_fill.fits(spots + spots, ["wide"]) == (False, "needs 3 more photos")
    assert template_fill.fits([], ["tall"]) == (False, "no photo spots")
    places = template_fill.first_placements(spots, [("w.jpg", "wide"), ("t.jpg", "tall")])
    assert [p.path for p in places] == ["t.jpg", "w.jpg"]  # each spot its shape
    places = template_fill.first_placements(spots, [("w.jpg", "wide")])
    assert places[0].path == "w.jpg" and places[1] is None  # (any photo, else empty)
    assert template_fill.describe_shapes(["tall", "wide", "tall"]) == "2 tall, 1 wide"


def test_card_size_and_name():
    assert template_fill.card_pixels("3x4 - Joy", (900, 1200)) == (1800, 2400)
    assert template_fill.card_pixels("4x3 - Joy", (900, 1200)) == (1800, 2400)  # turned like the template
    assert template_fill.card_pixels("6x4 - Wide", (1800, 1200)) == (3600, 2400)
    assert template_fill.card_pixels("Brooklyn", (700, 500)) == (700, 500)
    assert template_fill.card_name("T/3x4 - Joy.psd", datetime(2026, 12, 6, 9)) == "3x4 - Joy - 12-06-2026.jpg"
    groups = {"3x4": [Template("3x4 - Joy", "x.psd", "3x4", [])]}
    assert layouts.card_of("3x4 - Joy - 12-06-2026.jpg", groups) == ("Joy", datetime(2026, 12, 6).date())
    assert layouts.card_of("3x4 - Joy - 12-06-2026 (2).jpg", groups)[0] == "Joy"
    assert layouts.card_of("3x4 - Other - 12-06-2026.jpg", groups) is None
    assert layouts.card_of("IMG_1 - 3x4 Border.jpg", groups) is None


def test_save_card(tmp_path, monkeypatch):
    template = tmp_path / "3x4 - Joy.png"
    Image.new("RGB", (300, 400), (240, 230, 220)).save(template)
    blue = _photo(tmp_path / "blue.jpg", (400, 600), (30, 60, 200))
    red = _photo(tmp_path / "red.jpg", (800, 400), (200, 30, 40))
    out = tmp_path / "Project Life"
    dest = template_fill.save_card(str(template), [TALL, WIDE], [Placement(blue), Placement(red)], str(out),
                                   datetime(2026, 12, 6, 12, 0))
    assert dest == str(out / "3x4 - Joy - 12-06-2026.jpg")
    with Image.open(dest) as im:
        assert im.size == (1800, 2400) and round(im.info["dpi"][0]) == 600
        assert im.getexif().get_ifd(0x8769)[0x9003] == "2026:12:06 12:00:00"
        a = np.asarray(im.convert("RGB")).astype(int)
    assert a[int(0.45 * 2400), int(0.3 * 1800)][2] > 150  # the blue photo in the tall spot
    assert a[int(0.85 * 2400), int(0.5 * 1800)][0] > 150  # the red one in the wide spot
    assert (abs(a[50, 50] - (240, 230, 220)) < 8).all()  # the template around them
    again = template_fill.save_card(str(template), [TALL, WIDE], [Placement(blue), None], str(out),
                                    datetime(2026, 12, 6, 12, 0))
    assert again.endswith("3x4 - Joy - 12-06-2026 (2).jpg")  # never over another card


def _mouse(widget, kind, pos, buttons=Qt.MouseButton.LeftButton):
    ev = QMouseEvent(kind, QPointF(pos), widget.mapToGlobal(QPointF(pos)), Qt.MouseButton.LeftButton, buttons,
                     Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(widget, ev)


def test_fill_from_the_templates_tab(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    from music_manager.core.settings import Settings as MusicSettings
    from photo_manager.core.metadata import Meta

    m = MusicSettings.load()
    for name in ("Review", "Library"):
        (tmp_path / name).mkdir()
    m.review_folder, m.library_folder = str(tmp_path / "Review"), str(tmp_path / "Library")
    m.save()
    from media_manager.app import build_window

    pics = tmp_path / "Camera Roll"
    pics.mkdir()
    tall = _photo(pics / "tall.jpg", (300, 450), (30, 60, 200))
    wide = _photo(pics / "wide.jpg", (600, 300), (200, 30, 40))
    other = _photo(pics / "other.jpg", (400, 400), (30, 160, 60))
    template = tmp_path / "3x4 - Joy.png"
    Image.new("RGB", (300, 400), (240, 230, 220)).save(template)
    joy = Template("3x4 - Joy", str(template), "3x4", [TALL, WIDE])
    plain = Template("3x4 - Plain", str(tmp_path / "3x4 - Plain.png"), "3x4", [TALL, TALL, TALL])

    win = build_window()
    win.show()
    win.resize(1400, 900)
    (tmp_path / "Project Life").mkdir()
    win.media.print_folder = str(tmp_path / "Project Life")
    photos = win.photos
    _wait(lambda: False, 0.5)
    photos.open_folder(str(pics))
    assert _wait(lambda: len(photos.model.all_items) == 3)

    def read():
        for i in photos.model.all_items:
            i.meta = Meta(label="Red", date_taken=datetime(2026, 12, 6, {"tall.jpg": 9, "wide.jpg": 10}.get(i.name,
                                                                                                         8)))

    read()
    tabs = win.templates
    tabs.set_templates({"3x4": [joy, plain]})
    tabs.open_only("3x4")
    photos.grid.select_paths([wide, tall])
    win._chosen_photos()
    assert "2 photos selected" in tabs.chosen.text() and "1 tall, 1 wide" in tabs.chosen.text()
    assert tabs.fill_btn.text() == "Fill with the 2 selected ▸"
    texts = {tabs.list.item(n).data(Qt.ItemDataRole.UserRole): tabs.list.item(n).text()
             for n in range(tabs.list.count())}
    assert texts[str(template)].endswith("2 photo spots: 1 tall, 1 wide\n✓ fits your 2 photos")
    assert texts[plain.path].endswith("needs 1 more photo")
    tabs.only_fit.setChecked(True)
    assert all(tabs.list.item(n).data(Qt.ItemDataRole.UserRole) != plain.path for n in range(tabs.list.count()))
    assert "Week" in tabs.cards.text() and "None yet" in tabs.cards.text()

    # Double-click (here: activated) → the Fill view, the photos in the spots by shape
    row = next(n for n in range(tabs.list.count()) if tabs.list.item(n).data(Qt.ItemDataRole.UserRole) == str(template))
    tabs.list.setCurrentRow(row)
    assert tabs.fill_btn.isEnabled()
    photos.grid.clearSelection()  # (Bug 59: the grid's selection gone meanwhile: the Templates tab's photos are used)
    tabs.list.itemActivated.emit(tabs.list.item(row))
    view = win.fill_mode.view
    assert photos.stack.currentWidget() is view and win.fill_mode.active
    assert [p.path for p in view.places] == [tall, wide]
    assert view.strip.count() == 3 and view.strip.item(2).data(Qt.ItemDataRole.UserRole) == other  # the same day
    assert "3x4 - Joy - 12-06-2026.jpg" in view.note.text()
    assert _wait(lambda: view.photo_image(tall) is not None and view.photo_image(wide) is not None)

    # Drag inside spot 1 moves its photo; scroll zooms; dropping spot 1 on spot 2 swaps them
    canvas = view.canvas
    r1, r2 = canvas.spot_rect(0), canvas.spot_rect(1)
    start = r1.center().toPoint()
    _mouse(canvas, QEvent.Type.MouseButtonPress, start)
    _mouse(canvas, QEvent.Type.MouseMove, start + QPoint(20, 0))  # (it fills the spot's height: sideways only)
    _mouse(canvas, QEvent.Type.MouseButtonRelease, start + QPoint(20, 0), Qt.MouseButton.NoButton)
    assert view.places[0].cx < 0.5 and view.places[0].cy == 0.5 and view.places[0].path == tall
    wheel = QWheelEvent(QPointF(start), canvas.mapToGlobal(QPointF(start)), QPoint(0, 0), QPoint(0, 240),
                        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
    QApplication.sendEvent(canvas, wheel)
    assert view.places[0].zoom > 1.2
    _mouse(canvas, QEvent.Type.MouseButtonPress, start)
    _mouse(canvas, QEvent.Type.MouseMove, r2.center().toPoint())
    _mouse(canvas, QEvent.Type.MouseButtonRelease, r2.center().toPoint(), Qt.MouseButton.NoButton)
    assert [p.path for p in view.places] == [wide, tall]
    view.swap_selected()  # ⇄ Swap photos
    assert [p.path for p in view.places] == [tall, wide]
    view.put(other, 1)  # a photo from below into spot 2
    assert [p.path for p in view.places] == [tall, other]
    assert view.grab() is not None

    # Save card → the Project Life folder; back to the grid
    read()
    from media_manager import layouts as lay

    monkeypatch.setattr(lay, "is_inside", lambda _a, _b: True)  # (as if Photos showed the Project Life folder)
    view.finished.emit("save")
    assert photos.stack.currentWidget() is photos.grid
    card = tmp_path / "Project Life" / "3x4 - Joy - 12-06-2026.jpg"
    assert _wait(lambda: card.exists(), 10)
    # Bug 42: the card listed in the grid with its date taken read (it said "No date taken")
    assert _wait(lambda: photos.model.item(str(card)) is not None and photos.model.item(str(card)).meta is not None
                 and photos.model.item(str(card)).meta.date_taken is not None, 10)
    monkeypatch.undo()
    photos.bg.wait(5000)
    with Image.open(card) as im:
        assert im.size == (1782, 2340)  # a 3x4 print copy (Print size), white border
    read()  # (Photos may have re-read the real tags meanwhile, and the selection may have moved)
    photos.grid.select_paths([wide, tall])
    win._chosen_photos()
    assert not tabs.cards.isHidden()
    # The card has photo 1's label (Red): it's for that label's album, not this week's regular cards (the user's
    # rule), now that the grid reads the card's tags (Bug 42)
    assert "Joy" not in tabs.cards.text() and "None yet" in tabs.cards.text()
    win.close()
