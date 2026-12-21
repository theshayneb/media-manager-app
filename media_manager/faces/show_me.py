"""People › "Show me <person>" (0.7.102, the user's approved mock-up): for someone not learned yet (never alone in a
photo), the user clicks their face in a group photo, or drags a box around it, and says "This is <person>".
That face is kept (store.show) and People looks for them everywhere."""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QObject, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListView,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

FOUND, HOVER, CHOSEN = "#e2b04a", "#4a9e98", "#30a050"  # yellow = a face found, blue = under the mouse, green = it
THUMB = QSize(96, 64)
SHOWN_SIDE = 1280
DRAG = 6  # px: a press that moves more than this draws a box
PHOTO_TYPES = "Photos (*.jpg *.jpeg *.png *.heic *.heif *.tif *.tiff *.webp)"


def _qimage(im) -> QImage:  # type: ignore[no-untyped-def]
    im = im.convert("RGB")
    return QImage(im.tobytes("raw", "RGB"), im.width, im.height, im.width * 3, QImage.Format.Format_RGB888).copy()


def open_upright(path: str, side: int):  # type: ignore[no-untyped-def]
    from PIL import Image, ImageOps

    from photo_manager.core import thumbs  # noqa: F401  (HEIC opener)

    with Image.open(path) as im:
        im.draft("RGB", (side, side))
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((side, side))
        return im


class _Relay(QObject):
    thumbs = Signal(object, object)           # (person, [(path, QImage)])
    photo = Signal(object, object, object)    # (path, QImage | None, faces | error str)
    kept = Signal(object, object)             # (person, error or None)


class FacePicker(QWidget):
    """The photo, its faces outlined: click one, or drag a box around a face that wasn't found."""

    changed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setMinimumHeight(240)
        self.image: QImage | None = None
        self.faces: list = []   # engine.Face (boxes as fractions)
        self.hover = -1
        self.chosen: int | tuple[float, float, float, float] | None = None  # a face's number, or a drawn box
        self.name = ""
        self.message = ""
        self._press: QPointF | None = None
        self._drag: QRectF | None = None

    def set_photo(self, image: QImage | None, faces: list, message: str = "") -> None:
        self.image, self.faces, self.message = image, faces, message
        self.hover, self.chosen, self._drag = -1, None, None
        self.update()
        self.changed.emit()

    def picture_rect(self) -> QRectF:
        if self.image is None or self.image.isNull():
            return QRectF()
        r = QRectF(self.rect()).adjusted(8, 8, -8, -8)
        scale = min(r.width() / self.image.width(), r.height() / self.image.height())
        w, h = self.image.width() * scale, self.image.height() * scale
        return QRectF(r.center().x() - w / 2, r.center().y() - h / 2, w, h)

    def _to_screen(self, box) -> QRectF:  # type: ignore[no-untyped-def]
        pic = self.picture_rect()
        return QRectF(pic.x() + box[0] * pic.width(), pic.y() + box[1] * pic.height(),
                      box[2] * pic.width(), box[3] * pic.height())

    def chosen_box(self) -> tuple[float, float, float, float] | None:
        if isinstance(self.chosen, int):
            return self.faces[self.chosen].box
        return self.chosen

    def face_at(self, pos: QPointF) -> int:
        for n, f in enumerate(self.faces):
            if self._to_screen(f.box).contains(pos):
                return n
        return -1

    def paintEvent(self, _e) -> None:  # type: ignore[no-untyped-def]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#1f2023"))
        pic = self.picture_rect()
        if pic.isNull():
            p.setPen(QColor("#9a9ea6"))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.message)
            return
        p.drawImage(pic, self.image)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for n, f in enumerate(self.faces):
            if n == self.chosen:
                continue
            colour = HOVER if n == self.hover else FOUND
            p.setPen(QPen(QColor(colour), 4 if n == self.hover else 2))
            p.drawRect(self._to_screen(f.box))
        if self._drag is not None:
            p.setPen(QPen(QColor(HOVER), 2, Qt.PenStyle.DashLine))
            p.drawRect(self._drag)
        box = self.chosen_box()
        if box is not None:
            r = self._to_screen(box)
            p.setPen(QPen(QColor(CHOSEN), 4))
            p.drawRect(r)
            font = QFont(self.font())
            font.setPixelSize(15)
            font.setBold(True)
            p.setFont(font)
            text = f"{self.name} ✓"
            tag = QRectF(r.left(), r.bottom() + 6, p.fontMetrics().horizontalAdvance(text) + 20, 26)
            if tag.bottom() > self.height():
                tag.moveBottom(r.top() - 6)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(CHOSEN))
            p.drawRoundedRect(tag, 5, 5)
            p.setPen(QColor("white"))
            p.drawText(tag, Qt.AlignmentFlag.AlignCenter, text)

    def mousePressEvent(self, e) -> None:  # type: ignore[no-untyped-def]
        if e.button() == Qt.MouseButton.LeftButton and not self.picture_rect().isNull():
            self._press = e.position()

    def mouseMoveEvent(self, e) -> None:  # type: ignore[no-untyped-def]
        pos = e.position()
        if self._press is not None and (pos - self._press).manhattanLength() > DRAG:
            self._drag = QRectF(self._press, pos).normalized().intersected(self.picture_rect())
            self.update()
            return
        hover = self.face_at(pos)
        if hover != self.hover:
            self.hover = hover
            self.setCursor(Qt.CursorShape.PointingHandCursor if hover >= 0 else Qt.CursorShape.CrossCursor)
            self.update()

    def mouseReleaseEvent(self, e) -> None:  # type: ignore[no-untyped-def]
        if self._press is None:
            return
        drag, self._press, self._drag = self._drag, None, None
        if drag is not None:
            pic = self.picture_rect()
            if drag.width() >= 8 and drag.height() >= 8:
                self.chosen = ((drag.x() - pic.x()) / pic.width(), (drag.y() - pic.y()) / pic.height(),
                               drag.width() / pic.width(), drag.height() / pic.height())
        else:
            n = self.face_at(e.position())
            if n >= 0:
                self.chosen = None if self.chosen == n else n
        self.update()
        self.changed.emit()


class ShowMe(QWidget):
    """The page shown for someone not learned yet."""

    learned = Signal()

    def __init__(self, people, parent: QWidget | None = None) -> None:  # type: ignore[no-untyped-def]
        super().__init__(parent)
        self.people = people
        self.person = ""
        self.paths: list[str] = []
        self.index = -1
        self.pool = ThreadPoolExecutor(max_workers=1)  # (one thread: its Engine is made once and kept there)
        self._engine = None
        self._relay = _Relay()
        self._relay.thumbs.connect(self._thumbs)
        self._relay.photo.connect(self._photo)
        self._relay.kept.connect(self._kept)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.head = QLabel()
        self.head.setStyleSheet("font-size: 16px; font-weight: 600;")
        lay.addWidget(self.head)
        self.hint = QLabel()
        self.hint.setStyleSheet("color: #9a9ea6;")
        self.hint.setWordWrap(True)
        lay.addWidget(self.hint)
        row = QHBoxLayout()
        self.strip_label = QLabel()
        self.strip_label.setStyleSheet("color: #9a9ea6; font-size: 11px;")
        row.addWidget(self.strip_label)
        self.strip = QListWidget()
        self.strip.setViewMode(QListView.ViewMode.IconMode)
        self.strip.setFlow(QListView.Flow.LeftToRight)
        self.strip.setWrapping(False)
        self.strip.setIconSize(THUMB)
        self.strip.setFixedHeight(THUMB.height() + 26)
        self.strip.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.strip.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.strip.setMovement(QListView.Movement.Static)
        self.strip.setStyleSheet("QListWidget { background: transparent; border: none;"
                                 " selection-background-color: transparent; }"
                                 "QListWidget::item:selected { border: 2px solid #4a9e98; background: transparent; }")
        self.strip.currentRowChanged.connect(self._strip_row)
        row.addWidget(self.strip, 1)
        self.pick = QPushButton("Pick a photo…")
        self.pick.setToolTip("A photo they're in that doesn't have their keyword yet")
        self.pick.clicked.connect(self._pick)
        row.addWidget(self.pick)
        lay.addLayout(row)
        self.picker = FacePicker()
        self.picker.changed.connect(self._sync)
        lay.addWidget(self.picker, 1)
        foot = QHBoxLayout()
        self.prev = QPushButton("◀ Previous photo")
        self.prev.clicked.connect(lambda: self.open(self.index - 1))
        foot.addWidget(self.prev)
        self.next = QPushButton("Next photo ▶")
        self.next.clicked.connect(lambda: self.open(self.index + 1))
        foot.addWidget(self.next)
        foot.addStretch(1)
        self.note = QLabel()
        self.note.setStyleSheet("color: #9a9ea6;")
        foot.addWidget(self.note)
        from ..edit_view import primary

        self.this_is = primary(QPushButton("This is"), "save_close")
        self.this_is.clicked.connect(self.confirm)
        foot.addWidget(self.this_is)
        lay.addLayout(foot)

    # -- the person and their photos --
    def set_person(self, person: str, again: bool = False) -> None:
        if person == self.person:
            return
        self.person = person
        self.head.setText(f"Show me {person}")
        if again:  # "Choose their face again…" (0.7.105)
            self.hint.setText("The face you showed before is forgotten (your ✓ Yes and ✕ No answers are kept).\n"
                              "Pick a photo they're in, then click their face. No outline on their face? Drag a box "
                              "around it.")
        else:
            self.hint.setText("Pick a photo they're in, then click their face. No outline on their face? Drag a box "
                              f"around it.\nOnce you've shown one face, People looks for {person} everywhere. "
                              "Every ✓ Yes teaches it more.")
        self.this_is.setText(f"This is {person}")
        self.picker.name = person
        self.paths = self.people.store.photos_with(person)
        self.strip.blockSignals(True)
        self.strip.clear()
        for p in self.paths:
            item = QListWidgetItem()
            item.setToolTip(os.path.basename(p))
            item.setSizeHint(QSize(THUMB.width() + 6, THUMB.height() + 8))
            self.strip.addItem(item)
        self.strip.blockSignals(False)
        self.strip.setVisible(bool(self.paths))
        self.strip_label.setText(f"Photos with the\n\"{person}\" keyword:" if self.paths else
                                 f"No photo has the \"{person}\" keyword yet.")
        self.index = -1
        self.picker.set_photo(None, [], "Pick a photo they're in." if not self.paths else "")
        if self.paths:
            paths = list(self.paths)
            self.pool.submit(self._make_thumbs, person, paths)
            self.open(0)
        self._sync()

    def _make_thumbs(self, person: str, paths: list[str]) -> None:
        out = []
        for p in paths:
            try:
                out.append((p, _qimage(open_upright(p, THUMB.width() * 2))))
            except Exception:  # noqa: BLE001
                continue
        self._emit(self._relay.thumbs, person, out)

    def _thumbs(self, person: str, images: list) -> None:  # type: ignore[type-arg]
        if person != self.person:
            return
        for path, image in images:
            if path in self.paths:
                pm = QPixmap.fromImage(image).scaled(THUMB, Qt.AspectRatioMode.KeepAspectRatio,
                                                     Qt.TransformationMode.SmoothTransformation)
                self.strip.item(self.paths.index(path)).setIcon(QIcon(pm))

    def _strip_row(self, row: int) -> None:
        if row >= 0 and row != self.index:
            self.open(row)

    def _pick(self) -> None:
        from .scan import pictures_folder

        path, _ = QFileDialog.getOpenFileName(self, f"Pick a photo {self.person} is in",
                                              pictures_folder() or "", PHOTO_TYPES)
        if not path:
            return
        path = os.path.normpath(path)
        if path not in self.paths:
            self.paths.insert(0, path)
            item = QListWidgetItem()
            item.setToolTip(os.path.basename(path))
            item.setSizeHint(QSize(THUMB.width() + 6, THUMB.height() + 8))
            self.strip.blockSignals(True)
            self.strip.insertItem(0, item)
            self.strip.blockSignals(False)
            self.strip.setVisible(True)
            self.pool.submit(self._make_thumbs, self.person, [path])
            self.index = -1
        self.open(self.paths.index(path))

    # -- one photo --
    def open(self, index: int) -> None:
        if not 0 <= index < len(self.paths):
            return
        self.index = index
        self.strip.blockSignals(True)
        self.strip.setCurrentRow(index)
        self.strip.blockSignals(False)
        self.picker.set_photo(None, [], "Looking for faces…")
        self.pool.submit(self._read_photo, self.paths[index])
        self._sync()

    def engine(self):  # type: ignore[no-untyped-def]
        """(on the pool's thread)"""
        if self._engine is None:
            from .engine import Engine

            self._engine = Engine()
        return self._engine

    def _read_photo(self, path: str) -> None:
        try:
            image = _qimage(open_upright(path, SHOWN_SIDE))
            faces = self.engine().faces(path)
        except Exception as exc:  # noqa: BLE001
            self._emit(self._relay.photo, path, None, str(exc) or exc.__class__.__name__)
            return
        self._emit(self._relay.photo, path, image, faces)

    def _photo(self, path: str, image, faces) -> None:  # type: ignore[no-untyped-def]
        if not (0 <= self.index < len(self.paths)) or self.paths[self.index] != path:
            return
        if image is None:
            self.picker.set_photo(None, [], f"Couldn't open this photo: {faces}")
        else:
            self.picker.set_photo(image, faces)

    def _sync(self) -> None:
        box = self.picker.chosen_box()
        has_photo = self.picker.image is not None
        self.prev.setEnabled(self.index > 0)
        self.next.setEnabled(0 <= self.index < len(self.paths) - 1)
        self.this_is.setEnabled(box is not None)
        if box is not None:
            self.note.setText("Their face is picked.")
        elif has_photo and self.picker.faces:
            self.note.setText("Click a face (yellow outline), or drag a box.")
        elif has_photo:
            self.note.setText("No face was found by itself here: drag a box around theirs.")
        else:
            self.note.setText("")

    # -- "This is <person>" --
    def confirm(self) -> None:
        box = self.picker.chosen_box()
        if box is None or not 0 <= self.index < len(self.paths):
            return
        path, person = self.paths[self.index], self.person
        face = self.faces_chosen()
        self.this_is.setEnabled(False)
        self.note.setText("Learning…")
        self.pool.submit(self._keep, person, path, box, face)

    def faces_chosen(self):  # type: ignore[no-untyped-def]
        return self.picker.faces[self.picker.chosen] if isinstance(self.picker.chosen, int) else None

    def _keep(self, person: str, path: str, box, face) -> None:  # type: ignore[no-untyped-def]
        try:
            if face is None:  # a drawn box
                face = self.engine().face_at(path, box)
            self.people.store.show(person, path, face.box, face.embedding)
        except Exception as exc:  # noqa: BLE001
            self._emit(self._relay.kept, person, str(exc) or exc.__class__.__name__)
            return
        self._emit(self._relay.kept, (person, path), None)

    def _kept(self, what, error) -> None:  # type: ignore[no-untyped-def]
        if error:
            self.note.setText(f"Couldn't learn that face: {error}")
            self._sync()
            return
        person, path = what
        if path not in self.people.store.photos_with(person, limit=10**9):  # (a picked photo: tag it too)
            from photo_manager.core.metadata import keyword_args

            self.people.photos.write_metadata([(path, keyword_args(path, add=[person]))],
                                              f"keyword {person} (People)")
            self.people.store.add_keyword(path, person)
        self.person = ""  # (shown again from the start if they're still not learned)
        self.people.refresh()
        self.learned.emit()

    @staticmethod
    def _emit(signal, *args) -> None:  # type: ignore[no-untyped-def]
        try:
            signal.emit(*args)
        except RuntimeError:  # (the window was closed)
            pass
