"""The Edit view (the user's "Option A and C"): the photo with a line down it (original on the left,
the edit on the right; drag the line) and "Hold for Before" (or the space bar) to see the whole original.
Shown in Photos' photo area like the big preview, with its sliders in a side panel (see edit_mode)."""

from __future__ import annotations

import os

from PIL import Image
from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from photo_manager.core.crop import ASPECT_RATIOS, can_crop, upright_size
from photo_manager.core.thumbs import open_image
from photo_manager.ui.preview import CropCanvas

from . import icons, print_size
from .cards import Card, Cards
from .photo_edit import SATURATION, SAVED_AS_JPG, Adjustments, Turn, apply, auto, white_balance_at
from .scrub import make_scrubbable
from .zoom import Zoom, notches

# The button that ends a step, blue (the user's approved mock-up, 0.7.84): Save and close, Save crop, Done…
PRIMARY = ("QPushButton { background: #4a9e98; color: white; font-weight: bold; border: 1px solid #4a9e98;"
           " border-radius: 4px; padding: 4px 10px; }"
           " QPushButton:disabled { background: palette(button); color: palette(mid); border-color: palette(mid); }")


def _log_close(what: str) -> None:
    """Crop / Print size closed: when and what closed it, kept in cache_dir()/edit.log (the user saw Print size close
    by itself and it couldn't be made to happen here; the log says which key, button or call did it)."""
    try:
        import time
        import traceback

        from .settings import cache_dir

        here = os.path.dirname(__file__)
        calls = [f"{os.path.basename(f.filename)}:{f.lineno} {f.name}" for f in traceback.extract_stack()[:-2]
                 if f.filename.startswith(here) or "photo_manager" in f.filename]
        path = cache_dir() / "edit.log"
        path.parent.mkdir(parents=True, exist_ok=True)
        old = path.read_text(encoding="utf-8").splitlines()[-300:] if path.exists() else []
        line = time.strftime("%Y-%m-%d %H:%M:%S ") + f"{what} closed by: " + " → ".join(calls[-6:])
        path.write_text("\n".join([*old, line]) + "\n", encoding="utf-8")
    except OSError:
        pass


def primary(button: QPushButton, icon: str) -> QPushButton:
    button.setStyleSheet(PRIMARY)
    icons.put(button, icon, tint="#ffffff")
    return button


def separator() -> QFrame:
    """The thin upright line between groups of buttons."""
    line = QFrame()
    line.setFrameShape(QFrame.Shape.VLine)
    line.setFrameShadow(QFrame.Shadow.Plain)
    line.setStyleSheet("color: palette(mid);")
    line.setFixedHeight(22)
    return line


def button_row(items: list) -> QWidget:
    """A row of buttons (None = a separator line), kept to the right."""
    row = QWidget()
    h = QHBoxLayout(row)
    h.setContentsMargins(0, 0, 0, 0)
    for item in items:
        if item is None:
            h.addSpacing(4)
            h.addWidget(separator())
            h.addSpacing(4)
        else:
            if isinstance(item, QPushButton):
                item.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # the keys stay with the photo
                item.setAutoDefault(False)
            h.addWidget(item)
    return row

ARROWS = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
PREVIEW_PIXELS = 2400  # sharp enough for a maximized window
# (attribute, name, left end, right end, groove colours left -> right)
SLIDERS = [  # (in this order: the user's, 0.7.146)
    ("brightness", "Brightness", "Darker", "Brighter", ("#222222", "#dddddd")),
    ("shadows", "Shadows", "Darker", "Lighter", ("#111111", "#888888")),
    ("highlights", "Highlights", "Darker", "Brighter", ("#666666", "#eeeeee")),
    ("contrast", "Contrast", "Less", "More", ("#555555", "#999999")),
    ("sat_all", "Saturation", "Less colour", "More colour", ("#8a8a8a", "#e8406a")),  # (all colours)
    ("yellow", "Warmth", "Bluer", "Yellower", ("#3b78d8", "#777777", "#d8b83b")),
    ("red", "Tint", "Greener", "Redder", ("#3bb85a", "#777777", "#d84a3b")),
]
SLIDER_GAP = 10  # between two slider lines in a card
DETAIL = [
    ("sharpness", "Sharpness", "None", "More", ("#555555", "#bbbbbb")),
    ("clarity", "Clarity", "Softer", "More punch", ("#666666", "#cccccc")),
    ("noise", "Noise reduction", "None", "Smoother", ("#888888", "#cccccc")),  # the grain brightening brings out
]


def to_qimage(image: Image.Image) -> QImage:
    image = image.convert("RGBA")
    data = image.tobytes("raw", "RGBA")
    return QImage(data, image.width, image.height, image.width * 4, QImage.Format.Format_RGBA8888).copy()


SAT_COLOURS = ["#e04040", "#f08a30", "#e8d040", "#40b050", "#30c0c0", "#3b78d8", "#9050d0", "#e050a0"]


def _heading(text: str, note: str = "") -> QLabel:
    label = QLabel(f"<b>{text}</b>" + (f" <span style='font-weight:normal'>{note}</span>" if note else ""))
    label.setStyleSheet("color: #9aa0a8; font-size: 11px; letter-spacing: 0.5px; padding-top: 8px;")
    return label


class CompareView(QWidget):
    """The original left of the line, the edit right of it. Press anywhere and drag to move the line.
    While picking white, a click reports the spot instead (picked)."""

    picked = Signal(float, float)  # where, as fractions of the picture's width and height

    def __init__(self, before: QImage, parent: QWidget | None = None):
        super().__init__(parent)
        self.before, self.after = before, before
        self.split = 0.0          # where the line is, across the picture: starts at the left (all After)
        self.picking = False
        self.zoom = Zoom()        # mouse wheel; while zoomed in, drag (away from the line) to look around
        self._moving_line = False
        self.whole_before = False  # "Hold for Before"
        self.tools = None          # Edit's Text and Fill (card_tools.CardTools): while on, clicks are theirs
        self.blur = None           # Edit's Blur background (blur_tool.BlurTool): the same, first
        self.setMinimumSize(360, 240)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.SplitHCursor)
        self.setAcceptDrops(True)  # pictures from Explorer: onto a card (card_tools' Picture)

    def _dropped_pictures(self, event) -> list[str]:  # type: ignore[no-untyped-def]
        from .card_edit import is_picture

        if self.tools is None or not self.tools.allowed() or not event.mimeData().hasUrls():
            return []
        return [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile() and is_picture(u.toLocalFile())]

    def dragEnterEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        if self._dropped_pictures(event):
            event.acceptProposedAction()

    def dragMoveEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        if self._dropped_pictures(event):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        rect, pos = self.picture_rect(), event.position()
        at = ((pos.x() - rect.left()) / rect.width(), (pos.y() - rect.top()) / rect.height()) \
            if rect.width() > 0 else (0.5, 0.5)
        at = (min(max(at[0], 0.0), 1.0), min(max(at[1], 0.0), 1.0))
        for path in self._dropped_pictures(event):
            self.tools.add_picture(path, at)  # type: ignore[union-attr]
        event.acceptProposedAction()

    def set_after(self, image: QImage) -> None:
        self.after = image
        self.update()

    def fitted_rect(self) -> QRectF:
        size = self.before.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        rect = QRectF(0, 0, size.width(), size.height())
        rect.moveCenter(QRectF(self.rect()).center())
        return rect

    def picture_rect(self) -> QRectF:
        return self.zoom.rect(self.fitted_rect(), QRectF(self.rect()))

    def wheelEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        if self.zoom.wheel(notches(event), event.position(), self.fitted_rect(), QRectF(self.rect())):
            self.update()
        event.accept()

    def _line_x(self) -> float:
        rect = self.picture_rect()
        return max(rect.left() + 1, rect.left() + rect.width() * self.split)

    def paintEvent(self, _event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#1b1c1f"))
        rect = self.picture_rect()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        seen = rect.intersected(QRectF(self.rect()))  # the part on screen (all of it unless zoomed in)
        if self.whole_before:
            p.drawImage(rect, self.before)
            self._caption(p, seen, "Before", left=True)
            return
        p.drawImage(rect, self.after)
        x = rect.left() + rect.width() * self.split
        if self.split > 0:
            p.save()
            p.setClipRect(QRectF(rect.left(), rect.top(), x - rect.left(), rect.height()))
            p.drawImage(rect, self.before)
            p.restore()
            if x > seen.left() + 60:
                self._caption(p, seen, "Before", left=True)
        if self.split < 1:
            self._caption(p, seen, "After", left=False)
        if self.blur is not None and self.blur.active():
            self.blur.paint(p)
            return  # (no line while Blur is on: clicks are its)
        if self.tools is not None:
            self.tools.paint(p)
            if self.tools.active():
                return  # (no line while Text or Fill is on: clicks are theirs)
        if self.split < 1 and seen.left() - 1 <= x <= seen.right() + 1:  # the line, also at the very left
            x = max(x, rect.left() + 1)
            p.setPen(QPen(QColor("white"), 2))
            p.drawLine(QPointF(x, seen.top()), QPointF(x, seen.bottom()))
            p.setBrush(QColor("white"))
            p.setPen(Qt.PenStyle.NoPen)
            hx = min(max(x, seen.left() + 14), seen.right() - 14)  # the handle stays whole at the edges
            p.drawEllipse(QPointF(hx, seen.center().y()), 13, 13)
            p.setPen(QColor("#222222"))
            p.drawText(QRectF(hx - 13, seen.center().y() - 13, 26, 26), Qt.AlignmentFlag.AlignCenter, "⇔")

    def _caption(self, p: QPainter, rect: QRectF, text: str, left: bool) -> None:
        font = QFont(self.font())
        font.setPointSizeF(font.pointSizeF() * 0.9)
        p.setFont(font)
        width = p.fontMetrics().horizontalAdvance(text) + 12
        box = QRect(int(rect.left() + 8) if left else int(rect.right() - 8 - width), int(rect.top() + 8), width, 20)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 160))
        p.drawRoundedRect(box, 3, 3)
        p.setPen(QColor("white"))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

    def _move_line(self, x: float) -> None:
        rect = self.picture_rect()
        if rect.width() > 0:
            self.split = max(0.0, min(1.0, (x - rect.left()) / rect.width()))
            self.update()

    def set_picking(self, on: bool) -> None:
        self.picking = on
        self.setCursor(Qt.CursorShape.CrossCursor if on else Qt.CursorShape.SplitHCursor)

    def mousePressEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        if self.blur is not None and self.blur.press(event):
            return
        if self.tools is not None and self.tools.press(event):
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if self.picking:
            rect = self.picture_rect()
            pos = event.position()
            if rect.contains(pos):
                self.picked.emit((pos.x() - rect.left()) / rect.width(), (pos.y() - rect.top()) / rect.height())
            return
        x = event.position().x()
        if self.zoom.zoomed and abs(x - self._line_x()) > 14:  # zoomed in, away from the line: look around
            self.zoom.start_pan(event.position())
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            return
        self._moving_line = True
        self._move_line(x)

    def mouseMoveEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        if self.blur is not None and self.blur.move(event):
            return
        if self.tools is not None and self.tools.move(event):
            return
        if not event.buttons() & Qt.MouseButton.LeftButton or self.picking:
            return
        if self.zoom.panning:
            self.zoom.pan(event.position(), self.fitted_rect(), QRectF(self.rect()))
            self.update()
        elif self._moving_line:
            self._move_line(event.position().x())

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        if self.blur is not None and self.blur.release(event):
            return
        if self.tools is not None and self.tools.release(event):
            return
        if self.zoom.panning:
            self.zoom.end_pan()
            self.set_picking(self.picking)  # back to its usual pointer
        self._moving_line = False


class _Inches(QDoubleSpinBox):
    """A side typed for Print size's Free. Enter only takes what's typed (the next Enter, on the photo, saves)."""

    def __init__(self, name: str) -> None:
        super().__init__()
        self.setRange(*print_size.FREE)
        self.setDecimals(2)
        self.setSingleStep(0.5)
        self.setValue(1.5)
        self.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFixedWidth(48)
        self.setAccessibleName(f"{name} in inches")
        self.setToolTip(f"{name} in inches, {print_size.FREE[0]:g} to {print_size.FREE[1]:g}")

    def textFromValue(self, value: float) -> str:  # noqa: N802
        return f"{value:g}"

    def wheelEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        event.ignore()  # (scrolling past it never changes the size)

    def keyPressEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.interpretText()
            self.clearFocus()
            view = self.parentWidget()
            while view is not None and not isinstance(view, EditView):
                view = view.parentWidget()
            if view is not None:
                view.setFocus()
            return
        super().keyPressEvent(event)


class EditView(QWidget):
    """The photo being edited, with Hold for Before · Reset · Cancel · Save under it. Shown in Photos'
    photo area; its sliders (self.panel) go in a side panel in the Folders panel's place (see edit_mode)."""

    finished = Signal(str)   # "save" or "cancel"
    save_kept = Signal()     # "Save, keep editing" (Ctrl+S, edit_mode): saved, and the photo stays open (0.7.76)
    navigate = Signal(int)   # ← / →: the previous / next photo
    crop_requested = Signal(str, tuple, bool)  # path, box (upright pixels of the full photo), as a copy
    print_requested = Signal(str, tuple, str, bool, str)  # path, box (as shown, full size), size, border, week

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.path = ""
        self.original = Image.new("RGB", (1, 1))
        self.view = CompareView(to_qimage(self.original))
        self.values: dict[str, QSlider] = {}
        self.numbers: dict[str, QLabel] = {}
        self.resets: dict[str, QToolButton] = {}
        self.checks: dict[str, QCheckBox] = {}
        self.parts: dict[str, list[QWidget]] = {}  # each slider's widgets, greyed out when it's unticked
        self._last: dict | None = None
        self._result = 0

        sliders = Cards()
        sv = sliders.box
        self.pick_btn = QPushButton("Pick white")
        icons.put(self.pick_btn, "pick")
        self.pick_btn.setCheckable(True)
        self.pick_btn.setAutoDefault(False)
        self.pick_btn.setToolTip("White balance: then click something in the photo that should be white or grey "
                                 "(a wall, a shirt, clouds). Sets Warmth and Tint.")
        self.pick_btn.toggled.connect(self._picking)
        self.same_btn = QPushButton("Same as last edit")
        self.same_btn.setAutoDefault(False)
        self.same_btn.setToolTip("Set every slider the way you saved the previous photo")
        self.same_btn.clicked.connect(self.same_as_last)
        self.same_btn.setEnabled(False)
        self.view.picked.connect(self._picked)

        # Cards like the Print sheet's (0.7.146, the user's request): Light & colour (Pick white, Same as last
        # edit at its foot), Detail, Saturation by colour; one line per slider, no end words under it.
        light = Card("Light & colour")
        self._big_rows(light.body, SLIDERS)
        buttons = QHBoxLayout()
        buttons.addWidget(self.pick_btn)
        buttons.addWidget(self.same_btn)
        buttons.addStretch(1)
        light.body.addSpacing(4)
        light.body.addLayout(buttons)
        self.pick_hint = QLabel("Click something white or grey in the photo")
        self.pick_hint.setStyleSheet("color: #e0a040; font-size: 11px;")
        self.pick_hint.setVisible(False)
        light.body.addWidget(self.pick_hint)
        sv.addWidget(light)
        detail = Card("Detail")
        self._big_rows(detail.body, DETAIL)
        sv.addWidget(detail)

        colours = Card("Saturation by colour")
        rows = [(key, name, colour) for (key, name, _h, _r), colour in zip(SATURATION, SAT_COLOURS, strict=True)]
        grid = QGridLayout()
        grid.setHorizontalSpacing(4)
        grid.setVerticalSpacing(6)
        for row, (key, name, colour) in enumerate(rows):
            check = self._check(key, f"{name} saturation")
            title, number = QLabel(name), self._number()
            title.setMinimumWidth(70)
            slider = self._slider(key, f"{name} saturation", ("#777777", colour))
            reset = self._reset(key, f"{name} saturation", slider)
            for col, w in enumerate((check, title, slider, number, reset)):
                grid.addWidget(w, row, col)
            self.values[key], self.numbers[key], self.resets[key] = slider, number, reset
            self.parts[key] = [title, number, slider, reset]
        grid.setColumnStretch(2, 1)
        colours.body.addLayout(grid)
        sv.addWidget(colours)
        sv.addStretch(1)

        self.panel = QScrollArea()  # the sliders: edit_mode puts them in a side panel
        self.panel.setWidget(sliders)
        self.panel.setWidgetResizable(True)
        self.panel.setFrameShape(QFrame.Shape.NoFrame)
        self.panel.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.panel.setMinimumWidth(330)

        foot = QHBoxLayout()
        self.info = QLabel("")
        self.info.setStyleSheet("color: palette(placeholder-text);")
        foot.addWidget(self.info, 1)
        self.before_btn = QPushButton("Before")
        icons.put(self.before_btn, "compare")
        self.before_btn.setToolTip("Hold to see the whole original (or hold the space bar)")
        self.before_btn.setAutoDefault(False)
        self.before_btn.pressed.connect(lambda: self._show_before(True))
        self.before_btn.released.connect(lambda: self._show_before(False))
        reset = QPushButton("Reset")
        reset.setToolTip("Every change taken back")
        icons.put(reset, "undo")
        reset.clicked.connect(self.reset)
        cancel = QPushButton("Cancel")
        icons.put(cancel, "cancel")
        cancel.setToolTip("Leave without saving (Shift+E asks first if you changed anything)")
        cancel.clicked.connect(self.reject)
        # The user's request: save, then Print size without opening the photo again.
        self.keep_btn = QPushButton("Save and continue")
        icons.put(self.keep_btn, "save_on")
        self.keep_btn.setToolTip("Save the edit and stay here, e.g. to make a print copy next (Ctrl+S)")
        self.keep_btn.setEnabled(False)
        self.keep_btn.clicked.connect(self.save_keep)
        self.save_btn = primary(QPushButton("Save and close"), "save_close")
        self.save_btn.setToolTip("Save the edit and close (Enter)")
        self.save_btn.setEnabled(False)
        self.save_btn.clicked.connect(self.accept)
        # The bottom row (the user's approved mock-up): the edit's own buttons, or, while a tool is open, the
        # tool's (Undo · Cancel · Save/Done), with its how-to on the left in the edit's note's place.
        self.foot = foot
        self.foot_pages: dict[str, tuple[QWidget, QLabel | None, QWidget | None]] = {}
        main = button_row([self.before_btn, None, reset, cancel, None, self.keep_btn, self.save_btn])
        foot.addWidget(main)
        self.foot_pages["main"] = (main, self.info, None)

        # Crop, as it was in the big preview: a Crop (C) button over the photo, and its bar while cropping.
        top = QHBoxLayout()
        self.caption = QLabel("")
        top.addWidget(self.caption, 1)
        self.crop_btn = QPushButton("Crop")
        self.crop_btn.setToolTip("Crop (C)")
        icons.put(self.crop_btn, "crop")
        self.crop_btn.clicked.connect(self.start_crop)
        # Flip and rotate: part of the edit (shown now, saved with Save). Two flips, each showing its way.
        self.turn = Turn()
        self.flip_h_btn = QPushButton("Flip ↔")
        self.flip_h_btn.setToolTip("Flip left to right: a mirror image (H)")
        icons.put(self.flip_h_btn, "flip_h")
        self.flip_h_btn.clicked.connect(lambda: self.flip(False))
        self.flip_v_btn = QPushButton("Flip ↕")
        self.flip_v_btn.setToolTip("Flip top to bottom: upside down (V)")
        icons.put(self.flip_v_btn, "flip_v")
        self.flip_v_btn.clicked.connect(lambda: self.flip(True))
        self.rotate_btn = QPushButton("Rotate")
        self.rotate_btn.setToolTip("Turn the photo 90° clockwise (R)")
        icons.put(self.rotate_btn, "rotate")
        self.rotate_btn.clicked.connect(self.rotate)
        # Print size: a scrapbook print copy (the user's External Editor presets + border macros).
        self.print_btn = QPushButton("Print size")
        self.print_btn.setToolTip("Save a print copy at an exact size (600 DPI), with or without a white border (P)")
        icons.put(self.print_btn, "print")
        self.print_btn.clicked.connect(self.start_print)
        from .blur_tool import BlurTool
        from .card_tools import CHECKED, CardTools

        self.card = CardTools(self)
        self.blur = BlurTool(self)
        self.view.blur = self.blur
        # The top row (the user's approved mock-up, 0.7.84): Crop, Flip ↔, Flip ↕, Rotate, Blur | Print size |
        # Text, Picture, Fill.
        top.addWidget(button_row([self.crop_btn, self.flip_h_btn, self.flip_v_btn, self.rotate_btn, self.blur.button,
                                  None, self.print_btn, None,
                                  self.card.text_btn, self.card.picture_btn, self.card.fill_btn]))
        open_tool = self.card.open_tool

        def open_card_tool(name: str) -> None:  # (one tool at a time)
            self.blur.done()
            open_tool(name)

        self.card.open_tool = open_card_tool
        self.crop_bar = QWidget()
        bar = QHBoxLayout(self.crop_bar)
        bar.setContentsMargins(0, 0, 0, 0)
        bar.addWidget(QLabel("Aspect ratio:"))
        self.ratio = QComboBox()
        self.ratio.addItems(list(ASPECT_RATIOS))
        self.ratio.currentTextChanged.connect(lambda _t: self.cropper.set_ratio(self._ratio_value()))
        bar.addWidget(self.ratio)
        self.as_copy = QCheckBox("Save as a copy")
        self.as_copy.setToolTip("Unticked: the cropped photo replaces the original, "
                                "and the original goes to the Recycle Bin.")
        self.as_copy.toggled.connect(lambda on: setattr(self.crop_settings, "crop_as_copy", on)
                                     if self.crop_settings is not None else None)
        bar.addWidget(self.as_copy)
        bar.addStretch(1)
        apply_btn = primary(QPushButton("Save crop"), "crop")
        apply_btn.setToolTip("Save the crop (Enter)")
        apply_btn.clicked.connect(self.apply_crop)
        cancel_crop = QPushButton("Cancel")
        icons.put(cancel_crop, "cancel")
        cancel_crop.setToolTip("Leave the photo as it was (Esc)")
        cancel_crop.clicked.connect(self.cancel_crop)
        self.tool_foot("crop", self.crop_bar, "Drag to draw · drag edges/corners to adjust",
                       [cancel_crop, None, apply_btn])
        self.crop_bar.setVisible(False)
        self.print_bar = QWidget()
        pbar = QHBoxLayout(self.print_bar)
        pbar.setContentsMargins(0, 0, 0, 0)
        # One button per size (the user's request), then White border, then the week.
        self.print_size = QButtonGroup(self)
        self.print_size.setExclusive(True)
        self.size_buttons: dict[str, QPushButton] = {}
        for size in print_size.SIZES:
            button = QPushButton(f"{size.name} ({size.shape})")
            button.setCheckable(True)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.print_size.addButton(button)
            self.size_buttons[size.name] = button
        self.size_buttons[print_size.SIZES[0].name].setChecked(True)
        # Free (0.7.170, approved mock-up): any size, typed in inches
        self.free_btn = QPushButton("Free")
        self.free_btn.setCheckable(True)
        self.free_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.free_btn.setToolTip("The size typed beside it, in inches")
        self.print_size.addButton(self.free_btn)
        for button in self.print_size.buttons():
            button.setStyleSheet(CHECKED)  # (the chosen size in the accent colour, as in the mock-up)
        self.free_sides = [_Inches("Width"), _Inches("Height")]
        self.free_settings = None  # media settings (use_free)
        for box in self.free_sides:
            box.valueChanged.connect(lambda _v: self._free_typed())
        self.print_border = QCheckBox("White border")
        self.print_border.setChecked(True)
        self.print_border.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.print_info = QLabel("")
        self.print_info.setStyleSheet("color: palette(placeholder-text);")
        self.print_week = QComboBox()  # the scrapbook week it's for ("2026-46"); edit_mode fills it
        self.print_week.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.print_week.setMinimumContentsLength(34)  # "Week 46 · Nov 15–21  (the photo's week)"
        self.print_week.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.print_week.setMinimumWidth(90)  # (narrower when there's no room: Free didn't make the window wider)
        self.print_week.setToolTip("The week of the scrapbook this print is for: the print copy gets a date taken "
                                   "in that week (cards without a date too)")
        # sizes | White border | Date (the user's approved mock-up; "Date": it can be a day now, not only a week)
        for w in (*self.size_buttons.values(), self.free_btn, self.free_sides[0], QLabel("×"), self.free_sides[1],
                  QLabel("in"), separator(), self.print_border, separator(), QLabel("Date:"),
                  self.print_week):
            pbar.addWidget(w)  # (no pixel/DPI/inches text shown: the user's request)
        self.fill_weeks = None  # edit_mode: fills print_week for this photo
        pbar.addStretch(1)
        save_print = primary(QPushButton("Save print copy"), "print")
        save_print.setToolTip("Save the print copy (Enter)")
        save_print.clicked.connect(self.apply_print)
        cancel_print = QPushButton("Cancel")
        icons.put(cancel_print, "cancel")
        cancel_print.setToolTip("No print copy (Esc)")
        cancel_print.clicked.connect(self.cancel_crop)
        self.tool_foot("print", self.print_bar, "Drag the frame to choose what's printed",
                       [cancel_print, None, save_print])
        self.print_bar.setVisible(False)
        self.print_size.buttonToggled.connect(lambda _b, on: self._print_shape() if on else None)
        self.print_border.toggled.connect(lambda _on: self._print_shape())
        self.printing = False
        self.crop_settings = None  # Photo Manager's settings (remembers "Save as a copy"); set by edit_mode
        self.cropper = CropCanvas()
        self.pages = QStackedWidget()
        self.pages.addWidget(self.view)
        self.pages.addWidget(self.cropper)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 6)
        layout.addLayout(top)
        layout.addWidget(self.crop_bar)
        layout.addWidget(self.print_bar)
        layout.addWidget(self.card.text_bar)
        layout.addWidget(self.card.fill_bar)
        layout.addWidget(self.card.picture_bar)
        layout.addWidget(self.blur.bar)
        middle = QHBoxLayout()  # the card, and the photo beside it to take colours from (Photo…)
        middle.addWidget(self.pages, 1)
        middle.addWidget(self.card.photo)
        layout.addLayout(middle, 1)
        layout.addLayout(foot)

        self._auto: dict[str, int] | None = None
        self._cache: dict = {}  # the preview's work before Clarity/Sharpness (see photo_edit.apply)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(25)
        self._timer.timeout.connect(self._render)
        self._shown: Image.Image | None = None

    # ---------------------------------------------------------------- the bottom row
    def tool_foot(self, name: str, bar: QWidget, hint: str | QLabel, items: list) -> QLabel:
        """A tool's end buttons (Undo · Cancel · Save/Done; None = a separator) and its how-to: shown in the bottom
        row instead of the edit's own while its bar is (the user's approved mock-up, 0.7.84)."""
        label = hint if isinstance(hint, QLabel) else QLabel(hint)
        label.setStyleSheet("color: palette(placeholder-text);")
        label.setVisible(False)
        row = button_row(items)
        row.setVisible(False)
        self.foot.insertWidget(self.foot.indexOf(self.info) + 1, label, 1)
        self.foot.addWidget(row)
        self.foot_pages[name] = (row, label, bar)
        bar.installEventFilter(self)
        return label

    def foot_shown(self) -> str:
        """Which buttons the bottom row shows: "main" or the open tool's name."""
        return next((name for name, (row, _l, _b) in self.foot_pages.items() if not row.isHidden()), "main")

    def _sync_foot(self) -> None:
        open_ = next((name for name, (_r, _l, bar) in self.foot_pages.items()
                      if bar is not None and not bar.isHidden()), "main")
        for shown in (False, True):  # hidden first: both at once would widen the window for a moment
            for name, (row, label, _bar) in self.foot_pages.items():
                if (name == open_) == shown:
                    row.setVisible(shown)
                    if label is not None:
                        label.setVisible(shown)

    def eventFilter(self, watched, event) -> bool:  # type: ignore[no-untyped-def]  # noqa: N802
        from PySide6.QtCore import QEvent

        if event.type() in (QEvent.Type.ShowToParent, QEvent.Type.HideToParent) and \
                any(bar is watched for _r, _l, bar in self.foot_pages.values()):
            self._sync_foot()
        return super().eventFilter(watched, event)

    def adjustments(self) -> Adjustments:
        """What's applied (shown and saved): an unticked slider counts as 0."""
        return Adjustments(**{key: s.value() if self.checks[key].isChecked() else 0 for key, s in self.values.items()})

    def changed(self) -> bool:
        return not (self.adjustments().unchanged() and self.turn.unchanged()) or self.card.pending() or \
            self.blur.settings() is not None

    def steps_changed(self) -> None:
        """Text or Fill added or taken back: shown, and the note says it'll be a copy."""
        self._note()
        self._update()

    def _note(self) -> None:
        if not self.path:
            return
        name = os.path.basename(self.path)
        if self.card.steps or self.card.editing is not None:
            from .card_edit import copy_path

            self.info.setText(f"{name} · saves a copy: {copy_path(self.path).name} (the blank card stays)")
            return
        note = "the original goes to the Recycle Bin"
        if os.path.splitext(self.path)[1].lower() in SAVED_AS_JPG:
            note += " · saved as JPG"
        self.info.setText(f"{name} · {note}")

    def shown_image(self) -> Image.Image:
        """The picture as it's shown now (sliders, rotate, Text and Fill): what the eyedropper takes from."""
        if self._shown is None:
            self._render()
        return self._shown  # type: ignore[return-value]

    def _full_width(self) -> int:
        try:
            w, h = upright_size(self.path)
        except Exception:  # noqa: BLE001
            w, h = self.original.size
        return self.turn.size(w, h)[0]

    def _update(self) -> None:
        self.save_btn.setEnabled(self.changed())
        self.keep_btn.setEnabled(self.changed())
        self._timer.start()

    # ---------------------------------------------------------------- flip and rotate
    def rotate(self) -> None:
        self._set_turn(self.turn.rotated())

    def flip(self, vertical: bool) -> None:
        self._set_turn(self.turn.flipped(vertical))

    def _set_turn(self, turn: Turn) -> None:
        if self.cropping:
            return
        self.turn = turn
        self.card.full_width = self._full_width()
        self.view.before = to_qimage(turn.image(self.original))
        self.view.zoom.reset()
        self._render()
        self._update()

    # ---------------------------------------------------------------- building
    def _big_rows(self, sv: QVBoxLayout, rows: list) -> None:
        """Light & colour and Detail: one line each (0.7.146, the user's request): tick, name, slider, value, ↺, A."""
        grid = QGridLayout()
        grid.setHorizontalSpacing(4)
        grid.setVerticalSpacing(SLIDER_GAP)
        for row, (key, name, _left, _right, colours) in enumerate(rows):
            check = self._check(key, name)
            title, number = QLabel(name), self._number()
            title.setMinimumWidth(78)
            slider = self._slider(key, name, colours)
            if key in ("sharpness", "noise"):
                slider.setRange(0, 100)  # no "less sharp" / "noisier" end
            reset = self._reset(key, name, slider)
            auto_btn = QToolButton(text="A")
            auto_btn.setAutoRaise(True)
            auto_btn.setToolTip(f"Auto: set {name} from the photo")
            auto_btn.clicked.connect(lambda _c=False, key=key: self.set_auto(key))
            auto_btn.setVisible(key != "sat_all")  # (Auto doesn't set saturation)
            for col, w in enumerate((check, title, slider, number, reset, auto_btn)):
                grid.addWidget(w, row, col)
            self.values[key], self.numbers[key], self.resets[key] = slider, number, reset
            self.parts[key] = [title, number, slider, reset, auto_btn]
        grid.setColumnStretch(2, 1)
        sv.addLayout(grid)

    def _check(self, key: str, name: str) -> QCheckBox:
        check = QCheckBox()
        check.setChecked(True)
        check.setToolTip(f"Untick to see the photo without {name} (also when saving); tick to bring it back")
        check.toggled.connect(lambda on, key=key: self._ticked(key, on))
        self.checks[key] = check
        return check

    def _number(self) -> QLabel:
        number = QLabel("0")
        number.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        number.setMinimumWidth(30)
        number.setStyleSheet("QLabel { color: palette(placeholder-text); } QLabel:disabled { color: #55585e; }")
        return number

    def _slider(self, key: str, name: str, colours: tuple[str, ...]) -> QSlider:
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(-100, 100)
        slider.setValue(0)
        slider.setToolTip(f"{name}: click a spot to jump there, or drag")
        stops = ", ".join(f"stop:{i / (len(colours) - 1):.2f} {c}" for i, c in enumerate(colours))
        slider.setStyleSheet(
            "QSlider::groove:horizontal { height: 6px; border-radius: 3px; "
            f"background: qlineargradient(x1:0, y1:0, x2:1, y2:0, {stops}); }}"
            "QSlider::groove:horizontal:disabled { background: #44474d; }"
            "QSlider::handle:horizontal { width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; "
            "background: #e6e6e6; border: 1px solid #888888; }"
            "QSlider::handle:horizontal:disabled { background: #6a6d73; border-color: #55585e; }")
        make_scrubbable(slider)  # a click jumps there
        slider.valueChanged.connect(lambda v, key=key: self._changed(key, v))
        return slider

    def _reset(self, key: str, name: str, slider: QSlider) -> QToolButton:
        reset = QToolButton(text="↺")
        reset.setAutoRaise(True)
        reset.setToolTip(f"Put {name} back to 0")
        reset.setEnabled(False)
        reset.clicked.connect(lambda _c=False, s=slider: s.setValue(0))
        return reset

    def _ticked(self, key: str, on: bool) -> None:
        for w in self.parts.get(key, []):
            w.setEnabled(on)
        if on:
            self.resets[key].setEnabled(self.values[key].value() != 0)
        self._update()

    def set_auto(self, key: str | None) -> None:
        """Auto for one slider (key) or all of them (None)."""
        if self._auto is None:
            self._auto = auto(self.original)
        for k, value in self._auto.items():
            if key is None or k == key:
                self.values[k].setValue(value)

    def _picking(self, on: bool) -> None:
        self.view.set_picking(on)
        self.pick_hint.setVisible(on)

    def _picked(self, fx: float, fy: float) -> None:
        shown = self.turn.image(self.original)  # the click is on the photo as it's shown (turned)
        x, y = int(fx * shown.width), int(fy * shown.height)
        yellow, red = white_balance_at(shown, x, y, radius=max(2, shown.width // 300))
        self.values["yellow"].setValue(yellow)
        self.values["red"].setValue(red)
        self.pick_btn.setChecked(False)

    def _changed(self, key: str, value: int) -> None:
        self.numbers[key].setText(f"{value:+d}" if value else "0")
        self.resets[key].setEnabled(value != 0 and self.checks[key].isChecked())
        self._update()

    def _render(self) -> None:
        shown = self.turn.image(apply(self.blur.apply(self.original), self.adjustments(), self._cache))
        if self.card.steps:  # Text, Fill and Pictures, at the preview's size
            from .card_edit import apply_steps

            shown = apply_steps(shown, self.card.steps, self.card.dpi / 72 * shown.width / max(1, self.card.full_width))
        self._shown = shown
        self.view.set_after(to_qimage(shown))

    def reset(self) -> None:
        if self.card.steps or self.card.editing is not None:  # Text and Fill too
            self.card.cancel_text()
            self.card.steps.clear()
            self._note()
            self._update()
        for key, slider in self.values.items():
            slider.setValue(0)
            self.checks[key].setChecked(True)
        self.blur.reset()
        if not self.turn.unchanged():
            self._set_turn(Turn())

    def _show_before(self, on: bool) -> None:
        self.view.whole_before = on
        self.view.update()

    # ---------------------------------------------------------------- a photo in, a result out
    def load(self, path: str, keep_zoom: bool = False) -> None:
        """Start editing path: every slider at 0 and ticked, the line at the left, fitted (or, going on with
        ←/→, zoomed as the photo before was, the user's request)."""
        self.path = path
        self.original = open_image(path, PREVIEW_PIXELS)  # upright, screen-sized
        self._auto, self._cache, self._result = None, {}, 0
        self.turn = Turn()
        self._shown = None
        self.card.load(path, self._full_width())
        self.blur.load()
        self.view.before = self.view.after = to_qimage(self.original)
        self.view.split = 0.0
        if not keep_zoom:
            self.view.zoom.reset()
        self.pick_btn.setChecked(False)
        self.reset()
        self._timer.stop()
        self.caption.setText(os.path.basename(path))
        self._note()
        self.cancel_crop()
        self.crop_btn.setEnabled(can_crop(path))
        self.view.update()

    def reload_image(self) -> None:
        """The photo changed on disk (cropped): show it again, keeping the sliders as they are."""
        self.original = open_image(self.path, PREVIEW_PIXELS)
        self._auto, self._cache = None, {}
        self.blur.photo_changed()
        self.view.before = to_qimage(self.turn.image(self.original))
        self.view.zoom.reset()
        self._render()

    # ---------------------------------------------------------------- crop
    @property
    def cropping(self) -> bool:
        return self.pages.currentWidget() is self.cropper

    def _ratio_value(self) -> float | None:
        value = ASPECT_RATIOS.get(self.ratio.currentText())
        if value == "original":
            w, h = self.cropper.full_size
            return w / h if h else None
        return value  # type: ignore[return-value]

    def start_crop(self) -> None:
        if not self.crop_btn.isEnabled() or self.cropping:
            return
        if self.card.tool:
            self.card.close_tool()
        self.blur.done()
        from PySide6.QtGui import QPixmap

        try:
            self._full = upright_size(self.path)
        except Exception:  # noqa: BLE001
            self._full = (self.original.width, self.original.height)
        full = self.turn.size(*self._full)  # the box is drawn on the photo as it's shown (turned)
        self.as_copy.setChecked(bool(getattr(self.crop_settings, "crop_as_copy", False)))
        self.cropper.set_image(QPixmap.fromImage(self.view.after), full)  # what you see, edits and all
        self.pages.setCurrentWidget(self.cropper)
        self.crop_bar.setVisible(True)
        self.cropper.start_crop(self._ratio_value())
        self.setFocus()

    # ---------------------------------------------------------------- print size
    def chosen_print(self) -> print_size.PrintSize:
        if self.free_btn.isChecked():
            return print_size.by_name(print_size.free_name(*(box.value() for box in self.free_sides)))
        return next(print_size.BY_NAME[name] for name, b in self.size_buttons.items() if b.isChecked())

    def use_free(self, settings) -> None:  # type: ignore[no-untyped-def]
        """Free starts with the size typed last (media settings)."""
        for box, value in zip(self.free_sides, settings.print_free, strict=False):
            box.blockSignals(True)
            box.setValue(value)
            box.blockSignals(False)
        self.free_settings = settings

    def _free_typed(self) -> None:
        if self.free_btn.isChecked():
            self._print_shape()
        else:
            self.free_btn.setChecked(True)  # (shapes the frame too)

    def _keep_free(self) -> None:
        sides = [box.value() for box in self.free_sides]
        if self.free_settings is not None and self.free_settings.print_free != sides:
            self.free_settings.print_free = sides
            try:
                self.free_settings.save()
            except OSError:
                pass

    def _print_shape(self) -> None:
        size, border = self.chosen_print(), self.print_border.isChecked()
        w, h = size.photo_part(border)
        self.print_info.setText(f"→ {size.width} × {size.height} px · {print_size.DPI} DPI · prints {size.inches()}"
                                + (f" (photo {w} × {h} + border)" if border else ""))
        if self.printing:
            self.cropper.set_ratio(size.ratio(border))
            self._biggest_box(size.ratio(border))

    def _biggest_box(self, ratio: float) -> None:
        """Print size starts as big as the shape allows (touching two sides of the photo, centred), so the box only
        ever needs making smaller (the user's request)."""
        w, h = self.cropper.full_size
        if not w or not h or ratio <= 0:
            return
        bw, bh = w, w / ratio
        if bh > h:
            bh, bw = h, h * ratio
        self.cropper.box = QRectF((w - bw) / 2, (h - bh) / 2, bw, bh)
        self.cropper.changed.emit()
        self.cropper.update()

    def start_print(self) -> None:
        if not self.crop_btn.isEnabled() or self.cropping:
            return
        self.start_crop()
        self.crop_bar.setVisible(False)
        if self.fill_weeks is not None:
            self.fill_weeks(self.path)
        self.print_bar.setVisible(True)
        self.printing = True
        self._print_shape()

    def apply_print(self) -> None:
        if not self.printing:
            return
        box = self.cropper.crop_box()  # on the photo as shown (edits, flip/rotate), full-size pixels
        size, border = self.chosen_print().name, self.print_border.isChecked()
        week = self.print_week.currentData() or ""
        self.cancel_crop()
        self.print_requested.emit(self.path, box, size, border, week)

    def cancel_crop(self) -> None:
        if self.printing:
            self._keep_free()
        if self.cropping:
            _log_close("Print size" if self.printing else "Crop")
        self.printing = False
        self.print_bar.setVisible(False)
        self.crop_bar.setVisible(False)
        self.cropper.stop_crop()
        self.pages.setCurrentWidget(self.view)

    def apply_crop(self) -> None:
        if not self.cropping or self.printing:
            return
        box = self.turn.box_back(self.cropper.crop_box(), *self._full)  # the file isn't turned until Save
        self.cancel_crop()
        self.crop_requested.emit(self.path, box, self.as_copy.isChecked())

    def set_last(self, values: dict | None) -> None:
        """The sliders of the last photo saved, for "Same as last edit"."""
        self._last = values or None
        self.same_btn.setEnabled(bool(self._last))

    def same_as_last(self) -> None:
        if not self._last:
            return
        for key, slider in self.values.items():
            slider.setValue(int(self._last.get(key, 0)))
            self.checks[key].setChecked(True)

    def accept(self) -> None:
        self._result = 1
        self.finished.emit("save")

    def save_keep(self) -> None:
        if self.changed() and not self.cropping:
            self.save_kept.emit()

    def reject(self) -> None:
        self._result = 0
        self.finished.emit("cancel")

    def result(self) -> int:
        return self._result

    def confirm_leave(self) -> str | None:
        """Before leaving this photo: "save", "discard", or None (keep editing). Asks only if something changed."""
        from PySide6.QtWidgets import QMessageBox

        if not self.changed():
            return "discard"
        box = QMessageBox(QMessageBox.Icon.Question, "Edit photo", "Save the edit?", parent=self)
        save = box.addButton("Save", QMessageBox.ButtonRole.AcceptRole)
        discard = box.addButton("Don't save", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton("Keep editing", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(save)
        box.exec()
        if box.clickedButton() is save:
            return "save"
        if box.clickedButton() is discard:
            return "discard"
        return None

    def close_with_shortcut(self) -> None:
        """Shift+E (the key that opened it) closes it; with changes, it asks first."""
        choice = self.confirm_leave()
        if choice == "save":
            self.accept()
        elif choice == "discard":
            self.reject()

    def keyPressEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        key, mods = event.key(), event.modifiers()
        if self.blur.key(event):  # Blur's own keys while it's open
            return
        if key == Qt.Key.Key_B and not mods and not self.cropping and not self.card.tool:
            self.blur.start()  # B: Blur background
            return
        if key == Qt.Key.Key_V and mods & Qt.KeyboardModifier.ControlModifier and not self.cropping and \
                self.card.box_on_clipboard() is not None and self.card.paste_box():
            return  # a text box copied with Ctrl+C (on this card or another)
        if self.card.tool or self.card.picking_row is not None:
            if key == Qt.Key.Key_Z and mods & Qt.KeyboardModifier.ControlModifier:
                self.card.undo()
                return
            if key == Qt.Key.Key_Escape:
                self.card.set_picking(False) if self.card.picking_row is not None else self.card.close_tool()
                return
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.card.tool in ("fill", "picture", "text"):
                self.card.close_tool()
                return
            if key in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and self.card.tool == "picture":
                self.card.remove_picture()
                return
        elif not self.cropping and not mods and key in (Qt.Key.Key_T, Qt.Key.Key_F, Qt.Key.Key_I) and \
                self.card.allowed():
            self.card.open_tool({Qt.Key.Key_T: "text", Qt.Key.Key_F: "fill"}.get(key, "picture"))
            return
        if self.cropping:
            if key == Qt.Key.Key_Escape:
                self.cancel_crop()
            elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.apply_print() if self.printing else self.apply_crop()
            elif key in ARROWS:  # nudge the box (Shift: 10 times as far)
                step = 10 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1
                dx, dy = ARROWS[key]
                self.cropper.nudge(dx * step, dy * step)
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not event.modifiers() and not self.card.tool:
            if self.save_btn.isEnabled():  # the blue button (the user's approved mock-up)
                self.save_btn.click()
            return
        if key == Qt.Key.Key_P and not event.modifiers():
            self.start_print()
            return
        if key == Qt.Key.Key_C and not event.modifiers():
            self.start_crop()
            return
        if key in (Qt.Key.Key_R, Qt.Key.Key_H, Qt.Key.Key_V) and not event.modifiers():
            self.rotate() if key == Qt.Key.Key_R else self.flip(key == Qt.Key.Key_V)
            return
        if key == Qt.Key.Key_E and event.modifiers() == Qt.KeyboardModifier.ShiftModifier:
            self.close_with_shortcut()
            return
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            self.navigate.emit(-1 if key == Qt.Key.Key_Left else 1)
            return
        if key == Qt.Key.Key_Escape:
            self.close_with_shortcut()
            return
        if key == Qt.Key.Key_Space:
            if not event.isAutoRepeat():
                self._show_before(True)
            return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        if event.key() == Qt.Key.Key_Space and not event.isAutoRepeat():
            self._show_before(False)
            return
        super().keyReleaseEvent(event)
