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
    card.close_tool()  # adds it back
    assert len(card.steps) == 2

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
