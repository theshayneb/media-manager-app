"""Edit's Blur background tool (the user's approved mock-up, 0.7.76): the Blur button beside Text/Fill/Picture (B)
and its bar — Keep sharp / Blur brushes, Brush size ([ ]), Strength, Edges, Show what's sharp, Find subject again;
Undo (Ctrl+Z), Done (Enter), Cancel (Esc). The work is blur.py's; strokes are painted on the photo as shown and kept
as fractions of the photo as it is."""

from __future__ import annotations

import copy

import numpy as np
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import blur as blur_core
from . import icons
from .card_tools import CHECKED

BRUSH = 40                 # the brush's size on screen (px across) when Blur is first opened
BRUSH_RANGE = (6, 300)
WASH = QColor(40, 120, 230)  # "Show what's sharp": a blue wash over what will be blurred (approved mock-up)
KEEP_INK, BLUR_INK = QColor(60, 200, 110, 110), QColor(40, 120, 230, 110)  # a stroke while it's painted


class BlurTool:
    def __init__(self, view) -> None:  # type: ignore[no-untyped-def]
        self.view = view               # the EditView
        self.state = blur_core.Blur()  # what's applied (strength 0: nothing)
        self.open = False
        self._before: blur_core.Blur | None = None  # for Cancel
        self.subject: np.ndarray | None = None      # found on view.original (the screen-sized photo)
        self._subject_of = None
        self._cache: tuple | None = None            # (key, blurred original)
        self._overlay: tuple | None = None          # (key, QImage)
        self._stroke: blur_core.Stroke | None = None
        self._screen: list[QPointF] = []            # the stroke being painted, on screen
        self.hover: QPointF | None = None

        self.button = QPushButton("Blur")
        self.button.setToolTip("Blur the background: the subject is found for you, paint to fix it (B)")
        icons.put(self.button, "blur")
        self.button.setCheckable(True)
        self.button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.button.setStyleSheet(CHECKED)
        self.button.clicked.connect(lambda on: self.start() if on else self.done())

        self.bar = QWidget()
        bv = QVBoxLayout(self.bar)
        bv.setContentsMargins(0, 0, 0, 0)
        bv.setSpacing(4)
        r1 = QHBoxLayout()
        self.brushes = QButtonGroup(self.bar)
        self.keep_btn, self.blur_btn = QToolButton(), QToolButton()
        for b, title, tip in ((self.keep_btn, "Keep sharp", "Paint over what should stay sharp"),
                              (self.blur_btn, "Blur", "Paint over what should be blurred")):
            b.setText(title)
            b.setToolTip(tip)
            b.setCheckable(True)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setStyleSheet(CHECKED)
            self.brushes.addButton(b)
            r1.addWidget(b)
        self.keep_btn.setChecked(True)
        r1.addSpacing(10)
        r1.addWidget(QLabel("Brush"))
        self.size = self._slider(BRUSH_RANGE, BRUSH, "The brush's size ([ and ] change it)")
        self.size_number = QLabel("")
        self.size_number.setMinimumWidth(40)
        self.size.valueChanged.connect(lambda v: self.size_number.setText(f"{v} px"))
        r1.addWidget(self.size)
        r1.addWidget(self.size_number)
        r1.addSpacing(6)
        r1.addWidget(QLabel("Strength"))
        self.strength = self._slider((0, 100), blur_core.STRENGTH, "How blurred the background is")
        self.strength_number = QLabel("")
        self.strength_number.setMinimumWidth(26)
        self.strength.valueChanged.connect(self._strength)
        r1.addWidget(self.strength)
        r1.addWidget(self.strength_number)
        r1.addSpacing(6)
        r1.addWidget(QLabel("Edges"))
        self.edges = self._slider((0, 100), blur_core.EDGES,
                                  "Crisp ← → soft: how gently the subject fades into the blur")
        self.edges_number = QLabel(str(blur_core.EDGES))
        self.edges_number.setMinimumWidth(26)
        self.edges.valueChanged.connect(self._edges)
        r1.addWidget(self.edges)
        r1.addWidget(self.edges_number)
        r1.addSpacing(6)
        self.show_sharp = QCheckBox("Show what's sharp")
        self.show_sharp.setToolTip("A blue wash over what will be blurred")
        self.show_sharp.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.show_sharp.toggled.connect(lambda _on: self.view.view.update())
        r1.addWidget(self.show_sharp)
        again = QPushButton("Find subject again")
        again.setToolTip("Take back your painting: just what was found")
        again.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        again.clicked.connect(self.find_again)
        r1.addWidget(again)
        r1.addStretch(1)
        from .edit_view import primary

        self.undo_btn = QPushButton("Undo")
        icons.put(self.undo_btn, "undo")
        self.undo_btn.setToolTip("Take back the last stroke (Ctrl+Z)")
        self.undo_btn.clicked.connect(self.undo)
        done = primary(QPushButton("Done"), "keep")
        done.setToolTip("Keep the blur (Enter)")
        done.clicked.connect(self.done)
        cancel = QPushButton("Cancel")
        icons.put(cancel, "cancel")
        cancel.setToolTip("Take back what was done since Blur was opened (Esc)")
        cancel.clicked.connect(self.cancel)
        before = QPushButton("Before")  # (to compare while painting)
        icons.put(before, "compare")
        before.setToolTip("Hold to see the whole original (or hold the space bar)")
        before.pressed.connect(lambda: view._show_before(True))
        before.released.connect(lambda: view._show_before(False))
        bv.addLayout(r1)
        self.hint = view.tool_foot("blur", self.bar, "Found the subject · paint over it to fix: Keep sharp or Blur · "
                                   "[ ] brush size · Ctrl+Z undoes a stroke",
                                   [before, None, self.undo_btn, None, cancel, None, done])
        self.bar.setVisible(False)
        self.size_number.setText(f"{BRUSH} px")
        self.strength_number.setText(str(blur_core.STRENGTH))

    def _slider(self, rng: tuple[int, int], value: int, tip: str) -> QSlider:
        s = QSlider(Qt.Orientation.Horizontal)
        s.setRange(*rng)
        s.setValue(value)
        s.setFixedWidth(110)
        s.setToolTip(tip)
        s.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return s

    # ---------------------------------------------------------------- what's applied
    def settings(self) -> blur_core.Blur | None:
        """For saving and Print size: a copy, or None when there's no blur."""
        return None if self.state.unchanged() else copy.deepcopy(self.state)

    def apply(self, original):  # type: ignore[no-untyped-def]
        """The screen-sized photo with its background blurred (kept until something changes)."""
        if self.state.unchanged():
            return original
        subject = self._subject(original)
        if subject is None:
            return original
        key = (id(original), self.state.strength, self.state.edges, len(self.state.strokes),
               id(self.state.strokes[-1]) if self.state.strokes else 0)
        if self._cache is None or self._cache[0] != key:
            self._cache = (key, blur_core.apply_blur(original, self.state, subject))
        return self._cache[1]

    def _subject(self, original):  # type: ignore[no-untyped-def]
        if self._subject_of is not original:
            try:
                self.subject = blur_core.find_subject(original)
            except Exception:  # noqa: BLE001 - shown when Blur is opened
                self.subject = None
            self._subject_of = original
        return self.subject

    def load(self) -> None:
        """Another photo (or the same one again): no blur, nothing found yet."""
        if self.open:
            self._close()
        self.state = blur_core.Blur()
        self.subject, self._subject_of, self._cache, self._overlay = None, None, None, None

    def reset(self) -> None:
        """Edit's Reset: no blur."""
        if self.open:
            self._close()
        if not self.state.unchanged() or self.state.strokes:
            self.state = blur_core.Blur()
            self.view._update()

    def photo_changed(self) -> None:
        """Cropped on disk: the subject is found again, and the strokes (on the old frame) are let go."""
        self.state.strokes.clear()
        self.subject, self._subject_of, self._cache, self._overlay = None, None, None, None

    # ---------------------------------------------------------------- open and close
    def start(self) -> None:
        view = self.view
        if blur_core.model_path() is None:
            self.button.setChecked(False)
            QMessageBox.warning(view, "Blur", "The subject finder isn't installed with this copy of the app.")
            return
        if view.cropping:
            view.cancel_crop()
        if view.card.tool:
            view.card.close_tool()
        self._before = copy.deepcopy(self.state)
        self.open = True
        self.button.setChecked(True)
        self.bar.setVisible(True)
        view.view.setMouseTracking(True)
        view.view.setCursor(Qt.CursorShape.CrossCursor)  # (and the brush's circle around it)
        if self.state.unchanged():
            self.state.strength = self.strength.value() or blur_core.STRENGTH
            self.state.edges = self.edges.value()
        for slider, label, value in ((self.strength, self.strength_number, self.state.strength),
                                     (self.edges, self.edges_number, self.state.edges)):
            slider.blockSignals(True)
            slider.setValue(value)
            slider.blockSignals(False)
            label.setText(str(value))
        if self._subject(view.original) is None:
            self.hint.setText("The subject couldn't be found: paint Keep sharp over it")
        view._update()

    def _close(self) -> None:
        self.open = False
        self._stroke, self._screen, self.hover = None, [], None
        self.button.setChecked(False)
        self.bar.setVisible(False)
        self.view.view.setMouseTracking(False)
        self.view.view.set_picking(self.view.view.picking)  # (its usual pointer)
        self.view.view.update()

    def done(self) -> None:
        if self.open:
            self._close()
            self.view._update()

    def cancel(self) -> None:
        if self.open:
            self.state = self._before or blur_core.Blur()
            self._close()
            self.view._update()

    def toggle(self) -> None:
        self.done() if self.open else self.start()

    # ---------------------------------------------------------------- changing it
    def _strength(self, value: int) -> None:
        self.strength_number.setText(str(value))
        if self.open:
            self.state.strength = value
            self.view._update()

    def _edges(self, value: int) -> None:
        self.edges_number.setText(str(value))
        if self.open:
            self.state.edges = value
            self.view._update()

    def find_again(self) -> None:
        if self.state.strokes:
            self.state.strokes.clear()
            self.view._update()

    def undo(self) -> None:
        if self.state.strokes:
            self.state.strokes.pop()
            self.view._update()

    def grow(self, bigger: bool) -> None:
        """[ and ]: the brush smaller or bigger."""
        value = self.size.value()
        self.size.setValue(round(value * 1.25) if bigger else round(value / 1.25))
        self.view.view.update()

    # ---------------------------------------------------------------- painting on the photo
    def _place(self, pos: QPointF) -> tuple[float, float] | None:
        """A point on screen → fractions of the photo as it is (upright); None off the photo."""
        rect = self.view.view.picture_rect()
        if rect.width() <= 0 or not rect.contains(pos):
            return None
        fx, fy = (pos.x() - rect.left()) / rect.width(), (pos.y() - rect.top()) / rect.height()
        turn = self.view.turn
        return blur_core.upright_point(fx, fy, turn.quarter, turn.mirror)

    def press(self, event) -> bool:  # type: ignore[no-untyped-def]
        if not self.open:
            return False
        if event.button() == Qt.MouseButton.LeftButton:
            at = self._place(event.position())
            if at is not None:
                rect = self.view.view.picture_rect()
                radius = self.size.value() / 2 / max(rect.width(), rect.height())  # (the longer side is 1)
                self._stroke = blur_core.Stroke(self.keep_btn.isChecked(), radius, [at])
                self._screen = [event.position()]
                self.view.view.update()
        return True

    def move(self, event) -> bool:  # type: ignore[no-untyped-def]
        if not self.open:
            return False
        self.hover = event.position()
        if self._stroke is not None:
            at = self._place(event.position())
            if at is not None:
                self._stroke.points.append(at)
                self._screen.append(event.position())
        self.view.view.update()
        return True

    def release(self, event) -> bool:  # type: ignore[no-untyped-def]
        if not self.open:
            return False
        if self._stroke is not None:
            self.state.strokes.append(self._stroke)
            self._stroke, self._screen = None, []
            self.view._update()
        return True

    def paint(self, p: QPainter) -> None:
        if not self.open:
            return
        view = self.view.view
        rect = view.picture_rect()
        if self.show_sharp.isChecked():
            overlay = self._wash()
            if overlay is not None:
                p.drawImage(rect, overlay)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if len(self._screen) > 0 and self._stroke is not None:
            path = QPainterPath(self._screen[0])
            for pt in self._screen[1:]:
                path.lineTo(pt)
            pen = QPen(KEEP_INK if self._stroke.keep else BLUR_INK, self.size.value())
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
        if self.hover is not None and rect.contains(self.hover):
            r = self.size.value() / 2
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(0, 0, 0, 130), 3))
            p.drawEllipse(self.hover, r, r)
            p.setPen(QPen(QColor("white"), 1.5))
            p.drawEllipse(self.hover, r, r)

    def _wash(self) -> QImage | None:
        """What will be blurred, tinted blue, on the photo as shown (turned)."""
        original = self.view.original
        subject = self._subject(original)
        if subject is None:
            return None
        key = (id(original), self.state.edges, len(self.state.strokes),
               id(self.state.strokes[-1]) if self.state.strokes else 0, self.view.turn)
        if self._overlay is None or self._overlay[0] != key:
            from PIL import Image

            m = blur_core.mask(original.size, subject, self.state.strokes, self.state.edges)
            alpha = Image.fromarray(np.clip((1 - m) * 0.45 * 255, 0, 255).astype(np.uint8), "L")
            alpha = self.view.turn.image(alpha)
            rgba = Image.new("RGBA", alpha.size, (WASH.red(), WASH.green(), WASH.blue(), 0))
            rgba.putalpha(alpha)
            data = rgba.tobytes("raw", "RGBA")
            image = QImage(data, rgba.width, rgba.height, rgba.width * 4, QImage.Format.Format_RGBA8888).copy()
            self._overlay = (key, image)
        return self._overlay[1]

    def active(self) -> bool:
        return self.open

    def key(self, event) -> bool:  # type: ignore[no-untyped-def]
        """Its keys while open: Ctrl+Z, Enter, Esc, [ and ]."""
        if not self.open:
            return False
        key, mods = event.key(), event.modifiers()
        if key == Qt.Key.Key_Z and mods & Qt.KeyboardModifier.ControlModifier:
            self.undo()
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.done()
        elif key == Qt.Key.Key_Escape:
            self.cancel()
        elif key in (Qt.Key.Key_BracketLeft, Qt.Key.Key_BracketRight):
            self.grow(key == Qt.Key.Key_BracketRight)
        elif key == Qt.Key.Key_B and not mods:
            self.done()
        else:
            return False
        return True
