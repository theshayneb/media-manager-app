"""A Photo Template's layers (template_layers) and drawing a card from them (template_paint, the Fill view)."""

import time
from datetime import datetime
from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from media_manager import template_fill, template_layers, template_paint
from media_manager.template_fill import Placement

psd_tools = pytest.importorskip("psd_tools")


def _psd(path):
    """A 300 × 400 template: paper, a round photo spot ("clip photo"), a red banner over the spot's bottom."""
    from psd_tools import PSDImage
    from psd_tools.api.layers import PixelLayer

    psd = PSDImage.new("RGBA", (300, 400))  # (RGBA: its layers keep their transparency)
    psd.append(PixelLayer.frompil(Image.new("RGBA", (300, 400), (240, 230, 220, 255)), psd, "Background paper", 0, 0))
    spot = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
    ImageDraw.Draw(spot).ellipse((0, 0, 199, 199), fill=(200, 200, 200, 255))
    psd.append(PixelLayer.frompil(spot, psd, "clip photo", 50, 50))
    psd.append(PixelLayer.frompil(Image.new("RGBA", (300, 40), (179, 58, 58, 255)), psd, "banner", 220, 0))
    psd.save(str(path))
    return str(path)


def test_pieces_and_a_card_drawn_from_them(tmp_path):
    QApplication.instance() or QApplication([])
    path = _psd(tmp_path / "3x4 - Round.psd")
    layers = template_layers.read(path, root=tmp_path / "cache")
    assert layers.size == (300, 400) and layers.layered
    assert [k for k, _n in layers.pieces] == ["slab", "spot", "slab"]  # paper + spot's grey, the photo, the banner
    assert layers.spot_boxes == [(50, 50, 250, 250)] and layers.spots[0].shape == "square"
    again = template_layers.read(path, root=tmp_path / "cache")  # from the cache
    assert again.pieces == layers.pieces and again.slab_at == layers.slab_at

    blue = QImage(400, 400, QImage.Format.Format_RGB32)
    blue.fill(0x1E50C8)
    card = template_paint.to_pil(template_paint.render(layers, [Placement("p.jpg")], {"p.jpg": blue}, [], [], 75))
    assert card.size == (300, 400)
    assert card.getpixel((150, 120))[:3] == (30, 80, 200)       # inside the round spot: the photo
    assert card.getpixel((60, 60))[:3] == (240, 230, 220)       # the spot's corner, outside its circle: the paper
    assert card.getpixel((150, 240))[:3] == (179, 58, 58)       # the banner stays over the photo
    assert card.getpixel((10, 10))[:3] == (240, 230, 220)


def test_a_flat_template_is_one_picture_with_rectangle_spots(tmp_path):
    from media_manager.layouts import Pocket

    path = tmp_path / "3x4 - Flat.png"
    Image.new("RGB", (300, 400), (250, 250, 250)).save(path)
    layers = template_layers.read(str(path), [Pocket(0.1, 0.1, 0.5, 0.5, "square")], root=tmp_path / "cache")
    assert not layers.layered and [k for k, _n in layers.pieces] == ["slab", "spot"]
    assert layers.spot_boxes == [(30, 40, 180, 240)]


def test_a_text_layer_is_read_with_its_style():
    style = {"Font": 0, "FontSize": 37.5, "AutoLeading": False, "Leading": 75.0, "Tracking": 100, "FontCaps": 2,
             "FillColor": {"Type": 1, "Values": [1.0, 0.157, 0.16, 0.16]}}
    layer = SimpleNamespace(
        text="day of thanks", transform=(1.0, 0.0, 0.0, 1.0, 273.3, 613.3),
        resource_dict={"FontSet": [{"Name": "'Montserrat-Regular'"}],
                       "StyleSheetSet": [{"StyleSheetData": {"Font": 0, "FontSize": 12.0, "AutoLeading": True}}],
                       "ParagraphSheetSet": [{"Properties": {"Justification": 0}}]},
        engine_dict={"StyleRun": {"RunArray": [{"StyleSheet": {"StyleSheetData": style}}]},
                     "ParagraphRun": {"RunArray": [{"ParagraphSheet": {"Properties": {"Justification": 2}}}]},
                     "Rendered": {"Shapes": {"Children": [{"ShapeType": 0}]}}})
    info = template_layers._text_info(layer)
    assert info.font == "Montserrat-Regular" and info.size == 37.5 and info.caps and info.tracking == 100
    assert info.colour == "#282929" and info.align == "center" and info.point and info.anchor == (273.3, 613.3)
    box = dict(layer.engine_dict)
    box["Rendered"] = {"Shapes": {"Children": [{"ShapeType": 1, "Cookie": {"Photoshop": {
        "BoxBounds": [0, 0, 500, 1300]}}}]}}
    layer.engine_dict = box
    info = template_layers._text_info(layer)
    assert not info.point and info.box == (273.3, 613.3, 773.3, 1913.3)


def test_print_size_frame_and_card_names():
    assert template_fill.default_size("6x4 - Dunia - October 1 - 2", (3600, 2400)) == "6x4"
    assert template_fill.default_size("4x6 - Turned", (3600, 2400)) == "6x4"  # the name turned, like the template
    assert template_fill.default_size("3x4 - Day of Thanks", (900, 1200)) == "3x4"
    assert template_fill.default_size("Untitled", (1000, 1000)) in ("2x2", "4x4")
    x0, y0, x1, y1 = template_fill.print_box((900, 1200), 0.5)  # a tall frame on a 3x4: all the height
    assert (y0, y1) == (0, 1200) and x1 - x0 == 600 and x0 == 150
    assert template_fill.print_box((900, 1200), 0.5, (0.0, 0.5))[0] == 0
    when = datetime(2026, 12, 6)
    assert template_fill.card_name("T/3x4 - Joy.psd", when, "3x4") == "3x4 - Joy - 12-06-2026.jpg"
    assert template_fill.card_name("T/4x6 - Joy.psd", when, "6x4") == "6x4 - Joy - 12-06-2026.jpg"
    assert template_fill.card_name("T/Joy.psd", when, "2x2") == "2x2 - Joy - 12-06-2026.jpg"


def _wait(cond, seconds=10.0):
    end = time.time() + seconds
    while time.time() < end:
        QApplication.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return cond()


def test_fill_view_reads_the_layers_and_saves_a_print_copy(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    from media_manager import layouts
    from media_manager.template_fill_window import FillView, make_card

    monkeypatch.setattr(template_layers, "cache_root", lambda: tmp_path / "cache")
    path = _psd(tmp_path / "3x4 - Round.psd")
    photo = tmp_path / "p.jpg"
    Image.new("RGB", (600, 400), (30, 80, 200)).save(photo)
    template = layouts.Template("3x4 - Round", path, "3x4", layouts.psd_spots(path))
    view = FillView()
    view.resize(1000, 800)
    view.show()
    view.load(template, [str(photo)], [])
    assert view.chosen_size().name == "3x4" and view.border.isChecked()
    assert _wait(lambda: view.layers is not None and view.photo_image(str(photo)) is not None)
    assert view.layers.layered and view.dpi == 100  # 300 px / 3 in
    assert not view.text_panel.scroll.isVisibleTo(view)  # no live text in this one
    assert view.text_panel.layers_box.isVisibleTo(view)  # but its picture layers (0.7.88)
    assert view.grab() is not None
    view.size_buttons["2x2"].setChecked(True)
    assert view.frame_movable()  # a square frame on a 3x4: it moves up and down
    view.size_buttons["3x4"].setChecked(True)
    dest = make_card(path, view.spots, view.places, view.layers, view.steps, view.areas, view.dpi,
                     view.chosen_size(), True, view.print_box(), str(tmp_path / "Project Life"),
                     datetime(2026, 12, 6, 9), "", None)
    assert dest.endswith("3x4 - Round - 12-06-2026.jpg")
    with Image.open(dest) as im:
        assert im.size == (1782, 2340)
        assert im.getpixel((10, 10)) == (255, 255, 255)  # the white border
        r, g, b = im.getpixel((891, 800))  # the photo in the round spot
        assert b > 150 and r < 80
    view.close()


def test_text_panel_changes_a_templates_text(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    from media_manager import layouts
    from media_manager.template_fill_window import FillView

    monkeypatch.setattr(template_layers, "cache_root", lambda: tmp_path / "cache")
    path = tmp_path / "3x4 - Words.png"
    Image.new("RGB", (300, 400), (250, 250, 250)).save(path)
    template = layouts.Template("3x4 - Words", str(path), "3x4", [layouts.Pocket(0.1, 0.1, 0.8, 0.4, "wide")])
    view = FillView()
    view.resize(1100, 800)
    view.show()
    view.load(template, [], [])
    assert _wait(lambda: view.layers is not None)
    # (as if the template had a live text layer: "hello", drawn by Photoshop at 100, 300)
    layers = view.layers
    Image.new("RGBA", (60, 20), (40, 40, 40, 255)).save(f"{layers.folder}/text0.png")
    layers.texts = [template_layers.TextInfo("hello", "NoSuchFont-Regular", 20.0, "#282828", "left", 100, True,
                                             0.0, point=True, anchor=(100.0, 318.0), shown=(100, 300, 160, 320))]
    layers.pieces = [*layers.pieces, ("text", 0)]
    view.pictures = template_paint.Pictures(layers)
    view.areas = template_paint.text_areas(layers, view.dpi)
    view.steps = [a.step for a in view.areas]
    view.text_panel.fill()
    panel = view.text_panel
    assert panel.isVisibleTo(view) and len(panel.edits) == 1 and panel.current == 0
    assert "NoSuchFont-Regular" in panel.missing.text()
    assert view.steps[0].caps and view.steps[0].tracking == 100 and abs(panel.size.value() - 20 * 72 / 100) < 0.1
    shown = view.canvas.text_rect(0)
    panel.edits[0].setPlainText("Thanksgiving")
    assert view.steps[0].text == "Thanksgiving" and view.steps[0] != view.areas[0].step
    assert view.canvas.text_rect(0).width() > shown.width()  # longer, drawn by Qt now
    from PySide6.QtGui import QTextCursor

    cursor = panel.edits[0].textCursor()  # one word bold: select it, then B
    cursor.setPosition(0)
    cursor.setPosition(6, QTextCursor.MoveMode.KeepAnchor)
    panel.edits[0].setTextCursor(cursor)
    panel.bold.click()
    assert not view.steps[0].bold and view.steps[0].spans == ((0, 6, True, False),) and not panel.bold.isChecked()
    cursor.clearSelection()
    panel.edits[0].setTextCursor(cursor)
    panel.bold.click()
    assert view.steps[0].bold and view.steps[0].spans == ()  # all of it bold now
    assert view.grab() is not None
    panel.reset()
    assert view.steps[0] == view.areas[0].step and panel.edits[0].toPlainText() == "hello"
    # 0.7.89: the text taken off whole ("Layers on this card"): no words, no box, no edit box; Bring back
    box = view.text_panel.layers_box
    view.text_panel.layers_box.fill()
    assert box.isVisibleTo(view) and box.rows.count() == 1  # Text: "hello"
    view.remove(("text", 0))
    assert view.steps[0].text == "" and not panel.edits[0].isVisibleTo(view) and panel.current == -1
    assert view.canvas.text_at(view.canvas.text_rect(0).center()) == -1  # its box can't be clicked
    card = template_paint.to_pil(template_paint.render(view.layers, [], {}, view.steps, view.areas, view.dpi))
    assert card.getpixel((120, 310))[:3] == (250, 250, 250)  # nothing drawn where "hello" was
    view.bring_back(("text", 0))
    assert view.steps[0] == view.areas[0].step and panel.edits[0].isVisibleTo(view)
    view.close()


def test_fill_view_moves_text_and_puts_pictures_on_the_card(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    from dataclasses import replace

    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    from media_manager import layouts
    from media_manager.template_fill_window import FillView, make_card

    def drag(widget, start, end):
        for kind, pos, buttons in ((QEvent.Type.MouseButtonPress, start, Qt.MouseButton.LeftButton),
                                   (QEvent.Type.MouseMove, end, Qt.MouseButton.LeftButton),
                                   (QEvent.Type.MouseButtonRelease, end, Qt.MouseButton.NoButton)):
            QApplication.sendEvent(widget, QMouseEvent(kind, pos, widget.mapToGlobal(pos), Qt.MouseButton.LeftButton,
                                                       buttons, Qt.KeyboardModifier.NoModifier))

    monkeypatch.setattr(template_layers, "cache_root", lambda: tmp_path / "cache")
    path = _psd(tmp_path / "3x4 - Round.psd")
    photo = tmp_path / "p.jpg"
    Image.new("RGB", (600, 400), (30, 80, 200)).save(photo)
    qr = tmp_path / "qr.png"
    Image.new("RGB", (40, 40), (20, 160, 60)).save(qr)
    template = layouts.Template("3x4 - Round", path, "3x4", layouts.psd_spots(path))
    view = FillView()
    view.resize(1100, 800)
    view.show()
    view.load(template, [str(photo)], [])
    assert _wait(lambda: view.layers is not None and view.photo_image(str(photo)) is not None)
    canvas = view.canvas

    # A picture: put on the card (top left), chosen, listed; dragged, a corner pulled out (square kept).
    assert view.add_picture(str(qr), (0.2, 0.15))
    assert canvas.picked == 0 and view.pictures_box.isVisibleTo(view) and view.side.isVisibleTo(view)
    r = canvas.extra_rect(0)
    before = view.extras[0].box
    drag(canvas, r.center(), r.center() + QPointF(20, 10))
    after = view.extras[0].box
    page = canvas.page_rect()
    assert abs((after[0] - before[0]) * page.width() - 20) < 1 and abs((after[1] - before[1]) * page.height() - 10) < 1
    r = canvas.extra_rect(0)
    drag(canvas, r.bottomRight(), r.bottomRight() + QPointF(30, 0))
    r2 = canvas.extra_rect(0)
    assert abs(r2.width() - r2.height()) < 1.5 and r2.width() > r.width() + 20 and r2.topLeft() == r.topLeft()

    # A (pretend) live text: dragged by its middle it moves; its right handle makes it narrower.
    layers = view.layers
    Image.new("RGBA", (60, 20), (40, 40, 40, 255)).save(f"{layers.folder}/text0.png")
    layers.texts = [template_layers.TextInfo("hello there", "NoSuchFont-Regular", 20.0, "#282828", "left", 0, False,
                                             0.0, point=False, box=(20, 300, 280, 360), shown=(20, 300, 140, 320))]
    layers.pieces = [*layers.pieces, ("text", 0)]
    view.pictures = template_paint.Pictures(layers)
    view.areas = template_paint.text_areas(layers, view.dpi)
    view.steps = [a.step for a in view.areas]
    view.text_panel.fill()
    view.changed()
    QApplication.processEvents()
    box = view.steps[0].box
    middle = canvas.text_rect(0).center()
    drag(canvas, middle, middle + QPointF(0, -30))
    moved = view.steps[0].box
    assert canvas.centred == (False, False)  # (cleared when let go)
    assert abs((box[1] - moved[1]) * page.height() - 30) < 1 and abs(moved[0] - box[0]) < 1e-6
    assert view.text_panel.current == 0 and view.steps[0] != view.areas[0].step
    # Moved near the card's middle, it snaps there (the green lines while dragging).
    # Moved near the card's middle, its words (not its box: left-aligned here) snap there.
    view.steps[0] = replace(view.steps[0], box=(box[0] + 0.1, *box[1:]))
    words = canvas.text_rect(0)
    grab = words.center()
    drag(canvas, grab, grab + (page.center() - words.center()) + QPointF(4, -3))
    words = canvas.text_rect(0)
    assert abs(words.center().x() - page.center().x()) < 0.75 and abs(words.center().y() - page.center().y()) < 0.75
    assert canvas.centred == (False, False)
    view.steps[0] = replace(view.steps[0], box=moved)
    edge = canvas.text_box_rect(0).adjusted(-4, -4, 4, 4)
    drag(canvas, QPointF(edge.right(), edge.center().y()), QPointF(edge.right() - 50, edge.center().y()))
    assert abs((moved[2] - view.steps[0].box[2]) * page.width() - 50) < 1 and view.steps[0].box[0] == moved[0]
    view.text_panel.reset()
    assert view.steps[0].box == box  # back where the template had it
    assert view.grab() is not None

    # Its shadow (0.7.168): under "Pictures on this card", for the chosen picture; kept when it's moved.
    shadow = view.pictures_box.shadow
    view.canvas.picked = -1
    view.changed()
    assert not shadow.switch.isEnabled()
    view.pick_picture(0)
    shadow.switch.click()
    shadow.sliders[1].setValue(90)
    assert view.extras[0].shadow[1] == 90 and view.grab() is not None
    drag(canvas, canvas.extra_rect(0).center(), canvas.extra_rect(0).center() + QPointF(5, 5))
    assert view.extras[0].shadow[1] == 90 and shadow.switch.isChecked()

    # Saved: the picture on top of the card at its place.
    step = view.extras[0]
    dest = make_card(path, view.spots, view.places, view.layers, view.steps, view.areas, view.dpi,
                     view.chosen_size(), False, view.print_box(), str(tmp_path / "PL"), datetime(2026, 12, 6, 9), "",
                     None, list(view.extras))
    with Image.open(dest) as im:
        x0, y0, x1, y1 = step.box
        r, g, b = im.convert("RGB").getpixel((int((x0 + x1) / 2 * im.width), int((y0 + y1) / 2 * im.height)))
        assert g > 130 and r < 60
    # Taken off again: Delete.
    canvas.setFocus()
    view.remove_picture(0)
    assert view.extras == [] and canvas.picked == -1 and not view.pictures_box.isVisibleTo(view)
    view.close()


def test_layers_on_this_card_take_a_layer_off(tmp_path, monkeypatch):
    """0.7.88 (the user's approved mock-up): a picture layer taken off this card only; Ctrl+Z / Bring back."""
    QApplication.instance() or QApplication([])
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent

    from media_manager import layouts
    from media_manager.template_fill_window import FillView, make_card

    monkeypatch.setattr(template_layers, "cache_root", lambda: tmp_path / "cache")
    path = _psd(tmp_path / "3x4 - Round.psd")
    layers = template_layers.read(path)
    assert [p.name for p in layers.parts] == ["banner", "Background paper"]  # top first; not the photo spot
    assert layers.part_picture(0).getpixel((5, 5))[:3] == (179, 58, 58)
    gone = template_layers.without(path, layers, {0})
    blue = QImage(400, 400, QImage.Format.Format_RGB32)
    blue.fill(0x1E50C8)
    card = template_paint.to_pil(template_paint.render(gone, [], {}, [], [], 75))
    assert card.getpixel((10, 240))[:3] == (240, 230, 220)  # the banner's place: the paper now
    assert card.getpixel((10, 10))[:3] == (240, 230, 220)
    assert template_layers.without(path, layers, {0}).slab_files == gone.slab_files  # (cached)
    assert template_layers.without(path, layers, set()).slab_files == {}

    template = layouts.Template("3x4 - Round", path, "3x4", layouts.psd_spots(path))
    view = FillView()
    view.resize(1000, 800)
    view.show()
    view.load(template, [], [])
    assert _wait(lambda: view.base_layers is not None)
    box = view.text_panel.layers_box
    assert box.isVisibleTo(view) and box.rows.count() == 2
    # Bug 44: a long name is cut with … — the list never scrolls sideways or clips its rows
    from PySide6.QtWidgets import QLabel

    name = next(lb for lb in box.holder.findChildren(QLabel) if lb.toolTip() == "banner")
    name.full = name.full * 20
    name.resize(120, name.height())
    assert name.text().endswith("…") and not box.scroll.horizontalScrollBar().isVisible()
    view.hover_part(0)
    assert view.part_rect(0) is not None and view.grab() is not None  # outlined on the card
    view.remove_part(0)
    assert _wait(lambda: view.layers is not view.base_layers and 1 in view.layers.slab_files)
    assert view.base_layers.slab_files == {}  # the template's own pieces untouched
    dest = make_card(path, view.spots, view.places, view.layers, view.steps, view.areas, view.dpi,
                     view.chosen_size(), False, view.print_box(), str(tmp_path / "Project Life"),
                     datetime(2026, 12, 6, 9), "", None)
    with Image.open(dest) as im:
        w, h = im.size
        assert im.getpixel((round(w * 0.03), round(h * 0.6)))[:3] == (240, 230, 220)  # no banner on the card
    view.setFocus()
    QApplication.sendEvent(view, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier))
    assert view.removed == set()
    assert _wait(lambda: view.layers.slab_files == {})  # the banner back
    view.close()


def test_photo_strip_photos_never_overlap():
    """Bug 41: photos of other shapes arriving later were drawn on top of each other in "Photos to choose from"."""
    QApplication.instance() or QApplication([])
    from PySide6.QtGui import QIcon, QPixmap
    from PySide6.QtWidgets import QListWidgetItem

    from media_manager.template_fill_window import PhotoStrip

    strip = PhotoStrip()
    strip.resize(600, 100)
    strip.show()
    for _ in range(4):
        strip.addItem(QListWidgetItem())
    for n, (w, h) in enumerate(((40, 96), (96, 72), (30, 30), (96, 40))):  # tall, wide, small, very wide
        pix = QPixmap(w, h)
        pix.fill()
        strip.item(n).setIcon(QIcon(pix))
    QApplication.processEvents()
    rects = [strip.visualItemRect(strip.item(n)) for n in range(4)]
    assert all(not a.intersects(b) for i, a in enumerate(rects) for b in rects[i + 1:])
    assert all(r.width() == rects[0].width() for r in rects)
    strip.close()
