"""Edit's Text and Fill tools for scrapbook cards (card_edit.py, card_tools.py)."""

import numpy as np
from PIL import Image
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from media_manager import card_edit
from media_manager.card_edit import FillStep, TextStep


def _app():
    return QApplication.instance() or QApplication([])


def _card() -> Image.Image:
    """A pink card with a darker band, some texture, and a white box in the middle."""
    rng = np.random.default_rng(1)
    a = np.full((200, 300, 3), (230, 190, 200), np.int16)
    a[:40] = (180, 120, 140)
    a += rng.integers(-6, 7, a.shape, dtype=np.int16)
    a[80:160, 60:240] = 255
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def test_which_files_and_the_copy_name(tmp_path):
    assert card_edit.can_card_edit("a.jpg") and card_edit.can_card_edit("b.PNG")
    assert not card_edit.can_card_edit("c.heic") and not card_edit.can_card_edit("d.psd")
    card = tmp_path / "Day 3.jpg"
    assert card_edit.copy_path(str(card)).name == "Day 3 - journaled.jpg"
    (tmp_path / "Day 3 - journaled.jpg").write_bytes(b"")
    assert card_edit.copy_path(str(card)).name == "Day 3 - journaled (2).jpg"


def test_recolour_makes_exactly_the_picked_colour_and_keeps_texture():
    card = _card()
    out = card_edit.do_fill(card, FillStep(0.5, 0.05, "#d6a0a8", tolerance=20, mode="recolour"))
    a, b = np.asarray(card).astype(int), np.asarray(out).astype(int)
    band = b[:40].reshape(-1, 3)
    assert tuple(np.round(band.mean(0))) == (214, 160, 168)  # the picked colour, on average exactly
    assert band.std(0).min() > 2  # the texture is still there
    assert (b[40:] == a[40:]).all()  # nothing else changed


def test_flat_fill_tolerance_and_all_matching():
    card = _card()
    flat = np.asarray(card_edit.do_fill(card, FillStep(0.5, 0.05, "#00ff00", tolerance=20, mode="flat")))
    assert (flat[:40] == (0, 255, 0)).all() and (flat[60] != (0, 255, 0)).any()
    tight = np.asarray(card_edit.do_fill(card, FillStep(0.5, 0.05, "#00ff00", tolerance=0, mode="flat")))
    assert (tight[:40] == (0, 255, 0)).sum() < (flat[:40] == (0, 255, 0)).sum()  # closer = fewer pixels
    # Two separate white boxes: one click fills one, All matching fills both.
    a = np.full((50, 100, 3), 100, np.uint8)
    a[10:20, 10:30] = a[10:20, 60:80] = 255
    two = Image.fromarray(a)
    one = np.asarray(card_edit.do_fill(two, FillStep(0.2, 0.3, "#ff0000", mode="flat")))
    assert (one[15, 20] == (255, 0, 0)).all() and (one[15, 70] == 255).all()
    both = np.asarray(card_edit.do_fill(two, FillStep(0.2, 0.3, "#ff0000", mode="flat", everywhere=True)))
    assert (both[15, 70] == (255, 0, 0)).all()


def test_png_transparency_is_kept():
    a = np.zeros((20, 20, 4), np.uint8)
    a[5:15, 5:15] = (200, 100, 100, 255)
    out = card_edit.do_fill(Image.fromarray(a, "RGBA"), FillStep(0.5, 0.5, "#0000ff", mode="flat"))
    assert out.mode == "RGBA" and np.asarray(out)[0, 0, 3] == 0 and tuple(np.asarray(out)[10, 10]) == (0, 0, 255, 255)


def test_text_is_drawn_in_its_colour_and_box():
    _app()
    card = Image.new("RGB", (600, 400), "white")
    step = TextStep(box=(0.1, 0.1, 0.9, 0.5), text="Hello December", family="Sans Serif", size=10, bold=True,
                    italic=False, colour="#c00000", align="center", spacing=1.2)
    out = np.asarray(card_edit.apply_steps(card, [step], 300 / 72))
    red = np.argwhere((out[:, :, 0] > 150) & (out[:, :, 1] < 80))
    assert len(red) > 200
    assert red[:, 0].min() >= 40 and red[:, 0].max() <= 200  # inside the box's rows
    middle = (red[:, 1].min() + red[:, 1].max()) / 2
    assert abs(middle - 300) < 30  # centred


def test_palette_and_colour_at():
    a = np.zeros((60, 60, 3), np.uint8)
    a[:, :40] = (20, 80, 200)
    a[:, 40:] = (240, 200, 30)
    pic = Image.fromarray(a)
    colours = card_edit.palette(pic, 4)
    assert colours[0] == "#1450c8"  # the biggest first
    assert card_edit.colour_at(pic, 0.9, 0.5) == "#f0c81e"


def _click(widget, pos: QPointF) -> None:
    for kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
        ev = QMouseEvent(kind, pos, widget.mapToGlobal(pos), Qt.MouseButton.LeftButton,
                         Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(widget, ev)


def test_edit_view_fill_text_and_save_a_copy(tmp_path, monkeypatch):
    _app()
    from media_manager import photo_edit
    from media_manager.edit_view import EditView
    from media_manager.settings import MediaSettings

    settings = MediaSettings.load(tmp_path / "media.json")
    path = tmp_path / "Day 3.jpg"
    _card().save(path, quality=95, dpi=(300, 300))

    view = EditView()
    view.resize(900, 700)
    view.card.use_settings(settings)
    view.load(str(path))
    view.show()
    QApplication.processEvents()
    card = view.card
    assert card.text_btn.isEnabled() and card.fill_btn.isEnabled()

    # Fill: a click on the band recolours it; Undo takes it back; Cancel takes back all since opening.
    card.open_tool("fill")
    card.set_colour("fill", "#3366cc")
    rect = view.view.picture_rect()
    _click(view.view, QPointF(rect.center().x(), rect.top() + rect.height() * 0.05))
    assert len(card.steps) == 1 and isinstance(card.steps[0], FillStep) and view.changed()
    card.undo()
    assert card.steps == []
    _click(view.view, QPointF(rect.center().x(), rect.top() + rect.height() * 0.05))
    card.close_tool()
    assert len(card.steps) == 1

    # The eyedropper takes the colour where it's clicked.
    card.open_tool("text")
    QApplication.processEvents()
    rect = view.view.picture_rect()  # the Text bar moved the card
    card.set_picking(True, card.text_colour)
    _click(view.view, QPointF(rect.center().x(), rect.top() + rect.height() * 0.6))
    assert card.colour("text") == "#ffffff" and card.picking_row is None
    card.set_colour("text", "#802040")
    card.size.setValue(8)  # small enough to fit this little card with any font

    # Text: a click makes a box; typed text is added with Ctrl+Enter (here add_text).
    _click(view.view, QPointF(rect.left() + rect.width() * 0.25, rect.top() + rect.height() * 0.45))
    assert card.editing is not None and card.box.isVisible()
    card.box.edit.setPlainText("Snow day ❄")
    card.add_text()
    text = card.steps[-1]
    assert isinstance(text, TextStep) and text.text == "Snow day ❄" and text.colour == "#802040"
    # Clicking it again opens it for changes (out of the steps until added back).
    fx, fy = (text.box[0] + text.box[2]) / 2, (text.box[1] + text.box[3]) / 2
    _click(view.view, QPointF(rect.left() + rect.width() * fx, rect.top() + rect.height() * fy))
    assert card.editing is not None and card.box.edit.toPlainText() == "Snow day ❄" and len(card.steps) == 1
    # Picked, not typed in (0.7.94): the arrows nudge the box (Shift: 10 px); a letter typed starts typing.
    from PySide6.QtTest import QTest

    assert card.box.picked
    x0, y0 = card.box.box[0], card.box.box[1]
    QTest.keyClick(card.box, Qt.Key.Key_Right)
    QTest.keyClick(card.box, Qt.Key.Key_Down, Qt.KeyboardModifier.ShiftModifier)
    assert abs((card.box.box[0] - x0) * rect.width() - 1) < 0.01
    assert abs((card.box.box[1] - y0) * rect.height() - 10) < 0.01
    assert card.box.edit.toPlainText() == "Snow day ❄"  # (the arrows didn't move a typing cursor)
    # 0.7.154 (the user: the arrows didn't nudge): after the Text bar's size or font is changed the keyboard goes
    # back to the box, so the arrows nudge it (they went to the size box)
    view.activateWindow()
    card.size.setFocus()
    QApplication.processEvents()
    card.size.editingFinished.emit()
    QApplication.processEvents()
    assert QApplication.focusWidget() is card.box
    x1 = card.box.box[0]
    QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_Right)
    assert card.box.box[0] > x1
    card.font.setFocus()
    card.font.activated.emit(0)
    QApplication.processEvents()
    assert QApplication.focusWidget() is card.box
    card.box.nudge(-1, 0)
    QTest.keyClick(card.box, Qt.Key.Key_Exclam, Qt.KeyboardModifier.NoModifier)
    assert not card.box.picked and card.box.edit.toPlainText() == "Snow day ❄!"
    card.box.edit.setPlainText("Snow day ❄")
    assert view.foot_shown() == "text"
    card.done_text.click()  # Done: adds it back and closes Text, so Save shows again
    assert len(card.steps) == 2 and card.tool == "" and view.foot_shown() == "main"

    # The colours and the font stay for next time.
    again = MediaSettings.load(tmp_path / "media.json")
    assert again.card_text["colour"] == "#802040" and again.card_fill["colour"] == "#3366cc"
    assert "#802040" in again.card_recent

    # Save: a copy "- journaled", the blank card as it was.
    before = path.read_bytes()
    out = photo_edit.save_edit(str(path), view.adjustments(), steps=card.all_steps(), dpi=card.dpi)
    assert out == str(tmp_path / "Day 3 - journaled.jpg") and path.read_bytes() == before
    saved = np.asarray(Image.open(out).convert("RGB")).astype(int)
    assert abs(saved[:30, :, 2].mean() - 0xCC) < 12  # the band is blue now
    assert ((abs(saved[40:] - (0x80, 0x20, 0x40)).sum(2)) < 90).sum() > 30  # the text is on it
    view.close()


def test_photo_panel_shows_a_photos_colours(tmp_path):
    _app()
    from media_manager.card_tools import PhotoPanel

    a = np.zeros((60, 90, 3), np.uint8)
    a[:, :60] = (200, 30, 40)
    pic = tmp_path / "photo.jpg"
    Image.fromarray(a).save(pic, quality=95)
    panel = PhotoPanel()
    picked = []
    panel.picked.connect(picked.append)
    assert panel.show_photo(str(pic)) and not panel.isHidden()
    swatches = [panel.swatches.itemAt(i).widget() for i in range(panel.swatches.count())]
    swatches = [w for w in swatches if w is not None]
    assert swatches
    swatches[0].click()
    assert picked and picked[0].startswith("#")
    r, g, b = card_edit.hex_rgb(picked[0])
    assert r > 150 and g < 80  # the photo's main colour: the red
    assert not panel.show_photo(str(tmp_path / "missing.jpg"))


def _drag(widget, start: QPointF, end: QPointF) -> None:
    def send(kind, pos, buttons):
        ev = QMouseEvent(kind, pos, widget.mapToGlobal(pos), Qt.MouseButton.LeftButton, buttons,
                         Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(widget, ev)

    send(QEvent.Type.MouseButtonPress, start, Qt.MouseButton.LeftButton)
    mid = QPointF((start.x() + end.x()) / 2, (start.y() + end.y()) / 2)
    for pos in (mid, end):
        send(QEvent.Type.MouseMove, pos, Qt.MouseButton.LeftButton)
    send(QEvent.Type.MouseButtonRelease, end, Qt.MouseButton.NoButton)


def test_picture_boxes_keep_their_shape():
    box = card_edit.place_picture((300, 400), (100, 100), (0.5, 0.5))
    assert abs((box[2] - box[0]) * 300 - 100) < 0.01 and abs((box[3] - box[1]) * 400 - 100) < 0.01  # 1/3 of 300
    bigger = card_edit.resize_box(box, "br", 0.1, 0.0, (300, 400))
    assert bigger[:2] == box[:2]  # the opposite corner stays
    w, h = (bigger[2] - bigger[0]) * 300, (bigger[3] - bigger[1]) * 400
    assert abs(w - 130) < 0.01 and abs(h - 130) < 0.01  # still square
    smaller = card_edit.resize_box(box, "tl", 0.5, 0.5, (300, 400))
    assert abs(smaller[2] - box[2]) < 1e-9 and (smaller[2] - smaller[0]) * 300 >= 12 - 1e-6
    moved = card_edit.move_box(box, 2.0, -2.0)  # its middle stays on the card
    assert (moved[0] + moved[2]) / 2 == 1.0 and (moved[1] + moved[3]) / 2 == 0.0


def test_a_picture_is_put_on_a_card(tmp_path):
    qr = tmp_path / "qr.png"
    pic = Image.new("RGBA", (20, 20), (0, 0, 0, 0))
    pic.paste((10, 10, 10, 255), (0, 0, 10, 20))  # left half black, right half see-through
    pic.save(qr)
    card = Image.new("RGB", (200, 100), (250, 240, 230))
    out = card_edit.apply_steps(card, [card_edit.PictureStep(str(qr), (0.5, 0.0, 1.0, 1.0))], 1.0)
    assert out.mode == "RGB" and out.size == (200, 100)
    assert out.getpixel((110, 50)) == (10, 10, 10)        # the picture's black half
    assert out.getpixel((190, 50)) == (250, 240, 230)     # its see-through half shows the card
    assert out.getpixel((50, 50)) == (250, 240, 230)      # outside it


def test_edit_view_puts_a_picture_on_a_card(tmp_path, monkeypatch):
    _app()
    from media_manager import photo_edit
    from media_manager.edit_view import EditView

    path = tmp_path / "Day 4.jpg"
    _card().save(path, quality=95, dpi=(300, 300))
    qr = tmp_path / "qr.png"
    Image.new("RGB", (50, 50), (20, 160, 60)).save(qr)
    view = EditView()
    view.resize(900, 700)
    view.load(str(path))
    view.show()
    QApplication.processEvents()
    card = view.card
    assert card.picture_btn.isEnabled()
    assert card.add_picture(str(qr), (0.5, 0.5))
    QApplication.processEvents()
    assert card.tool == "picture" and card.chosen == 0 and card.picture_bar.isVisibleTo(view)
    step = card.steps[0]
    rect = view.view.picture_rect()
    box = step.box
    # Drag it to the right, then its bottom-right corner out: it moves, then grows square.
    start = QPointF(rect.left() + rect.width() * (box[0] + box[2]) / 2,
                    rect.top() + rect.height() * (box[1] + box[3]) / 2)
    _drag(view.view, start, QPointF(start.x() + rect.width() * 0.1, start.y()))
    assert abs(step.box[0] - (box[0] + 0.1)) < 0.01 and abs(step.box[1] - box[1]) < 0.01
    moved = step.box
    corner = QPointF(rect.left() + rect.width() * moved[2], rect.top() + rect.height() * moved[3])
    _drag(view.view, corner, QPointF(corner.x() + 30, corner.y() + 30))
    w, h = (step.box[2] - step.box[0]) * rect.width(), (step.box[3] - step.box[1]) * rect.height()
    assert abs(w - h) < 1.5 and w > (moved[2] - moved[0]) * rect.width() + 20
    assert step.box[:2] == moved[:2]
    assert view.changed()
    out = photo_edit.save_edit(str(path), view.adjustments(), steps=card.all_steps(), dpi=card.dpi)
    with Image.open(out) as im:
        x0, y0, x1, y1 = step.box
        cx, cy = (x0 + x1) / 2 * im.width, (y0 + y1) / 2 * im.height
        r, g, b = im.convert("RGB").getpixel((int(cx), int(cy)))
        assert g > 130 and r < 60  # the green picture on the saved copy
    # Delete takes the chosen one off.
    card.remove_picture()
    assert card.steps == [] and card.chosen == -1
    view.close()


def test_a_moved_box_snaps_to_the_cards_middle():
    box, centred = card_edit.snap_centre((0.2, 0.1, 0.79, 0.3), 0.02, 0.02)
    assert centred == (True, False)  # 0.005 off left-right: snapped; far off top-bottom: not
    assert abs((box[0] + box[2]) / 2 - 0.5) < 1e-9 and box[1] == 0.1
    assert card_edit.is_centred(box) == (True, False)
    assert card_edit.snap_centre((0.0, 0.4, 0.5, 0.6), 0.02, 0.02)[1] == (False, True)


def test_text_snaps_by_its_words():
    _app()
    step = TextStep(box=(0.0, 0.0, 0.8, 0.2), text="Hi", size=12, align="left")
    box, centred = card_edit.snap_text(step, (0.1, 0.39, 0.9, 0.59), (400, 400), 30, 400)
    left, used, height = card_edit.text_extent(step, 30, 0.8 * 400)
    assert centred == (True, True) and abs(box[0] * 400 + left + used / 2 - 200) < 1e-6
    assert abs(box[1] * 400 + height / 2 - 200) < 1e-6


def test_edit_text_one_word_bold_copy_paste_and_dragging_the_box(tmp_path):
    _app()
    from PySide6.QtGui import QTextCursor

    from media_manager.edit_view import EditView

    path = tmp_path / "Day 5.jpg"
    _card().save(path, quality=95, dpi=(300, 300))
    view = EditView()
    view.resize(900, 700)
    view.load(str(path))
    view.show()
    QApplication.processEvents()
    card = view.card
    card.open_tool("text")
    QApplication.processEvents()
    rect = view.view.picture_rect()
    card.size.setValue(8)
    _click(view.view, QPointF(rect.left() + rect.width() * 0.2, rect.top() + rect.height() * 0.3))
    assert card.editing is not None
    card.box.edit.setPlainText("Snow day")

    # Just "day" bold: the B button works on the words selected; the rest stays as it was.
    cursor = card.box.edit.textCursor()
    cursor.setPosition(5)
    cursor.setPosition(8, QTextCursor.MoveMode.KeepAnchor)
    card.box.edit.setTextCursor(cursor)
    card.bold.click()
    assert not card.bold.isChecked()
    # (changing the size keeps it)
    card.size.setValue(9)
    assert card.box.spans() == ((5, 8, True, False),)

    # Ctrl+C with nothing selected copies the whole box; Ctrl+V pastes it a little lower, open to move.
    cursor.clearSelection()
    card.box.edit.setTextCursor(cursor)
    card.copy_box()
    first_box = card.box.box
    assert card.paste_box()
    assert len(card.steps) == 1 and card.steps[0].spans == ((5, 8, True, False),) and card.steps[0].size == 9
    assert card.editing is not None and card.box.edit.toPlainText() == "Snow day"
    assert abs(card.box.box[1] - first_box[1] - 0.04) < 1e-6
    doc = card_edit.text_document(card.steps[0], 30, 400)
    block = doc.begin()
    weights = {f.fragment().text(): f.fragment().charFormat().fontWeight() >= 600 for f in block}
    assert weights.get("day") is True and weights.get("Snow ") is False

    # Pressing just outside the box being typed holds its frame: it moves, no new box.
    geo = card.box.geometry()
    before = card.box.box
    _drag(view.view, QPointF(geo.left() - 6, geo.center().y()), QPointF(geo.left() + 34, geo.center().y()))
    assert card.editing is not None and card.box.box[0] > before[0] + 0.02
    # A click away from it closes it: no new empty box.
    _click(view.view, QPointF(rect.right() - 5, rect.bottom() - 5))
    assert card.editing is None and len(card.steps) == 2
    QApplication.clipboard().clear()  # (Windows: the app's own data left on the clipboard crashed Python's exit)
    view.close()


def test_a_picture_s_drop_shadow(tmp_path):
    """0.7.168 (the user's request): dark below and right of the picture, in its own shape, nothing above or left; the
    same in Edit (PIL) and Fill (Qt), and at any size."""
    _app()
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QColor, QImage, QPainter

    from media_manager import template_paint

    path = tmp_path / "star.png"
    pic = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
    pic.paste((200, 40, 40, 255), (0, 0, 20, 40))  # the right half is see-through: no shadow of it
    pic.save(path)
    box = (0.25, 0.25, 0.75, 0.75)
    step = card_edit.PictureStep(str(path), box, shadow=(60, 80))

    def edit(size, s=step):
        return card_edit.apply_steps(Image.new("RGB", (size, size), "white"), [s], 1.0)

    def fill(size):
        canvas = QImage(size, size, QImage.Format.Format_RGB32)
        canvas.fill(QColor("white"))
        p = QPainter(canvas)
        template_paint.draw_pictures(p, QRectF(0, 0, size, size), [(step, template_paint.to_qimage(pic))])
        p.end()
        return canvas

    big, qt = edit(800), fill(800)
    for x, y in ((300, 610), (410, 400), (300, 190), (190, 400), (700, 400), (300, 630)):
        assert abs(big.getpixel((x, y))[0] - qt.pixelColor(x, y).red()) <= 6, (x, y)
    assert big.getpixel((300, 300)) == (200, 40, 40)  # the picture itself, on top
    below, above = big.getpixel((300, 610))[0], big.getpixel((300, 185))[0]
    assert below < 130 and above > 225 and big.getpixel((700, 400)) == (255, 255, 255)
    assert abs(below - edit(400).getpixel((150, 305))[0]) < 12  # (the preview looks like the saved card)
    from dataclasses import replace

    assert edit(800, replace(step, shadow=(60, 20))).getpixel((300, 610))[0] > below + 50
    assert edit(800, replace(step, shadow=None)).getpixel((300, 610)) == (255, 255, 255)
    off = replace(step, box=(-0.2, 0.7, 0.3, 1.2))  # hanging off the card: still drawn
    assert edit(200, off).size == (200, 200)


def test_edit_s_shadow_button_and_sliders(tmp_path):
    _app()
    from media_manager.edit_view import EditView

    path, qr = tmp_path / "Day 4.jpg", tmp_path / "qr.png"
    _card().save(path, quality=95)
    Image.new("RGB", (50, 50), (20, 160, 60)).save(qr)
    view = EditView()
    view.resize(900, 700)
    view.load(str(path))
    view.show()
    card = view.card
    shadow = card.shadow
    card.add_picture(str(qr), (0.3, 0.5))
    assert shadow.switch.isEnabled() and not shadow.switch.isChecked() and card.steps[0].shadow is None
    assert not shadow.sliders[0].isVisibleTo(view)
    shadow.switch.click()
    assert card.steps[0].shadow == card_edit.SHADOW and shadow.sliders[0].isVisibleTo(view)
    shadow.sliders[0].setValue(70)
    assert card.steps[0].shadow == (70, card_edit.SHADOW[1]) and shadow.numbers[0].text() == "70"
    card.add_picture(str(qr), (0.7, 0.5))  # the next one starts without; the first keeps its own
    assert not shadow.switch.isChecked() and [s.shadow for s in card.steps] == [(70, 45), None]
    card.chosen = 0
    card._picture_buttons()
    assert shadow.switch.isChecked() and shadow.sliders[0].value() == 70 and card.steps[0].shadow == (70, 45)
    shadow.switch.click()
    assert card.steps[0].shadow is None
    card.undo()
    assert not shadow.switch.isEnabled()
    view.close()
