"""Edit's Text and Fill tools (the user's approved mock-ups), for digital scrapbook cards (JPG/PNG).

Text: drag a box on the card and type (it shows as it will look); the box's frame moves it, its handles resize it;
click a text added earlier to change it. Font, size, bold, italic, colour, alignment and line spacing are remembered
until changed (media settings card_text). Fill: Flat fill or Recolour (the colour clicked becomes exactly the colour
picked; the texture stays), Tolerance, All matching, Undo (Ctrl+Z); its own colour and settings (card_fill).
Colours: the swatch (Windows' colour picker), the eyedropper (the card, or the photo beside it), recent colours
(card_recent), and Photo…: a photo shown beside the card, with its main colours as swatches (kept while going from
card to card). Picture: put another picture on the card (Picture…, or dropped from Explorer): drag to move, a corner
to resize (its proportions kept), Delete removes it. The steps themselves are card_edit's; Save makes a copy
(photo_edit.save_edit)."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, replace

from PySide6.QtCore import QEvent, QMimeData, QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QPixmap, QTextBlockFormat, QTextCursor
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QFileDialog,
    QFontComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QSpinBox,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import card_edit, icons
from .card_edit import FillStep, PictureStep, TextStep

TEXT_DEFAULTS = {"family": "Segoe UI", "size": 24, "bold": False, "italic": False, "colour": "#3a2a20",
                 "align": "left", "spacing": 1.15}
FILL_DEFAULTS = {"mode": "recolour", "tolerance": 15, "everywhere": False, "colour": "#d6a0a8"}
RECENT = 8
SPACINGS = ["0.8", "1.0", "1.15", "1.5", "2.0"]
CHECKED = "QToolButton:checked, QPushButton:checked { background: #4a9e98; color: white; }"
EDGE = 7  # the typing box's frame: this wide, its handles drawn on it
GRAB = 14  # a press this near the typing box (outside it) grabs its frame too, rather than closing it
BOX_MIME = "application/x-media-manager-text-box"  # a whole text box copied (Ctrl+C), pasted with Ctrl+V
HANDLE = 9  # a picture's (or a template text's) handles: this big, grabbed this near


def draw_handles(p: QPainter, r: QRectF, sides: bool = False, colour: str = "#4a9e98") -> None:
    """A dashed frame with square handles at its corners (and, with sides, the middle of its left and right)."""
    p.save()
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(colour), 1.5, Qt.PenStyle.DashLine))
    p.drawRect(r)
    p.setPen(QPen(QColor(colour), 1.5))
    p.setBrush(QColor("white"))
    points = [r.topLeft(), r.topRight(), r.bottomLeft(), r.bottomRight()]
    if sides:
        points += [QPointF(r.left(), r.center().y()), QPointF(r.right(), r.center().y())]
    for pt in points:
        p.drawRect(QRectF(pt.x() - HANDLE / 2, pt.y() - HANDLE / 2, HANDLE, HANDLE))
    p.restore()


def handle_at(r: QRectF, pos: QPointF, sides: bool = False) -> str:
    """The handle under pos: "tl", "tr", "bl", "br" (or, with sides, "l", "r"); "" = none."""
    near = HANDLE
    corners = {"tl": r.topLeft(), "tr": r.topRight(), "bl": r.bottomLeft(), "br": r.bottomRight()}
    if sides:
        corners |= {"l": QPointF(r.left(), r.center().y()), "r": QPointF(r.right(), r.center().y())}
    for name, pt in corners.items():
        if abs(pos.x() - pt.x()) <= near and abs(pos.y() - pt.y()) <= near:
            return name
    return ""


SNAP = 8  # px: a box moved this near the card's middle snaps to it (as Edit's crop box)
GREEN = "#3ddc84"


def draw_centre_lines(p: QPainter, page: QRectF, centred: tuple[bool, bool]) -> None:
    """Green lines through the card's middle, the way(s) the box being moved is centred (Edit's crop box's)."""
    cx, cy = centred
    if not (cx or cy):
        return
    p.save()
    p.setPen(QPen(QColor(GREEN), 2))
    if cx:
        mid = page.left() + page.width() / 2
        p.drawLine(QPointF(mid, page.top()), QPointF(mid, page.bottom()))
    if cy:
        mid = page.top() + page.height() / 2
        p.drawLine(QPointF(page.left(), mid), QPointF(page.right(), mid))
    p.restore()


HANDLE_CURSORS = {"tl": Qt.CursorShape.SizeFDiagCursor, "br": Qt.CursorShape.SizeFDiagCursor,
                  "tr": Qt.CursorShape.SizeBDiagCursor, "bl": Qt.CursorShape.SizeBDiagCursor,
                  "l": Qt.CursorShape.SizeHorCursor, "r": Qt.CursorShape.SizeHorCursor}


def _swatch(colour: str, size: int, tip: str = "") -> QToolButton:
    b = QToolButton()
    b.setFixedSize(size, size)
    b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    b.setToolTip(tip or colour)
    b.setStyleSheet(f"QToolButton {{ background: {colour}; border: 1px solid #777; border-radius: 3px; }}")
    return b


class ColourRow(QWidget):
    """Colour: the swatch (choose), the eyedropper, the recent colours, Photo ▾"""

    def __init__(self, tools: "CardTools", which: str):
        super().__init__()
        self.tools, self.which = tools, which
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        row.addWidget(QLabel("Colour"))
        self.current = _swatch("#000000", 26, "Choose a colour")
        self.current.clicked.connect(self.choose)
        row.addWidget(self.current)
        self.pick = QToolButton()
        self.pick.setToolTip("Eyedropper: click the card (or the photo beside it) to take a colour from it")
        icons.put(self.pick, "pick")
        if self.pick.icon().isNull():
            self.pick.setText("Pick")
        self.pick.setCheckable(True)
        self.pick.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.pick.setStyleSheet(CHECKED)
        self.pick.toggled.connect(lambda on: tools.set_picking(on, self))
        row.addWidget(self.pick)
        self.recent_row = QHBoxLayout()
        self.recent_row.setSpacing(3)
        row.addLayout(self.recent_row)
        from . import card_picker

        photo = QPushButton("Photo  ▾")
        photo.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        photo.setToolTip("Show a photo beside the card, to take its colours")
        card_picker.add_photo_menu(photo, lambda path: tools.photo.show_photo(path), tools.choose_photo)
        row.addWidget(photo)

    def show_colour(self, colour: str) -> None:
        self.current.setStyleSheet(f"QToolButton {{ background: {colour}; border: 2px solid #4a9e98; "
                                   "border-radius: 3px; }")
        self.current.setToolTip(f"Choose a colour ({colour})")

    def show_recent(self, colours: list[str]) -> None:
        while self.recent_row.count():
            item = self.recent_row.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for colour in colours[:RECENT]:
            b = _swatch(colour, 18)
            b.clicked.connect(lambda _c=False, c=colour: self.tools.set_colour(self.which, c))
            self.recent_row.addWidget(b)

    def choose(self) -> None:
        colour = QColorDialog.getColor(QColor(self.tools.colour(self.which)), self.tools.view, "Colour")
        if colour.isValid():
            self.tools.set_colour(self.which, colour.name())


class PhotoPanel(QFrame):
    """A photo beside the card (Photo…): click it to take a colour (with the eyedropper on, or any time), or take
    one of its main colours."""

    closed = Signal()
    picked = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setFixedWidth(318)
        self.setStyleSheet("PhotoPanel { background: #24252a; border-radius: 4px; }")
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 8, 8, 8)
        head = QHBoxLayout()
        self.name = QLabel("")
        self.name.setStyleSheet("color: #c8ccd2;")
        head.addWidget(self.name, 1)
        close = QToolButton()
        close.setText("✕")
        close.setToolTip("Close the photo")
        close.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        close.clicked.connect(self.closed.emit)
        head.addWidget(close)
        v.addLayout(head)
        self.picture = QLabel()
        self.picture.setCursor(Qt.CursorShape.CrossCursor)
        self.picture.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.picture.mousePressEvent = self._clicked  # type: ignore[method-assign]
        v.addWidget(self.picture)
        hint = QLabel("Click the photo to take a colour,\nor take one of its colours:")
        hint.setStyleSheet("color: #9aa0a8;")
        v.addWidget(hint)
        self.swatches = QHBoxLayout()
        self.swatches.setSpacing(4)
        v.addLayout(self.swatches)
        v.addStretch(1)
        self.path = ""
        self._shown = QImage()
        self.setVisible(False)

    def show_photo(self, path: str) -> bool:
        from photo_manager.core.thumbs import open_image

        try:
            image = open_image(path, 1200)
        except Exception:  # noqa: BLE001 - not a picture we can open
            return False
        self.path = path
        self.name.setText(os.path.basename(path))
        self.name.setToolTip(path)
        from .edit_view import to_qimage

        self._shown = to_qimage(image).scaledToWidth(300, Qt.TransformationMode.SmoothTransformation)
        self.picture.setPixmap(QPixmap.fromImage(self._shown))
        while self.swatches.count():
            item = self.swatches.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for colour in card_edit.palette(image):
            b = _swatch(colour, 34, f"Use this colour ({colour})")
            b.clicked.connect(lambda _c=False, c=colour: self.picked.emit(c))
            self.swatches.addWidget(b)
        self.swatches.addStretch(1)
        self.setVisible(True)
        return True

    def _clicked(self, event) -> None:  # type: ignore[no-untyped-def]
        pos = event.position().toPoint()
        if 0 <= pos.x() < self._shown.width() and 0 <= pos.y() < self._shown.height():
            self.picked.emit(self._shown.pixelColor(pos).name())


class TextBox(QFrame):
    """The text being typed, on the card where it'll be: a dashed frame (drag it to move the box), handles at the
    corners and sides (drag to resize), the text inside as it'll look."""

    def __init__(self, tools: "CardTools", parent: QWidget):
        super().__init__(parent)
        self.tools = tools
        self.box = (0.1, 0.1, 0.9, 0.5)  # fractions of the picture
        self.edit = QTextEdit(self)
        self.edit.setFrameShape(QFrame.Shape.NoFrame)
        self.edit.setAcceptRichText(False)
        self.edit.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.edit.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.edit.document().setDocumentMargin(0)
        self.edit.viewport().setAutoFillBackground(False)
        self.edit.setStyleSheet("QTextEdit { background: transparent; }")
        self.edit.installEventFilter(self)
        self._drag: tuple[str, QPointF, tuple] | None = None
        self.base = (False, False)  # the bold/italic the whole text is shown in (words can differ: spans)
        # Picked (0.7.94, the user's choice): a text clicked once has its box picked, not typed in: the arrows
        # nudge it (Shift: 10 times as far); a click in it, a double-click or typing a letter starts typing.
        self.picked = False
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setMouseTracking(True)
        self.hide()

    def pick(self) -> None:
        self.picked = True
        self.setFocus()

    def type_in(self) -> None:
        self.picked = False
        self.edit.setFocus()

    def nudge(self, dx: int, dy: int) -> None:
        """The box moved dx, dy screen pixels (kept on the card)."""
        rect = self.tools.view.view.picture_rect()
        if rect.width() <= 0 or rect.height() <= 0:
            return
        x0, y0, x1, y1 = self.box
        fx = max(-x0, min(1 - x1, dx / rect.width()))
        fy = max(-y0, min(1 - y1, dy / rect.height()))
        self.box = (x0 + fx, y0 + fy, x1 + fx, y1 + fy)
        self.place()
        self.tools.view.view.update()

    def keyPressEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        from .edit_view import ARROWS

        key, mods = event.key(), event.modifiers()
        if self.picked and key in ARROWS and not mods & (Qt.KeyboardModifier.ControlModifier |
                                                         Qt.KeyboardModifier.AltModifier):
            step = 10 if mods & Qt.KeyboardModifier.ShiftModifier else 1
            dx, dy = ARROWS[key]
            self.nudge(dx * step, dy * step)
            return
        if self.picked and key == Qt.Key.Key_Escape:  # done with it (as it is)
            self.tools.add_text()
            return
        text = event.text()
        if self.picked and text and text.isprintable() and not mods & (Qt.KeyboardModifier.ControlModifier |
                                                                       Qt.KeyboardModifier.AltModifier):
            self.type_in()  # a letter typed: typing, at the end of the text
            self.edit.moveCursor(QTextCursor.MoveOperation.End)
            self.edit.insertPlainText(text)
            return
        if self.picked and mods & Qt.KeyboardModifier.ControlModifier and key in (Qt.Key.Key_C, Qt.Key.Key_V):
            self.tools.copy_box() if key == Qt.Key.Key_C else self.tools.paste_box()
            return
        super().keyPressEvent(event)

    def mouseDoubleClickEvent(self, _event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        self.type_in()

    def spans(self) -> tuple:
        """The words shown bold/italic unlike the rest."""
        return card_edit.spans_of(self.edit.document(), *self.base)

    # -- where it is
    def place(self) -> None:
        rect = self.tools.view.view.picture_rect()
        x0, y0, x1, y1 = self.box
        inner = QRectF(rect.left() + x0 * rect.width(), rect.top() + y0 * rect.height(),
                       (x1 - x0) * rect.width(), (y1 - y0) * rect.height())
        geo = inner.adjusted(-EDGE, -EDGE, EDGE, EDGE).toRect()
        if geo != self.geometry():
            self.setGeometry(geo)
        self.edit.setGeometry(EDGE, EDGE, max(1, geo.width() - 2 * EDGE), max(1, geo.height() - 2 * EDGE))

    def style(self, step: TextStep, pixel_size: float) -> None:
        """The text shown as it'll be drawn (the card's size on screen)."""
        font = QFont(step.family)
        font.setPixelSize(max(1, round(pixel_size)))
        font.setBold(step.bold)
        font.setItalic(step.italic)
        doc = self.edit.document()
        doc.setDefaultFont(font)
        self.edit.setFont(font)
        cursor = QTextCursor(doc)
        cursor.select(QTextCursor.SelectionType.Document)
        block = QTextBlockFormat()
        block.setAlignment(card_edit.align_flag(step.align))
        block.setLineHeight(step.spacing * 100, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
        cursor.mergeBlockFormat(block)
        fmt = cursor.charFormat()
        fmt.setForeground(QColor(step.colour))
        fmt.setFont(font)
        cursor.mergeCharFormat(fmt)
        self.edit.setCurrentFont(font)
        card_edit.put_spans(doc, step.bold, step.italic, step.spans)
        self.base = (step.bold, step.italic)
        self.edit.setTextColor(QColor(step.colour))
        self.edit.setStyleSheet(f"QTextEdit {{ background: transparent; color: {step.colour}; }}")

    # -- the frame: move and resize
    def paintEvent(self, _event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        p = QPainter(self)
        r = QRectF(self.rect()).adjusted(EDGE / 2, EDGE / 2, -EDGE / 2, -EDGE / 2)
        p.setPen(QPen(QColor("#4a9e98"), 1.5, Qt.PenStyle.DashLine))
        p.drawRect(r)
        p.setPen(QPen(QColor("#4a9e98"), 1.5))
        p.setBrush(QColor("white"))
        for x in (r.left(), r.center().x(), r.right()):
            for y in (r.top(), r.center().y(), r.bottom()):
                if (x, y) != (r.center().x(), r.center().y()):
                    p.drawRect(QRectF(x - 4, y - 4, 8, 8))

    def _edges(self, pos) -> str:  # type: ignore[no-untyped-def]
        """Which edges a press at pos grabs: "" = the frame (move); "l", "tr", … = resize."""
        r = QRectF(self.rect()).adjusted(EDGE / 2, EDGE / 2, -EDGE / 2, -EDGE / 2)
        near = 8
        out = ""
        handles_x = [r.left(), r.center().x(), r.right()]
        handles_y = [r.top(), r.center().y(), r.bottom()]
        on_handle = any(abs(pos.x() - x) <= near and abs(pos.y() - y) <= near for x in handles_x for y in handles_y)
        if not on_handle:
            return ""
        if abs(pos.y() - r.top()) <= near:
            out += "t"
        if abs(pos.y() - r.bottom()) <= near:
            out += "b"
        if abs(pos.x() - r.left()) <= near:
            out += "l"
        if abs(pos.x() - r.right()) <= near:
            out += "r"
        return out

    def mousePressEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.begin_drag(event.position(), event.globalPosition())

    def begin_drag(self, pos, global_pos) -> None:  # type: ignore[no-untyped-def]
        """Hold of the frame (pos in this box; a press just outside it counts as on its frame)."""
        r = QRectF(self.rect())
        pos = QPointF(min(max(pos.x(), r.left()), r.right()), min(max(pos.y(), r.top()), r.bottom()))
        self._drag = (self._edges(pos), global_pos, self.box)

    def dragging(self) -> bool:
        return self._drag is not None

    def mouseMoveEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        if self._drag is not None:
            self.drag_to(event.globalPosition())
            return
        if self._drag is None:
            edges = self._edges(event.position())
            shapes = {"": Qt.CursorShape.SizeAllCursor, "t": Qt.CursorShape.SizeVerCursor,
                      "b": Qt.CursorShape.SizeVerCursor, "l": Qt.CursorShape.SizeHorCursor,
                      "r": Qt.CursorShape.SizeHorCursor, "tl": Qt.CursorShape.SizeFDiagCursor,
                      "br": Qt.CursorShape.SizeFDiagCursor, "tr": Qt.CursorShape.SizeBDiagCursor,
                      "bl": Qt.CursorShape.SizeBDiagCursor}
            order = "".join(sorted(edges, key="tblr".index))
            self.setCursor(shapes.get(order, shapes.get(order[::-1], Qt.CursorShape.SizeAllCursor)))

    def drag_to(self, global_pos) -> None:  # type: ignore[no-untyped-def]
        """The box moved (or resized by the handle held) as the mouse goes."""
        if self._drag is None:
            return
        edges, start, box = self._drag
        rect = self.tools.view.view.picture_rect()
        if rect.width() <= 0 or rect.height() <= 0:
            return
        delta = global_pos - start
        dx, dy = delta.x() / rect.width(), delta.y() / rect.height()
        x0, y0, x1, y1 = box
        if not edges:
            dx = max(-x0, min(1 - x1, dx))
            dy = max(-y0, min(1 - y1, dy))
            step = self.tools.text_step(self.edit.toPlainText(), (x0, y0, x1, y1))
            moved = (x0 + dx, y0 + dy, x1 + dx, y1 + dy)
            if step.text.strip():  # its words snap to the card's middle (else the empty box does)
                (x0, y0, x1, y1), _c = card_edit.snap_text(step, moved, (rect.width(), rect.height()),
                                                           self.tools.screen_pixels(step), SNAP)
            else:
                (x0, y0, x1, y1), _c = card_edit.snap_centre(moved, SNAP / rect.width(), SNAP / rect.height())
        else:
            least = 0.03
            if "l" in edges:
                x0 = max(0.0, min(x1 - least, x0 + dx))
            if "r" in edges:
                x1 = min(1.0, max(x0 + least, x1 + dx))
            if "t" in edges:
                y0 = max(0.0, min(y1 - least, y0 + dy))
            if "b" in edges:
                y1 = min(1.0, max(y0 + least, y1 + dy))
        step = self.tools.text_step(self.edit.toPlainText(), (x0, y0, x1, y1))
        self.tools.centred = card_edit.text_centred(step, (rect.width(), rect.height()),
                                                    self.tools.screen_pixels(step)) \
            if step.text.strip() else card_edit.is_centred((x0, y0, x1, y1))
        self.box = (x0, y0, x1, y1)
        self.place()
        self.tools.view.view.update()

    def mouseReleaseEvent(self, _event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        self.end_drag()

    def end_drag(self) -> None:
        self._drag = None
        self.tools.centred = (False, False)
        self.tools.view.view.update()
        self.setFocus() if self.picked else self.edit.setFocus()

    def eventFilter(self, obj, event) -> bool:  # type: ignore[no-untyped-def]  # noqa: N802
        from PySide6.QtCore import QEvent

        if obj is self.edit and event.type() == QEvent.Type.FocusIn:
            self.picked = False  # (clicked into: typing)
        if obj is self.edit and event.type() == QEvent.Type.KeyPress:
            key, mods = event.key(), event.modifiers()
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and mods & Qt.KeyboardModifier.ControlModifier:
                self.tools.add_text()
                return True
            if key == Qt.Key.Key_Escape:
                self.tools.cancel_text()
                return True
            ctrl = mods & Qt.KeyboardModifier.ControlModifier
            if ctrl and key == Qt.Key.Key_C and not self.edit.textCursor().hasSelection():
                self.tools.copy_box()  # nothing selected: the whole box (text, font, size, colour, place)
                return True
            if ctrl and key == Qt.Key.Key_V and self.tools.box_on_clipboard() is not None:
                self.tools.paste_box()
                return True
            if ctrl and key in (Qt.Key.Key_B, Qt.Key.Key_I):
                self.tools.bold_italic("bold" if key == Qt.Key.Key_B else "italic")
                return True
        return super().eventFilter(obj, event)


class _SizeWatch(QObject):
    """The Text bar's size box: its little arrows clicked (the value changed between press and release) → the
    keyboard back to the text box (0.7.154)."""

    def __init__(self, tools) -> None:  # type: ignore[no-untyped-def]
        super().__init__(tools.size)
        self.tools = tools
        self.pressed: int | None = None

    def eventFilter(self, obj, event) -> bool:  # type: ignore[no-untyped-def]  # noqa: N802
        if event.type() == QEvent.Type.MouseButtonPress:
            self.pressed = self.tools.size.value()
        elif event.type() == QEvent.Type.MouseButtonRelease:
            if self.pressed is not None and self.pressed != self.tools.size.value():
                self.tools._back_to_box()
            self.pressed = None
        return False


class ShadowControls(QWidget):
    """Shadow on/off with Size and Darkness, for the chosen picture (0.7.168, approved mock-up): in a row on Edit's
    Insert bar, in lines (wide=False) under Fill's "Pictures on this card". Turned on, it starts as it was last."""

    changed = Signal(object)  # (size, darkness), or None = off

    def __init__(self, switch: QPushButton | QCheckBox, wide: bool) -> None:
        super().__init__()
        from .scrub import make_scrubbable

        self.switch = switch
        switch.setCheckable(True)
        switch.setToolTip("A drop shadow behind the chosen picture")
        switch.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        switch.clicked.connect(self._switched)
        self.sliders: list[QSlider] = []
        self.numbers: list[QLabel] = []
        self.parts: list[QWidget] = []  # (shown while it's on)
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.addWidget(switch, 0, 0, 1, 1 if wide else 3, Qt.AlignmentFlag.AlignLeft)
        for n, name in enumerate(("Size", "Darkness")):
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(1, 100)
            slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            slider.setAccessibleName(f"Shadow {name.lower()}")
            make_scrubbable(slider)
            number = QLabel("")
            number.setMinimumWidth(number.fontMetrics().horizontalAdvance("100"))
            slider.valueChanged.connect(lambda v, number=number: number.setText(str(v)))
            slider.valueChanged.connect(lambda _v: self._moved())
            row, col = (0, 1 + 3 * n) if wide else (1 + n, 0)
            label = QLabel(name)
            for k, part in enumerate((label, slider, number)):
                grid.addWidget(part, row, col + k)
            if wide:
                slider.setFixedWidth(110)
            self.sliders.append(slider)
            self.numbers.append(number)
            self.parts += [label, slider, number]
        self.show_step(None)

    def show_step(self, step: PictureStep | None) -> None:
        """The chosen picture's shadow (None = no picture chosen)."""
        self._showing = True
        self.switch.setEnabled(step is not None)
        on = step is not None and step.shadow is not None
        self.switch.setChecked(on)
        for part in self.parts:
            part.setVisible(on)
        if on:
            for slider, value in zip(self.sliders, step.shadow, strict=True):  # type: ignore[union-attr,arg-type]
                slider.setValue(value)
        for slider, number in zip(self.sliders, self.numbers, strict=True):
            number.setText(str(slider.value()))
        self._showing = False

    def _switched(self, on: bool) -> None:
        from .card_picker import last_shadow

        self.changed.emit(last_shadow() if on else None)

    def _moved(self) -> None:
        if self._showing:
            return
        from .card_picker import keep_shadow

        shadow = (self.sliders[0].value(), self.sliders[1].value())
        keep_shadow(shadow)
        self.changed.emit(shadow)


class CardTools:
    """Text and Fill in the Edit view (built by EditView)."""

    def __init__(self, view) -> None:  # type: ignore[no-untyped-def]
        self.view = view               # the EditView
        self.settings = None           # Media Manager's settings (card_text, card_fill, card_recent); edit_mode
        self.steps: list = []          # done to the card, in order (card_edit)
        self.tool = ""                 # "" | "text" | "fill"
        self.picking_row: ColourRow | None = None
        self._loading = False
        self.editing: TextStep | None = None  # the text in the box being typed (its place in steps: _edit_at)
        self._edit_at = -1
        self._band: tuple[QPointF, QPointF] | None = None  # the box being dragged out
        self._opened_at = 0            # how many steps there were when the tool was opened (Cancel goes back)
        self.dpi = card_edit.DEFAULT_DPI
        self.full_width = 1            # the card's full width as shown (turned), for point sizes on screen
        self.chosen = -1               # Picture: the picture chosen (its place in steps)
        self.centred = (False, False)  # the box being moved is in the card's middle (green lines)
        self._grab: tuple[str, QPointF, tuple] | None = None  # Picture: the handle ("" = move), start, its box

        self.text_btn = QPushButton("Text")
        self.text_btn.setToolTip("Type onto the card (T)")
        icons.put(self.text_btn, "text")
        self.fill_btn = QPushButton("Fill")
        self.fill_btn.setToolTip("Fill or recolour part of the card (F)")
        icons.put(self.fill_btn, "fill")
        self.picture_btn = QPushButton("Insert")  # the Picture tool (the user's word, 0.7.96)
        self.picture_btn.setToolTip("Put a picture on the card: a QR code, a small image (I)")
        icons.put(self.picture_btn, "image")
        for b, name in ((self.text_btn, "text"), (self.fill_btn, "fill"), (self.picture_btn, "picture")):
            b.setCheckable(True)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setStyleSheet(CHECKED)
            b.clicked.connect(lambda on, name=name: self.open_tool(name) if on else self.close_tool())

        # -- Text's bar
        self.text_bar = QWidget()
        tv = QVBoxLayout(self.text_bar)
        tv.setContentsMargins(0, 0, 0, 0)
        tv.setSpacing(4)
        # One row of settings (the user's approved mock-up, 0.7.84), its second half wrapping below when narrow.
        from photo_manager.ui.flowlayout import FlowLayout

        first, second = QWidget(), QWidget()
        r1 = QHBoxLayout(first)
        r1.setContentsMargins(0, 0, 0, 0)
        r1.addWidget(QLabel("Font"))
        self.font = QFontComboBox()
        self.font.setMinimumWidth(170)
        self.font.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        r1.addWidget(self.font)
        self.size = QSpinBox()
        self.size.setRange(4, 400)
        self.size.setSuffix(" pt")
        self.size.setToolTip("Text size, in points as printed")
        r1.addWidget(self.size)
        self.bold, self.italic = QToolButton(), QToolButton()
        for b, text, tip in ((self.bold, "B", "Bold"), (self.italic, "I", "Italic")):
            b.setText(text)
            b.setToolTip(tip)
            b.setCheckable(True)
            b.setFixedWidth(28)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setStyleSheet(CHECKED)
            f = b.font()
            f.setBold(text == "B")
            f.setItalic(text == "I")
            b.setFont(f)
            r1.addWidget(b)
        r1.addSpacing(10)
        self.text_colour = ColourRow(self, "text")
        r1.addWidget(self.text_colour)
        r1 = QHBoxLayout(second)
        r1.setContentsMargins(0, 0, 0, 0)
        r1.addWidget(QLabel("Align"))
        self.aligns = QButtonGroup(self.text_bar)
        self.align_btns: dict[str, QToolButton] = {}
        for name, title in zip(card_edit.ALIGNS, ("Left", "Centre", "Right", "Justify"), strict=True):
            b = QToolButton()
            b.setText(title)
            b.setCheckable(True)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setStyleSheet(CHECKED)
            self.aligns.addButton(b)
            self.align_btns[name] = b
            r1.addWidget(b)
        r1.addSpacing(10)
        r1.addWidget(QLabel("Line spacing"))
        self.spacing = QComboBox()
        self.spacing.setEditable(True)
        self.spacing.addItems(SPACINGS)
        self.spacing.setFixedWidth(70)
        r1.addWidget(self.spacing)
        from .edit_view import primary

        self.add_btn = QPushButton("Add text")
        icons.put(self.add_btn, "text")
        self.add_btn.setToolTip("Put the text on the card (Ctrl+Enter)")
        self.add_btn.clicked.connect(self.add_text)
        cancel = QPushButton("Cancel")
        icons.put(cancel, "cancel")
        cancel.setToolTip("Throw away the text being typed")
        cancel.clicked.connect(self.cancel_text)
        undo_text = QPushButton("Undo")
        icons.put(undo_text, "undo")
        undo_text.setToolTip("Take back the last thing put on the card (Ctrl+Z)")
        undo_text.clicked.connect(self.undo)
        done_text = primary(QPushButton("Done"), "keep")
        done_text.setToolTip("Put the text on the card and close Text, so the card can be saved (Enter)")
        done_text.clicked.connect(self.close_tool)
        self.done_text = done_text
        flow = FlowLayout(spacing=14)
        flow.addWidget(first)
        flow.addWidget(second)
        tv.addLayout(flow)
        self.text_hint = view.tool_foot(
            "text", self.text_bar, "Drag a box on the card · click text to change it · select words for B / I · "
            "Ctrl+C / Ctrl+V copies the whole box", [undo_text, None, cancel, None, self.add_btn, done_text])
        self.text_bar.setVisible(False)

        # -- Fill's bar
        self.fill_bar = QWidget()
        fv = QVBoxLayout(self.fill_bar)
        fv.setContentsMargins(0, 0, 0, 0)
        fv.setSpacing(4)
        f1 = QHBoxLayout()
        self.modes = QButtonGroup(self.fill_bar)
        self.mode_btns: dict[str, QToolButton] = {}
        for name, title, tip in (("flat", "Flat fill", "The area becomes the colour, flat"),
                                 ("recolour", "Recolour", "The colour you click becomes the picked colour; "
                                                          "the texture stays")):
            b = QToolButton()
            b.setText(title)
            b.setToolTip(tip)
            b.setCheckable(True)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setStyleSheet(CHECKED)
            self.modes.addButton(b)
            self.mode_btns[name] = b
            f1.addWidget(b)
        f1.addSpacing(10)
        self.fill_colour = ColourRow(self, "fill")
        f1.addWidget(self.fill_colour)
        f1.addSpacing(10)
        f1.addWidget(QLabel("Tolerance"))
        self.tolerance = QSlider(Qt.Orientation.Horizontal)
        self.tolerance.setRange(0, 100)
        self.tolerance.setFixedWidth(120)
        self.tolerance.setToolTip("How close a colour must be to the one you click to be filled too "
                                  "(0: that colour only)")
        self.tolerance.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.tol_number = QLabel("")
        self.tol_number.setMinimumWidth(24)
        self.tolerance.valueChanged.connect(lambda v: self.tol_number.setText(str(v)))
        f1.addWidget(self.tolerance)
        f1.addWidget(self.tol_number)
        self.everywhere = QCheckBox("All matching")
        self.everywhere.setToolTip("Change that colour everywhere on the card, not just the area you click")
        self.everywhere.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        f1.addWidget(self.everywhere)
        f1.addStretch(1)
        self.undo_btn = QPushButton("Undo")
        icons.put(self.undo_btn, "undo")
        self.undo_btn.setToolTip("Take back the last fill (Ctrl+Z)")
        self.undo_btn.clicked.connect(self.undo)
        done = primary(QPushButton("Done"), "keep")
        done.setToolTip("Keep the fills (Enter)")
        done.clicked.connect(self.close_tool)
        cancel_fill = QPushButton("Cancel")
        icons.put(cancel_fill, "cancel")
        cancel_fill.setToolTip("Take back what was done since Fill was opened (Esc)")
        cancel_fill.clicked.connect(self.cancel_tool)
        fv.addLayout(f1)
        view.tool_foot("fill", self.fill_bar, "Click the card to fill · Ctrl+Z undoes the last fill",
                       [self.undo_btn, None, cancel_fill, None, done])
        self.fill_bar.setVisible(False)

        # -- Picture's bar
        self.picture_bar = QWidget()
        pv = QHBoxLayout(self.picture_bar)
        pv.setContentsMargins(0, 0, 0, 0)
        add = QPushButton("Add picture…")
        add.setToolTip("Choose a picture to put on the card (or drag one here from Explorer)")
        from . import card_picker

        card_picker.add_menu(add, self.add_picture, self.choose_file, lambda: card_picker.day_of(self.view.path))
        self.remove_btn = QPushButton("Remove")
        self.remove_btn.setToolTip("Take the chosen picture off the card")
        self.remove_btn.clicked.connect(self.remove_picture)
        icons.put(add, "image")
        icons.put(self.remove_btn, "delete")
        done_pic = primary(QPushButton("Done"), "keep")
        done_pic.setToolTip("Keep the pictures (Enter)")
        done_pic.clicked.connect(self.close_tool)
        cancel_pic = QPushButton("Cancel")
        icons.put(cancel_pic, "cancel")
        cancel_pic.setToolTip("Take back what was done since Picture was opened (Esc)")
        cancel_pic.clicked.connect(self.cancel_tool)
        undo_pic = QPushButton("Undo")
        icons.put(undo_pic, "undo")
        undo_pic.setToolTip("Take back the last thing put on the card (Ctrl+Z)")
        undo_pic.clicked.connect(self.undo)
        pv.addWidget(add)
        pv.addWidget(self.remove_btn)
        shadow_btn = QPushButton("Shadow")
        shadow_btn.setStyleSheet(CHECKED)
        self.shadow = ShadowControls(shadow_btn, wide=True)
        self.shadow.changed.connect(self._set_shadow)
        pv.addWidget(self.shadow)
        pv.addStretch(1)
        for b in (add, self.remove_btn):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        view.tool_foot("picture", self.picture_bar, "Drag a picture to move it · drag a corner to resize it · "
                       "drag pictures here from Explorer", [undo_pic, None, cancel_pic, None, done_pic])
        self.picture_bar.setVisible(False)

        self.photo = PhotoPanel()
        self.photo.closed.connect(lambda: self.photo.setVisible(False))
        self.photo.picked.connect(self._photo_colour)
        self.box = TextBox(self, view.view)
        view.view.tools = self

        self._load_settings()
        for signal in (self.font.currentFontChanged, self.size.valueChanged, self.aligns.buttonToggled,
                       self.spacing.currentTextChanged):
            signal.connect(lambda *_a: self._text_changed())
        # 0.7.154 (the user: arrows didn't nudge a text box): after the Text bar's font, size or line spacing is
        # changed, the keyboard goes back to the box, so the arrows nudge it (they went to that box of the bar)
        self.font.activated.connect(lambda *_a: self._back_to_box())
        self.spacing.activated.connect(lambda *_a: self._back_to_box())
        self.size.editingFinished.connect(self._back_to_box)
        self._size_watch = _SizeWatch(self)
        self.size.installEventFilter(self._size_watch)
        self.bold.clicked.connect(lambda _on: self.bold_italic("bold", button=True))
        self.italic.clicked.connect(lambda _on: self.bold_italic("italic", button=True))
        self._closed_one = False  # a press that only closed the box being typed (no new box on its release)
        self._box_drag = False    # the typing box's frame held from just outside it
        for signal in (self.modes.buttonToggled, self.tolerance.valueChanged, self.everywhere.toggled):
            signal.connect(lambda *_a: self._fill_changed())

    # ---------------------------------------------------------------- settings (kept until changed)
    def _store(self, name: str):  # type: ignore[no-untyped-def]
        value = getattr(self.settings, name, None) if self.settings is not None else None
        return value or ([] if name == "card_recent" else {})

    def _load_settings(self) -> None:
        text = {**TEXT_DEFAULTS, **(self._store("card_text") or {})}
        fill = {**FILL_DEFAULTS, **(self._store("card_fill") or {})}
        self._loading = True
        self.font.setCurrentFont(QFont(text["family"]))
        self.size.setValue(int(text["size"]))
        self.bold.setChecked(bool(text["bold"]))
        self.italic.setChecked(bool(text["italic"]))
        self.align_btns.get(text["align"], self.align_btns["left"]).setChecked(True)
        self.spacing.setCurrentText(f"{float(text['spacing']):g}")
        self.mode_btns.get(fill["mode"], self.mode_btns["recolour"]).setChecked(True)
        self.tolerance.setValue(int(fill["tolerance"]))
        self.tol_number.setText(str(self.tolerance.value()))
        self.everywhere.setChecked(bool(fill["everywhere"]))
        self._colours = {"text": text["colour"], "fill": fill["colour"]}
        self.text_colour.show_colour(self._colours["text"])
        self.fill_colour.show_colour(self._colours["fill"])
        recent = list(self._store("card_recent") or [])
        self.text_colour.show_recent(recent)
        self.fill_colour.show_recent(recent)
        self._loading = False

    def use_settings(self, settings) -> None:  # type: ignore[no-untyped-def]
        self.settings = settings
        self._load_settings()

    def _save(self) -> None:
        if self.settings is None or self._loading:
            return
        self.settings.card_text = {"family": self.font.currentFont().family(), "size": self.size.value(),
                                   "bold": self.bold.isChecked(), "italic": self.italic.isChecked(),
                                   "colour": self._colours["text"], "align": self.align(),
                                   "spacing": self.line_spacing()}
        self.settings.card_fill = {"mode": self.mode(), "tolerance": self.tolerance.value(),
                                   "everywhere": self.everywhere.isChecked(), "colour": self._colours["fill"]}
        try:
            self.settings.save()
        except OSError:
            pass

    def align(self) -> str:
        return next((name for name, b in self.align_btns.items() if b.isChecked()), "left")

    def mode(self) -> str:
        return next((name for name, b in self.mode_btns.items() if b.isChecked()), "recolour")

    def line_spacing(self) -> float:
        try:
            return max(0.5, min(4.0, float(self.spacing.currentText().replace(",", "."))))
        except ValueError:
            return 1.15

    def colour(self, which: str) -> str:
        return self._colours[which]

    def set_colour(self, which: str, colour: str) -> None:
        self._colours[which] = colour
        (self.text_colour if which == "text" else self.fill_colour).show_colour(colour)
        recent = [colour] + [c for c in (self._store("card_recent") or []) if c.lower() != colour.lower()]
        if self.settings is not None:
            self.settings.card_recent = recent[:RECENT]
        self.text_colour.show_recent(recent)
        self.fill_colour.show_recent(recent)
        self._save()
        if which == "text":
            self._restyle()

    def text_step(self, text: str = "", box: tuple = (0, 0, 1, 1)) -> TextStep:
        bold, italic = self.bold.isChecked(), self.italic.isChecked()
        spans = card_edit.rebase_spans(self.box.spans(), self.box.base, (bold, italic)) \
            if self.editing is not None else ()
        return TextStep(box=tuple(box), text=text, family=self.font.currentFont().family(),  # type: ignore[arg-type]
                        size=float(self.size.value()), bold=bold, italic=italic,
                        colour=self._colours["text"], align=self.align(), spacing=self.line_spacing(), spans=spans)

    def bold_italic(self, which: str, button: bool = False) -> None:
        """B / I (or Ctrl+B / Ctrl+I while typing): just the words selected in the box, if any; else the whole
        text."""
        b = self.bold if which == "bold" else self.italic
        if self.editing is not None and card_edit.toggle_selection(self.box.edit, which):
            if button:
                b.setChecked(not b.isChecked())  # (the whole text's stays as it was)
            self.box.edit.setFocus()
            return
        if not button:
            b.setChecked(not b.isChecked())
        self._text_changed()

    # ---------------------------------------------------------------- copy and paste a whole box
    def copy_box(self) -> None:
        if self.editing is None:
            return
        from PySide6.QtWidgets import QApplication

        step = self.text_step(self.box.edit.toPlainText(), self.box.box)
        data = QMimeData()
        record = {k: v for k, v in asdict(step).items() if k != "kind"}
        data.setData(BOX_MIME, json.dumps(record).encode("utf-8"))
        data.setText(step.text)
        QApplication.clipboard().setMimeData(data)
        self.text_hint.setText("Copied the text box: Ctrl+V pastes it (on this card or another)")

    def box_on_clipboard(self) -> TextStep | None:
        from PySide6.QtWidgets import QApplication

        data = QApplication.clipboard().mimeData()
        if data is None or not data.hasFormat(BOX_MIME):
            return None
        try:
            record = json.loads(bytes(data.data(BOX_MIME)).decode("utf-8"))
            record["box"] = tuple(record["box"])
            record["spans"] = tuple(tuple(s) for s in record.get("spans", ()))
            return TextStep(**record)
        except (ValueError, TypeError, KeyError):
            return None

    def paste_box(self) -> bool:
        """The copied box onto this card (a little lower if one is already there), open to change and move."""
        step = self.box_on_clipboard()
        if step is None or not self.allowed():
            return False
        if self.tool != "text":
            self.open_tool("text")
        if self.editing is not None:
            self.add_text()
        boxes = [s.box for s in self.steps if isinstance(s, TextStep)]
        while any(all(abs(a - b) < 1e-6 for a, b in zip(step.box, other, strict=True)) for other in boxes):
            x0, y0, x1, y1 = step.box
            shift = 0.04 if y1 + 0.04 <= 1 else -0.04
            step = replace(step, box=(x0, y0 + shift, x1, y1 + shift))
            if not 0 <= step.box[1] <= 1:
                break
        self.steps.append(step)
        self._open_text(len(self.steps) - 1)
        return True

    def _text_changed(self) -> None:
        if self._loading:
            return
        self._save()
        self._restyle()

    def _fill_changed(self) -> None:
        if not self._loading:
            self._save()

    # ---------------------------------------------------------------- the tools
    def allowed(self) -> bool:
        return card_edit.can_card_edit(self.view.path)

    def enable(self) -> None:
        ok = self.allowed()
        for b in (self.text_btn, self.fill_btn, self.picture_btn):
            b.setEnabled(ok)
            b.setToolTip(b.toolTip().split("\n")[0] + ("" if ok else "\n(for JPG and PNG cards)"))
        if not ok and self.tool:
            self.close_tool()

    def open_tool(self, name: str) -> None:
        if not self.allowed():
            for b in (self.text_btn, self.fill_btn, self.picture_btn):
                b.setChecked(False)
            return
        if self.tool and self.tool != name:
            self.close_tool()
        view = self.view
        if view.cropping:
            view.cancel_crop()
        self.tool = name
        self._opened_at = len(self.steps)
        self.text_btn.setChecked(name == "text")
        self.fill_btn.setChecked(name == "fill")
        self.picture_btn.setChecked(name == "picture")
        self.text_bar.setVisible(name == "text")
        self.fill_bar.setVisible(name == "fill")
        self.picture_bar.setVisible(name == "picture")
        view.view.split = 0.0  # all of it as it'll be
        self._cursor()
        view.view.update()
        if name == "picture":
            pictures = [i for i, s in enumerate(self.steps) if isinstance(s, PictureStep)]
            self.chosen = pictures[-1] if pictures else -1
            self._picture_buttons()
            if not pictures:
                self.choose_picture()

    def close_tool(self) -> None:
        if self.tool == "text":
            self.add_text()
        self.tool = ""
        self.chosen, self._grab = -1, None
        self.set_picking(False)
        for b in (self.text_btn, self.fill_btn, self.picture_btn):
            b.setChecked(False)
        self.text_bar.setVisible(False)
        self.fill_bar.setVisible(False)
        self.picture_bar.setVisible(False)
        self._cursor()
        self.view.view.update()
        self.view.setFocus()

    def cancel_tool(self) -> None:
        """Fill's (and Picture's) Cancel: what was done since it was opened is taken back."""
        if self.tool == "text":
            self.cancel_text()
        del self.steps[self._opened_at:]
        self._changed()
        self.tool = ""
        self.close_tool()

    def _cursor(self) -> None:
        v = self.view.view
        if self.picking_row is not None:
            v.setCursor(Qt.CursorShape.CrossCursor)
        elif self.tool == "text":
            v.setCursor(Qt.CursorShape.IBeamCursor)
        elif self.tool == "fill":
            v.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            v.set_picking(v.picking)

    def set_picking(self, on: bool, row: ColourRow | None = None) -> None:
        """The eyedropper: the next click on the card (or the photo) takes its colour."""
        for r in (self.text_colour, self.fill_colour):
            r.pick.blockSignals(True)
            r.pick.setChecked(on and r is row)
            r.pick.blockSignals(False)
        self.picking_row = row if on else None
        self._cursor()

    def _photo_colour(self, colour: str) -> None:
        which = self.picking_row.which if self.picking_row is not None else ("text" if self.tool == "text" else "fill")
        self.set_colour(which, colour)
        self.set_picking(False)

    def choose_photo(self) -> None:
        start = os.path.dirname(self.photo.path or self.view.path)
        path, _f = QFileDialog.getOpenFileName(self.view, "A photo to take colours from", start,
                                               "Pictures (*.jpg *.jpeg *.png *.heic *.heif *.webp *.tif *.tiff "
                                               "*.bmp *.gif)")
        if path:
            self.photo.show_photo(path)

    # ---------------------------------------------------------------- on the card (CompareView passes clicks)
    def active(self) -> bool:
        return bool(self.tool) or self.picking_row is not None

    def _fraction(self, pos) -> tuple[float, float] | None:  # type: ignore[no-untyped-def]
        rect = self.view.view.picture_rect()
        if rect.width() <= 0 or not rect.contains(pos):
            return None
        return (pos.x() - rect.left()) / rect.width(), (pos.y() - rect.top()) / rect.height()

    def press(self, event) -> bool:  # type: ignore[no-untyped-def]
        if not self.active() or event.button() != Qt.MouseButton.LeftButton:
            return False
        at = self._fraction(event.position())
        if self.picking_row is not None:
            if at is not None:
                shown = self.view.shown_image()
                self.set_colour(self.picking_row.which, card_edit.colour_at(shown, *at))
            self.set_picking(False)
            return True
        if at is None:
            return True
        if self.tool == "picture":
            self._picture_press(event.position())
            return True
        if self.tool == "fill":
            self.steps.append(FillStep(at[0], at[1], self._colours["fill"], self.tolerance.value(), self.mode(),
                                       self.everywhere.isChecked()))
            self._changed()
            return True
        if self.tool == "text":
            self._closed_one = False
            if self.editing is not None:
                frame = QRectF(self.box.geometry()).adjusted(-GRAB, -GRAB, GRAB, GRAB)
                if frame.contains(event.position()):  # just outside the box: its frame, not a new box
                    self.box.begin_drag(event.position() - QPointF(self.box.pos()), event.globalPosition())
                    self._box_drag = True
                    return True
                self.add_text()
                self._closed_one = True
            hit = self._text_at(*at)
            if hit >= 0:
                self._open_text(hit)
            else:
                self._band = (event.position(), event.position())
            return True
        return False

    def move(self, event) -> bool:  # type: ignore[no-untyped-def]
        if self.tool == "picture":
            self._picture_move(event.position())
            return True
        if self._box_drag:
            self.box.drag_to(event.globalPosition())
            return True
        if self._band is None:
            if self.tool == "text" and self.picking_row is None:  # near the box being typed: its frame
                pos, v = event.position(), self.view.view
                near = self.editing is not None and \
                    QRectF(self.box.geometry()).adjusted(-GRAB, -GRAB, GRAB, GRAB).contains(pos)
                v.setCursor(Qt.CursorShape.SizeAllCursor if near else Qt.CursorShape.IBeamCursor)
            return self.active()
        self._band = (self._band[0], event.position())
        self.view.view.update()
        return True

    def release(self, event) -> bool:  # type: ignore[no-untyped-def]
        if self.tool == "picture":
            self._grab = None
            self.centred = (False, False)
            self.view.view.update()
            return True
        if self._box_drag:
            self._box_drag = False
            self.box.end_drag()
            return True
        if self._band is None:
            return self.active()
        start, end = self._band
        self._band = None
        rect = self.view.view.picture_rect()
        band = QRectF(start, end).normalized().intersected(rect)
        if (band.width() < 20 or band.height() < 12) and self._closed_one:  # a click away from the box being
            self._closed_one = False                                         # typed: it's done, no new box
            self.view.view.update()
            return True
        if band.width() < 20 or band.height() < 12:  # a click: a box from there, most of the way across
            a = self._fraction(start) or (0.1, 0.1)
            x0, y0 = a
            box = (x0, y0, max(x0 + 0.05, min(0.95, x0 + 0.6)), min(1.0, y0 + 0.2))
        else:
            box = ((band.left() - rect.left()) / rect.width(), (band.top() - rect.top()) / rect.height(),
                   (band.right() - rect.left()) / rect.width(), (band.bottom() - rect.top()) / rect.height())
        self._start_text(self.text_step("", box), -1)
        self.view.view.update()
        return True

    def paint(self, p: QPainter) -> None:
        if self._band is not None:
            p.setPen(QPen(QColor("#4a9e98"), 1.5, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(QRectF(*self._band).normalized())
        if self.editing is not None:
            self.box.place()
        if self.tool == "picture" and 0 <= self.chosen < len(self.steps):
            draw_handles(p, self._picture_rect(self.steps[self.chosen]))
        draw_centre_lines(p, self.view.view.picture_rect(), self.centred)

    def _text_at(self, fx: float, fy: float) -> int:
        for i in range(len(self.steps) - 1, -1, -1):
            s = self.steps[i]
            if isinstance(s, TextStep) and s.box[0] <= fx <= s.box[2] and s.box[1] <= fy <= s.box[3]:
                return i
        return -1

    # ---------------------------------------------------------------- pictures
    def _picture_rect(self, step: PictureStep) -> QRectF:
        rect = self.view.view.picture_rect()
        x0, y0, x1, y1 = step.box
        return QRectF(rect.left() + x0 * rect.width(), rect.top() + y0 * rect.height(),
                      (x1 - x0) * rect.width(), (y1 - y0) * rect.height())

    def _picture_at(self, pos: QPointF) -> int:
        """The top picture under pos (its place in steps), -1 = none."""
        for i in range(len(self.steps) - 1, -1, -1):
            s = self.steps[i]
            if isinstance(s, PictureStep) and self._picture_rect(s).contains(pos):
                return i
        return -1

    def _picture_buttons(self) -> None:
        on = 0 <= self.chosen < len(self.steps)
        self.remove_btn.setEnabled(on)
        self.shadow.show_step(self.steps[self.chosen] if on else None)

    def _set_shadow(self, shadow: tuple[int, int] | None) -> None:
        if 0 <= self.chosen < len(self.steps) and isinstance(self.steps[self.chosen], PictureStep):
            self.steps[self.chosen].shadow = shadow
            self._picture_buttons()
            self._changed()

    def _picture_press(self, pos: QPointF) -> None:
        if 0 <= self.chosen < len(self.steps):
            corner = handle_at(self._picture_rect(self.steps[self.chosen]), pos)
            if corner:
                self._grab = (corner, pos, self.steps[self.chosen].box)
                return
        self.chosen = self._picture_at(pos)
        self._grab = ("", pos, self.steps[self.chosen].box) if self.chosen >= 0 else None
        self._picture_buttons()
        self.view.view.update()

    def _picture_move(self, pos: QPointF) -> None:
        v = self.view.view
        if self._grab is None or not 0 <= self.chosen < len(self.steps):
            at = -1 if self.chosen < 0 else self.chosen
            corner = handle_at(self._picture_rect(self.steps[at]), pos) if at >= 0 else ""
            v.setCursor(HANDLE_CURSORS[corner] if corner else
                        Qt.CursorShape.SizeAllCursor if self._picture_at(pos) >= 0 else Qt.CursorShape.ArrowCursor)
            return
        corner, start, box = self._grab
        rect = v.picture_rect()
        if rect.width() <= 0 or rect.height() <= 0:
            return
        dx, dy = (pos.x() - start.x()) / rect.width(), (pos.y() - start.y()) / rect.height()
        step = self.steps[self.chosen]
        if corner:
            step.box = card_edit.resize_box(box, corner, dx, dy, (rect.width(), rect.height()))
            self.centred = card_edit.is_centred(step.box)
        else:
            step.box, self.centred = card_edit.snap_centre(card_edit.move_box(box, dx, dy), SNAP / rect.width(),
                                                           SNAP / rect.height())
        self._changed()

    def choose_picture(self) -> None:
        """Insert: the Card library's cards to pick from (0.7.162, approved mock-up A), else a file."""
        from . import card_picker

        if card_picker.available():
            card_picker.open_picker(self.view.window(), self.add_picture, card_picker.day_of(self.view.path),
                                    self.choose_file)
            return
        self.choose_file()

    def choose_file(self) -> None:
        start = os.path.dirname(self.view.path)
        path, _f = QFileDialog.getOpenFileName(self.view, "A picture to put on the card", start,
                                               card_edit.PICTURE_FILTER)
        if path:
            self.add_picture(path)

    def add_picture(self, path: str, at: tuple[float, float] = (0.5, 0.5)) -> bool:
        """A picture onto the card at at (fractions), chosen, with the Picture tool open."""
        if not self.allowed():
            return False
        try:
            picture = card_edit.open_picture(path)
        except (OSError, ValueError):
            return False
        if self.tool != "picture":  # (the tool opened without asking for a file again)
            if self.tool:
                self.close_tool()
            if self.view.cropping:
                self.view.cancel_crop()
            self._opened_at = len(self.steps)
        rect = self.view.view.picture_rect()
        card = (rect.width(), rect.height()) if rect.width() > 0 else (1.0, 1.0)
        self.steps.append(PictureStep(path, card_edit.place_picture(card, picture.size, at)))
        self.chosen = len(self.steps) - 1
        self._show_picture_tool()
        self._changed()
        from . import card_picker

        card_picker.remember(path)  # (Insert's recent pictures)
        return True

    def _show_picture_tool(self) -> None:
        self.tool = "picture"
        for b, name in ((self.text_btn, "text"), (self.fill_btn, "fill"), (self.picture_btn, "picture")):
            b.setChecked(name == "picture")
        self.text_bar.setVisible(False)
        self.fill_bar.setVisible(False)
        self.picture_bar.setVisible(True)
        self.view.view.split = 0.0
        self._picture_buttons()
        self._cursor()
        self.view.view.update()

    def remove_picture(self) -> None:
        if 0 <= self.chosen < len(self.steps) and isinstance(self.steps[self.chosen], PictureStep):
            del self.steps[self.chosen]
            self.chosen = -1
            self._picture_buttons()
            self._changed()

    # ---------------------------------------------------------------- typing
    def screen_pixels(self, step: TextStep) -> float:
        """The text's pixel size on screen (the card as shown, at its DPI)."""
        rect = self.view.view.picture_rect()
        return step.size * self.dpi / 72 * rect.width() / max(1, self.full_width)

    def _start_text(self, step: TextStep, index: int, picked: bool = False) -> None:
        self.editing, self._edit_at = step, index
        self.box.box = step.box
        self.box.edit.setPlainText(step.text)
        self.box.place()
        self.box.style(step, self.screen_pixels(step))  # (its words' bold/italic too)
        self.box.show()
        self.box.raise_()
        self.box.edit.moveCursor(QTextCursor.MoveOperation.End)
        self.box.pick() if picked else self.box.type_in()

    def _open_text(self, index: int) -> None:
        """A text added before: back into the box (its style into the bar), out of the picture until added again."""
        step = self.steps.pop(index)
        self._loading = True
        self.font.setCurrentFont(QFont(step.family))
        self.size.setValue(int(round(step.size)))
        self.bold.setChecked(step.bold)
        self.italic.setChecked(step.italic)
        self.align_btns.get(step.align, self.align_btns["left"]).setChecked(True)
        self.spacing.setCurrentText(f"{step.spacing:g}")
        self._colours["text"] = step.colour
        self.text_colour.show_colour(step.colour)
        self._loading = False
        self._changed()
        self._start_text(step, index, picked=True)  # (picked: the arrows nudge it; typing edits it)

    def _restyle(self) -> None:
        if self.editing is not None:
            step = self.text_step(self.box.edit.toPlainText(), self.box.box)  # (spans rebased if B/I changed)
            self.box.style(step, self.screen_pixels(step))

    def add_text(self) -> None:
        if self.editing is None:
            return
        text = self.box.edit.toPlainText()
        step = self.text_step(text, self.box.box)
        at = self._edit_at
        self.editing, self._edit_at = None, -1
        self.box.hide()
        if text.strip():
            if 0 <= at <= len(self.steps):
                self.steps.insert(at, step)
            else:
                self.steps.append(step)
        self._changed()
        self.view.setFocus() if self.tool != "text" else self.view.view.setFocus()

    def cancel_text(self) -> None:
        self.editing, self._edit_at = None, -1
        self.box.hide()
        self.view.view.setFocus()
        self._changed()

    def undo(self) -> None:
        if self.editing is not None:
            self.cancel_text()
            return
        if self.steps:
            self.steps.pop()
            self.chosen = -1
            self._picture_buttons()
            self._changed()

    # ---------------------------------------------------------------- the card
    def load(self, path: str, full_width: int) -> None:
        """A card (or photo) opened: no steps yet; the tool stays open for the next card (if it's a card)."""
        self.editing, self._edit_at = None, -1
        self.box.hide()
        self.steps = []
        self.chosen, self._grab = -1, None
        self._picture_buttons()
        self.dpi = card_edit.card_dpi(path)
        self.full_width = full_width
        self.enable()

    def all_steps(self) -> list:
        """What will be saved: the text being typed is added first."""
        if self.editing is not None:
            self.add_text()
        return list(self.steps)

    def pending(self) -> bool:
        return bool(self.steps) or (self.editing is not None and bool(self.box.edit.toPlainText().strip()))

    def _back_to_box(self) -> None:
        """The keyboard back to the open text box (picked: the arrows nudge it; typing: the text cursor)."""
        box = self.box
        if self.editing is None or not box.isVisible():
            return
        QTimer.singleShot(0, lambda: (box.setFocus() if box.picked else box.edit.setFocus())
                          if self.editing is not None and box.isVisible() else None)

    def _changed(self) -> None:
        self.view.steps_changed()

